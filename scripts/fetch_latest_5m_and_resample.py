import os
import sys
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
from dotenv import load_dotenv
from sqlalchemy.dialects.postgresql import insert

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
load_dotenv()

# DB & models
from main_app.dashboard_services.db_connection import get_engine_and_session
from main_app.models.database_table_models import (
    HistoricalDataZB_5m, HistoricalDataZN_5m,
    HistoricalDataZF_5m, HistoricalDataZT_5m,
    HistoricalDataZB_1m, HistoricalDataZN_1m,
    HistoricalDataZF_1m, HistoricalDataZT_1m
)

engine, Session = get_engine_and_session()

SYMBOL_MODEL_MAP = {
    'ZB': (HistoricalDataZB_5m, HistoricalDataZB_1m),
    'ZN': (HistoricalDataZN_5m, HistoricalDataZN_1m),
    'ZF': (HistoricalDataZF_5m, HistoricalDataZF_1m),
    'ZT': (HistoricalDataZT_5m, HistoricalDataZT_1m),
}


def floor_to_next_5_minute(dt):
    rounded = (dt + timedelta(minutes=5 - dt.minute % 5)).replace(second=0, microsecond=0)
    return rounded.astimezone(timezone.utc) if dt.tzinfo else rounded.replace(tzinfo=timezone.utc)



def resample_5min(symbol, model_5m, model_1m):
    session = Session()
    try:
        latest_5m = session.query(model_5m.time).order_by(model_5m.time.desc()).first()
        if latest_5m:
            print(f"✅ {symbol} — Latest 5m record time: {latest_5m[0]}")
            return

        earliest = session.query(model_1m.time).order_by(model_1m.time.asc()).first()
        latest = session.query(model_1m.time).order_by(model_1m.time.desc()).first()
        if not (earliest and latest):
            print(f"❌ {symbol} — No 1m data available")
            return

        start_time = floor_to_next_5_minute(earliest[0])
        end_time = latest[0]

        print(f"\n🔁 {symbol} — No 5m records, resampling from {start_time} to {end_time}")

        inserted_count = 0

        while start_time + timedelta(minutes=5) <= end_time:
            window_start = start_time
            window_end = start_time + timedelta(minutes=5)

            rows = (
                session.query(model_1m)
                .filter(model_1m.time >= window_start, model_1m.time < window_end)
                .order_by(model_1m.time.asc())
                .all()
            )

            if not rows:
                start_time += timedelta(minutes=5)
                continue

            rows_with_volume = [r for r in rows if r.volume > 0]
            data = rows if not rows_with_volume else rows_with_volume

            open_ = data[0].open
            high = max(r.high for r in data)
            low = min(r.low for r in data)
            close = data[-1].close
            volume = sum(r.volume for r in rows)

            print(f"\n📊 {symbol} {window_start.strftime('%Y-%m-%d %H:%M')} OHLCV:")
            print(f"Open: {open_}, High: {high}, Low: {low}, Close: {close}, Volume: {volume}")
            print(f"📄 Used rows for resampling ({len(data)} of {len(rows)} total):")
            for r in data:
                print(f"  {r.time} | O: {r.open}, H: {r.high}, L: {r.low}, C: {r.close}, V: {r.volume}")

            stmt = insert(model_5m).values(
                time=window_start,
                open=open_,
                high=high,
                low=low,
                close=close,
                volume=volume
            ).on_conflict_do_nothing(index_elements=['time'])

            result = session.execute(stmt)
            if result.rowcount:
                inserted_count += 1

            start_time += timedelta(minutes=5)

        session.commit()
        print(f"\n💾 {symbol} — Inserted {inserted_count} resampled 5m rows into `{model_5m.__tablename__}`")

    except Exception as e:
        session.rollback()
        print(f"❌ {symbol} — Error while inserting: {e}")
    finally:
        session.close()





def main():
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [
            executor.submit(resample_5min, symbol, model_5m, model_1m)
            for symbol, (model_5m, model_1m) in SYMBOL_MODEL_MAP.items()
        ]
        for future in futures:
            future.result()


if __name__ == '__main__':
    main()
