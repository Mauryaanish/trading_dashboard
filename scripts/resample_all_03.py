# scripts/resample_all_03.py
import pandas as pd
from datetime import datetime, timedelta, timezone
import os
import sys
sys.stdout.reconfigure(line_buffering=True)
import threading
import time

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from main_app.models.database_table_models import (
    MarketDataZB1m, MarketDataZN1m, MarketDataZF1m, MarketDataZT1m,
    MarketDataZB5s, MarketDataZN5s, MarketDataZF5s, MarketDataZT5s,
    MarketDataZB5m, MarketDataZN5m, MarketDataZF5m, MarketDataZT5m,
    MarketDataZB15m, MarketDataZN15m, MarketDataZF15m, MarketDataZT15m,
    MarketDataZB30m, MarketDataZN30m, MarketDataZF30m, MarketDataZT30m,
    MarketDataZB60m, MarketDataZN60m, MarketDataZF60m, MarketDataZT60m,
)
from main_app.dashboard_services.db_connection import get_db_session

# Symbol maps
MODEL_5S_MAP = {"ZB": MarketDataZB5s, "ZN": MarketDataZN5s, "ZF": MarketDataZF5s, "ZT": MarketDataZT5s}
MODEL_1M_MAP = {"ZB": MarketDataZB1m, "ZN": MarketDataZN1m, "ZF": MarketDataZF1m, "ZT": MarketDataZT1m}
MODEL_5M_MAP = {"ZB": MarketDataZB5m, "ZN": MarketDataZN5m, "ZF": MarketDataZF5m, "ZT": MarketDataZT5m}
MODEL_15M_MAP = {"ZB": MarketDataZB15m, "ZN": MarketDataZN15m, "ZF": MarketDataZF15m, "ZT": MarketDataZT15m}
MODEL_30M_MAP = {"ZB": MarketDataZB30m, "ZN": MarketDataZN30m, "ZF": MarketDataZF30m, "ZT": MarketDataZT30m}
MODEL_60M_MAP = {"ZB": MarketDataZB60m, "ZN": MarketDataZN60m, "ZF": MarketDataZF60m, "ZT": MarketDataZT60m}

# Core 1-minute resample function
def resample_5s_to_1m(symbol):
    model_5s = MODEL_5S_MAP[symbol]
    model_1m = MODEL_1M_MAP[symbol]

    with get_db_session() as session:
        last_1m = session.query(model_1m).order_by(model_1m.time_utc.desc()).first()
        if last_1m:
            start_time = last_1m.time_utc + timedelta(seconds=5)
        else:
            start_time = None

        end_time = datetime.now(timezone.utc).replace(second=0, microsecond=0)
        query = session.query(model_5s).order_by(model_5s.time_utc.asc())

        if start_time:
            query = query.filter(model_5s.time_utc >= start_time, model_5s.time_utc < end_time)
        else:
            query = query.filter(model_5s.time_utc < end_time)

        rows = query.all()
        if not rows:
            print(f"[{symbol}] ⚠ No 5s data to resample.", flush=True)
            return None

        df = pd.DataFrame([{ "time_utc": r.time_utc, "open": r.open_price, "high": r.high_price,
                             "low": r.low_price, "close": r.close_price, "volume": r.volume } for r in rows])
        df.set_index("time_utc", inplace=True)
        df.sort_index(inplace=True)

        grouped = df.resample("1min", label="left")
        resampled_rows = []

        for ts, group in grouped:
            if group.empty:
                continue
            total_vol = group["volume"].sum()
            if total_vol == 0:
                o, h, l, c, v = group["open"].iloc[0], group["high"].max(), group["low"].min(), group["close"].iloc[-1], 0
            else:
                nz = group[group["volume"] > 0]
                if nz.empty: continue
                o, h, l, c, v = nz["open"].iloc[0], nz["high"].max(), nz["low"].min(), nz["close"].iloc[-1], int(nz["volume"].sum())
            resampled_rows.append((ts, o, h, l, c, v))

        if not resampled_rows:
            print(f"[{symbol}] ⏭ Nothing to resample.", flush=True)
            return None

        existing_times = set(r[0] for r in session.query(model_1m.time_utc)
                             .filter(model_1m.time_utc.in_([r[0] for r in resampled_rows])).all())

        to_insert = [model_1m(time_utc=ts, open_price=o, high_price=h, low_price=l, close_price=c, volume=v)
                     for ts, o, h, l, c, v in resampled_rows if ts not in existing_times]

        if to_insert:
            session.add_all(to_insert)
            try:
                session.commit()
                print(f"[{symbol}] ✅ Inserted {len(to_insert)} new 1m bars.", flush=True)
                return to_insert[-1].time_utc  # Return last inserted ts
            except Exception as e:
                session.rollback()
                print(f"[{symbol}] ❌ Insert error: {e}")
        return None

# Generic resampler

def resample_5m_to_higher(symbol, interval, model_1m, model_target, end_time):
    with get_db_session() as session:
        last = session.query(model_target).order_by(model_target.time_utc.desc()).first()
        start_time = last.time_utc + timedelta(minutes=5) if last else None

        query = session.query(model_1m).order_by(model_1m.time_utc.asc())
        if start_time:
            query = query.filter(model_1m.time_utc >= start_time)
        if end_time:
            query = query.filter(model_1m.time_utc < end_time)

        rows = query.all()
        if not rows:
            return

        df = pd.DataFrame([{ "time_utc": r.time_utc, "open": r.open_price, "high": r.high_price,
                             "low": r.low_price, "close": r.close_price, "volume": r.volume } for r in rows])
        df.set_index("time_utc", inplace=True)
        df.sort_index(inplace=True)

        grouped = df.resample(f"{interval}min", label="left")
        resampled_rows = []

        for ts, group in grouped:
            if group.empty:
                continue

            if group["volume"].sum() == 0:
                # All volumes are zero — use all bars
                o = group["open"].iloc[0]
                h = group["high"].max()
                l = group["low"].min()
                c = group["close"].iloc[-1]
                v = 0
            else:
                # Use only non-zero volume bars
                nz = group[group["volume"] > 0]
                o = nz["open"].iloc[0]
                h = nz["high"].max()
                l = nz["low"].min()
                c = nz["close"].iloc[-1]
                v = int(nz["volume"].sum())

            # 🔹 Debug log: show the bars being combined
            print(f"[{symbol}-{interval}m] Source bars for {ts} to {ts + timedelta(minutes=interval)}:")
            for idx, row in group.iterrows():
                print(f"    {idx}  O:{row['open']}  H:{row['high']}  L:{row['low']}  C:{row['close']}  V:{row['volume']}")
            print(f"➡ Resampled Bar: {ts}  O:{o}  H:{h}  L:{l}  C:{c}  V:{v}")
            
            resampled_rows.append((ts, o, h, l, c, v))
        existing = set(r[0] for r in session.query(model_target.time_utc)
                       .filter(model_target.time_utc.in_([r[0] for r in resampled_rows])).all())

        to_insert = [model_target(time_utc=ts, open_price=o, high_price=h, low_price=l, close_price=c, volume=v)
                     for ts, o, h, l, c, v in resampled_rows if ts not in existing]

        if to_insert:
            session.add_all(to_insert)
            try:
                session.commit()
                print(f"[{symbol}-{interval}m] ✅ Inserted {len(to_insert)} bars.", flush=True)
            except Exception as e:
                session.rollback()
                print(f"[{symbol}-{interval}m] ❌ Insert error: {e}")


# Trigger all intervals (5m, 15m, 30m, 60m) unconditionally — used for first-time run
def trigger_all_higher_resamples_once(symbol, last_ts):
    now = last_ts - timedelta(minutes=1)
    rounded_end_times = {
        # 5: now.replace(minute=(now.minute // 5) * 5, second=0, microsecond=0),
        15: now.replace(minute=(now.minute // 15) * 15, second=0, microsecond=0),
        30: now.replace(minute=(now.minute // 30) * 30, second=0, microsecond=0),
        60: now.replace(minute=0, second=0, microsecond=0),
    }

    checks = [
        # (5, MODEL_1M_MAP[symbol], MODEL_5M_MAP[symbol]),
        (15, MODEL_5M_MAP[symbol], MODEL_15M_MAP[symbol]),
        (30, MODEL_5M_MAP[symbol], MODEL_30M_MAP[symbol]),
        (60, MODEL_5M_MAP[symbol], MODEL_60M_MAP[symbol]),
    ]

    for interval, m1, mt in checks:
        end_time = rounded_end_times[interval]
        print(f"[{symbol}-{interval}m] Triggering resample to {end_time}...", flush=True)
        threading.Thread(target=resample_5m_to_higher, args=(symbol, interval, m1, mt, end_time)).start()


# Trigger higher intervals after 1m insert
def trigger_higher_resample(symbol, last_ts, force=False):
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    rounded_end_times = {
        # 5: now.replace(minute=(now.minute // 5) * 5, second=0, microsecond=0),
        15: now.replace(minute=(now.minute // 15) * 15, second=0, microsecond=0),
        30: now.replace(minute=(now.minute // 30) * 30, second=0, microsecond=0),
        60: now.replace(minute=0, second=0, microsecond=0),
    }

    checks = [
        # (5, MODEL_1M_MAP[symbol], MODEL_5M_MAP[symbol], now.minute % 5 == 0),
        (15, MODEL_5M_MAP[symbol], MODEL_15M_MAP[symbol], now.minute % 15 == 0),
        (30, MODEL_5M_MAP[symbol], MODEL_30M_MAP[symbol], now.minute % 30 == 0),
        (60, MODEL_5M_MAP[symbol], MODEL_60M_MAP[symbol], now.minute % 60 == 0),
    ]

    for interval, m1, mt, should_trigger in checks:
        if should_trigger or force:
            end_time = rounded_end_times[interval]


            def delayed_resample(delay, symbol=symbol, interval=interval, m1=m1, mt=mt, end_time=end_time):
                time.sleep(delay)
                print(f"[{symbol}-{interval}m] 🕒 Delayed Resample (t+{delay}s) to {end_time}")

                start_time = end_time
                true_end_time = end_time + timedelta(minutes=interval)

                with get_db_session() as session:
                    query = session.query(m1).filter(
                        m1.time_utc >= start_time,
                        m1.time_utc < true_end_time
                    ).order_by(m1.time_utc.asc()).all()

                    if not query:
                        print(f"[{symbol}-{interval}m] ⚠ Not enough 5m data to resample after {delay}s.")
                        return

                    df = pd.DataFrame([{
                        "time_utc": r.time_utc,
                        "open": r.open_price,
                        "high": r.high_price,
                        "low": r.low_price,
                        "close": r.close_price,
                        "volume": r.volume
                    } for r in query])

                    df.set_index("time_utc", inplace=True)
                    df.sort_index(inplace=True)

                    # 🔹 Print the bars that are being combined
                    print(f"[{symbol}-{interval}m] Source bars for {start_time} to {true_end_time}:")
                    for idx, row in df.iterrows():
                        print(f"    {idx}  O:{row['open']}  H:{row['high']}  L:{row['low']}  C:{row['close']}  V:{row['volume']}")

                    # Calculate OHLCV
                    if df["volume"].sum() == 0:
                        o = df["open"].iloc[0]
                        h = df["high"].max()
                        l = df["low"].min()
                        c = df["close"].iloc[-1]
                        v = 0
                    else:
                        nz = df[df["volume"] > 0]
                        if nz.empty:
                            return
                        o = nz["open"].iloc[0]
                        h = nz["high"].max()
                        l = nz["low"].min()
                        c = nz["close"].iloc[-1]
                        v = int(nz["volume"].sum())

                    # 🔹 Print the final calculated resampled bar
                    print(f"➡ Resampled Bar: {start_time}  O:{o}  H:{h}  L:{l}  C:{c}  V:{v}")

                    existing = session.query(mt).filter(mt.time_utc == start_time).first()
                    if existing:
                        if (existing.open_price == o and existing.high_price == h and
                            existing.low_price == l and existing.close_price == c and
                            existing.volume == v):
                            print(f"[{symbol}-{interval}m] ⏭ No change in bar at {start_time}, skipping update.")
                            return
                        else:
                            print(f"[{symbol}-{interval}m] 🔄 Updating bar at {start_time} due to change.")
                            existing.open_price = o
                            existing.high_price = h
                            existing.low_price = l
                            existing.close_price = c
                            existing.volume = v
                    else:
                        print(f"[{symbol}-{interval}m] ➕ Inserting new bar at {start_time}")
                        session.add(mt(time_utc=start_time, open_price=o, high_price=h,
                                    low_price=l, close_price=c, volume=v))

                    try:
                        session.commit()
                        print(f"[{symbol}-{interval}m] ✅ Committed bar at {start_time}")
                    except Exception as e:
                        session.rollback()
                        print(f"[{symbol}-{interval}m] ❌ Commit error: {e}")

            # Start 2 checks: at 4s and 15s
            threading.Thread(target=delayed_resample, args=(5,)).start()
            threading.Thread(target=delayed_resample, args=(15,)).start()





# Main loop

if __name__ == "__main__":
    symbols = ["ZB", "ZN", "ZF", "ZT"]
    last_minute_triggered = None

    print("🚀 Running one-time immediate resample for all symbols...", flush=True)
    for symbol in symbols:
        # last_ts = resample_5s_to_1m(symbol)
        # if last_ts:
        

        with get_db_session() as session:
            last_1m = session.query(MODEL_5M_MAP[symbol]).order_by(MODEL_5M_MAP[symbol].time_utc.desc()).first()
            if last_1m:
                trigger_all_higher_resamples_once(symbol, last_1m.time_utc)


    print("⏳ Waiting for second == 2 to start 1m resampling loop...", flush=True)

    while True:
        now = datetime.now(timezone.utc)
        current_minute = now.minute

        if now.second == 8 and current_minute != last_minute_triggered:
            if current_minute % 15 == 0: # Trigger every 15 minutes

                last_minute_triggered = current_minute
                print(f"\n🕒 {now.strftime('%Y-%m-%d %H:%M:%S')} — Resampling 1m...")

                for symbol in symbols:
                    def task(symbol=symbol):
                        # last_ts = resample_5s_to_1m(symbol)
                        # if last_ts:
                        #     trigger_higher_resample(symbol, last_ts)
                        with get_db_session() as session:
                            last_1m = session.query(MODEL_5M_MAP[symbol]).order_by(MODEL_5M_MAP[symbol].time_utc.desc()).first()
                            if last_1m:
                                trigger_higher_resample(symbol, last_1m.time_utc)

                    threading.Thread(target=task).start()

        time.sleep(0.25)
