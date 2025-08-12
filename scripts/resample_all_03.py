# scripts/resample_all_03.py
# (Replace/patch the functions and main loop in your script with this code.)
import os
import sys
from datetime import datetime, timedelta, timezone
import threading
import time
import pandas as pd
from datetime import timedelta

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

MODEL_5S_MAP = {"ZN": MarketDataZN5s, "ZB": MarketDataZB5s, "ZF": MarketDataZF5s, "ZT": MarketDataZT5s}
MODEL_5M_MAP = {"ZN": MarketDataZN5m, "ZB": MarketDataZB5m, "ZF": MarketDataZF5m, "ZT": MarketDataZT5m}
MODEL_15M_MAP = {"ZN": MarketDataZN15m, "ZB": MarketDataZB15m, "ZF": MarketDataZF15m, "ZT": MarketDataZT15m}
MODEL_30M_MAP = {"ZN": MarketDataZN30m, "ZB": MarketDataZB30m, "ZF": MarketDataZF30m, "ZT": MarketDataZT30m}
MODEL_60M_MAP = {"ZN": MarketDataZN60m, "ZB": MarketDataZB60m, "ZF": MarketDataZF60m, "ZT": MarketDataZT60m}

# -------------------------
# 5s -> 1m resampler (small fix: start from next minute)
# -------------------------
def resample_5s_to_1m(symbol):
    model_5s = MODEL_5S_MAP[symbol]
    model_1m = {
        "ZN": MarketDataZN1m, "ZB": MarketDataZB1m, "ZF": MarketDataZF1m, "ZT": MarketDataZT1m
    }[symbol]

    with get_db_session() as session:
        last_1m = session.query(model_1m).order_by(model_1m.time_utc.desc()).first()
        if last_1m:
            # start from next full minute after last saved 1m bar
            start_time = last_1m.time_utc + timedelta(minutes=1)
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
            print(f"[{symbol}] ⚠ No 5s data to resample (1m).", flush=True)
            return None

        df = pd.DataFrame([{
            "time_utc": r.time_utc, "open": r.open_price, "high": r.high_price,
            "low": r.low_price, "close": r.close_price, "volume": r.volume
        } for r in rows])
        if df.empty:
            print(f"[{symbol}] ⏭ DataFrame empty after building rows (1m).", flush=True)
            return None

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
                if nz.empty:
                    continue
                o, h, l, c, v = nz["open"].iloc[0], nz["high"].max(), nz["low"].min(), nz["close"].iloc[-1], int(nz["volume"].sum())
            resampled_rows.append((ts, o, h, l, c, v))

        if not resampled_rows:
            print(f"[{symbol}] ⏭ Nothing to resample (1m).", flush=True)
            return None

        ts_list = [r[0] for r in resampled_rows]
        existing = {r[0]: r for r in session.query(model_1m).filter(model_1m.time_utc.in_(ts_list)).all()}

        inserted = 0
        updated = 0
        for ts, o, h, l, c, v in resampled_rows:
            if ts in existing:
                ex = existing[ts]
                # update if changed
                if ex.open_price != o or ex.high_price != h or ex.low_price != l or ex.close_price != c or ex.volume != v:
                    ex.open_price = o
                    ex.high_price = h
                    ex.low_price = l
                    ex.close_price = c
                    ex.volume = v
                    updated += 1
            else:
                session.add(model_1m(time_utc=ts, open_price=o, high_price=h, low_price=l, close_price=c, volume=v))
                inserted += 1

        if inserted or updated:
            try:
                session.commit()
                print(f"[{symbol}] ✅ 1m upsert: inserted={inserted}, updated={updated}.", flush=True)
                # return last inserted/updated ts
                return resampled_rows[-1][0]
            except Exception as e:
                session.rollback()
                print(f"[{symbol}] ❌ 1m upsert commit error: {e}", flush=True)
        else:
            print(f"[{symbol}] ⏭ No changes needed for 1m resample.", flush=True)
        return None

# -------------------------
# 5m -> higher (15/30/60) resampler, with upsert/update logic
# -------------------------
def resample_5m_to_higher(symbol, interval, model_src_5m, model_target, end_time):
    """
    interval: int minutes (15,30,60)
    model_src_5m: 5-minute model (source)
    model_target: target model (15m/30m/60m)
    end_time: the period boundary (e.g. for 15m at 12:00 -> include source bars < 12:00)
    """
    with get_db_session() as session:
        # last existing target bar timestamp
        last_target = session.query(model_target).order_by(model_target.time_utc.desc()).first()
        start_time = (last_target.time_utc + timedelta(minutes=interval)) if last_target else None

        query = session.query(model_src_5m).order_by(model_src_5m.time_utc.asc())
        if start_time:
            query = query.filter(model_src_5m.time_utc >= start_time)
        if end_time:
            # include all source 5m bars strictly before the period boundary
            query = query.filter(model_src_5m.time_utc < end_time)

        rows = query.all()
        if not rows:
            print(f"[{symbol}-{interval}m] ⚠ No 5m source rows in window start={start_time} end={end_time}.", flush=True)
            return

        df = pd.DataFrame([{
            "time_utc": r.time_utc, "open": r.open_price, "high": r.high_price,
            "low": r.low_price, "close": r.close_price, "volume": r.volume
        } for r in rows])
        if df.empty:
            print(f"[{symbol}-{interval}m] ⏭ DataFrame empty after building rows.", flush=True)
            return

        df.set_index("time_utc", inplace=True)
        df.sort_index(inplace=True)

        grouped = df.resample(f"{interval}min", label="left")
        resampled_rows = []
        for ts, group in grouped:
            if group.empty:
                continue

            # when all zero volume
            if group["volume"].sum() == 0:
                o = group["open"].iloc[0]
                h = group["high"].max()
                l = group["low"].min()
                c = group["close"].iloc[-1]
                v = 0
            else:
                nz = group[group["volume"] > 0]
                if nz.empty:
                    continue
                o = nz["open"].iloc[0]
                h = nz["high"].max()
                l = nz["low"].min()
                c = nz["close"].iloc[-1]
                v = int(nz["volume"].sum())

            # debug
            print(f"[{symbol}-{interval}m] Resampling group {ts} (rows: {len(group)}) -> O:{o} H:{h} L:{l} C:{c} V:{v}")
            resampled_rows.append((ts, o, h, l, c, v))

        if not resampled_rows:
            print(f"[{symbol}-{interval}m] ⏭ Nothing to resample after grouping.", flush=True)
            return

        ts_list = [r[0] for r in resampled_rows]
        existing_q = session.query(model_target).filter(model_target.time_utc.in_(ts_list)).all()
        existing = {r.time_utc: r for r in existing_q}

        inserted = 0
        updated = 0
        for ts, o, h, l, c, v in resampled_rows:
            if ts in existing:
                ex = existing[ts]
                if ex.open_price != o or ex.high_price != h or ex.low_price != l or ex.close_price != c or ex.volume != v:
                    ex.open_price = o
                    ex.high_price = h
                    ex.low_price = l
                    ex.close_price = c
                    ex.volume = v
                    updated += 1
            else:
                session.add(model_target(time_utc=ts, open_price=o, high_price=h, low_price=l, close_price=c, volume=v))
                inserted += 1

        if inserted or updated:
            try:
                session.commit()
                print(f"[{symbol}-{interval}m] ✅ Upsert complete inserted={inserted} updated={updated}", flush=True)
            except Exception as e:
                session.rollback()
                print(f"[{symbol}-{interval}m] ❌ Commit error: {e}", flush=True)
        else:
            print(f"[{symbol}-{interval}m] ⏭ No changes needed (already up to date).", flush=True)


# -------------------------
# trigger_higher_resample: compute end_time from CURRENT TIME (not last_ts)
# -------------------------
def trigger_higher_resample(symbol, last_5m_ts, force=False):
    """
    last_5m_ts: timestamp of the last 5-minute bar (for reference only)
    We'll compute end_time based on current UTC time so completed periods are handled.
    """
    now = datetime.now(timezone.utc)

    rounded_end_times = {
        15: now.replace(minute=(now.minute // 15) * 15, second=0, microsecond=0),
        30: now.replace(minute=(now.minute // 30) * 30, second=0, microsecond=0),
        60: now.replace(minute=0, second=0, microsecond=0),
    }

    # models mapping
    checks = [
        (15, MODEL_5M_MAP[symbol], MODEL_15M_MAP[symbol]),
        (30, MODEL_5M_MAP[symbol], MODEL_30M_MAP[symbol]),
        (60, MODEL_5M_MAP[symbol], MODEL_60M_MAP[symbol]),
    ]

    for interval, m_src, m_tgt in checks:
        end_time = rounded_end_times[interval]
        # If end_time is in the future (shouldn't be), skip.
        if end_time > now:
            print(f"[{symbol}-{interval}m] Skipping (end_time > now): end_time={end_time} now={now}", flush=True)
            continue
        print(f"[{symbol}-{interval}m] Triggering resample to period_end={end_time} (now={now})", flush=True)
        threading.Thread(target=resample_5m_to_higher, args=(symbol, interval, m_src, m_tgt, end_time)).start()


# -------------------------
# Main loop (run at second 5 and 15; allow both per minute)
# -------------------------
if __name__ == "__main__":
    symbols = ["ZB", "ZN", "ZF", "ZT"]
    last_run = (None, None)  # (minute, second)

    print("🚀 Running immediate trigger for all symbols (if target bars missing)...", flush=True)
    for symbol in symbols:
        # run a startup attempt to fill higher TFs using latest 5m
        with get_db_session() as session:
            last_5m = session.query(MODEL_5M_MAP[symbol]).order_by(MODEL_5M_MAP[symbol].time_utc.desc()).first()
            if last_5m:
                trigger_higher_resample(symbol, last_5m.time_utc, force=True)

    print("⏳ Waiting for second == 5 or 15 to start resampling loop...", flush=True)
    while True:
        now = datetime.now(timezone.utc)
        minute = now.minute
        second = now.second

        # We only run resampling when minute is multiple of 15 (0,15,30,45)
        if minute % 15 == 0 and second in (9, 15) and (minute, second) != last_run:
            last_run = (minute, second)
            print(f"\n🕒 {now.strftime('%Y-%m-%d %H:%M:%S')} — Resampling pass (sec={second})", flush=True)

            for symbol in symbols:
                def task(symbol=symbol):
                    with get_db_session() as session:
                        last_5m = session.query(MODEL_5M_MAP[symbol]).order_by(MODEL_5M_MAP[symbol].time_utc.desc()).first()
                        if last_5m:
                            # pass last_5m_ts for reference; trigger_higher_resample uses current time
                            trigger_higher_resample(symbol, last_5m.time_utc)
                threading.Thread(target=task).start()

        time.sleep(0.25)
