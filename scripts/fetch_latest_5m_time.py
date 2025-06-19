# scripts/fetch_latest_5m_time.py
import os
from datetime import timezone
from concurrent.futures import ThreadPoolExecutor
from dotenv import load_dotenv
import sys

# Allow import from parent directory
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# DB setup
from main_app.dashboard_services.db_connection import get_engine_and_session
from main_app.models.database_table_models import (
    HistoricalDataZB_5m, HistoricalDataZN_5m,
    HistoricalDataZF_5m, HistoricalDataZT_5m,
    HistoricalDataZB_1m, HistoricalDataZN_1m,
    HistoricalDataZF_1m, HistoricalDataZT_1m
)

load_dotenv()
engine, Session = get_engine_and_session()

# Symbol → Models for both 5m and 1m
SYMBOL_MODEL_MAP = {
    'ZB': (HistoricalDataZB_5m, HistoricalDataZB_1m),
    'ZN': (HistoricalDataZN_5m, HistoricalDataZN_1m),
    'ZF': (HistoricalDataZF_5m, HistoricalDataZF_1m),
    'ZT': (HistoricalDataZT_5m, HistoricalDataZT_1m),
}


def fetch_latest_or_time_diff(symbol, model_5m, model_1m):
    session = Session()
    try:
        # Try to get the latest record in the 5m table
        latest = session.query(model_5m.time).order_by(model_5m.time.desc()).first()

        if latest:
            return f"✅ {symbol} — Latest 5m record time: {latest[0]}"
        else:
            # No record — find min and max in 1m table
            earliest = session.query(model_1m.time).order_by(model_1m.time.asc()).first()
            latest_1m = session.query(model_1m.time).order_by(model_1m.time.desc()).first()

            if earliest and latest_1m:
                time_diff = latest_1m[0] - earliest[0]
                return (f"❌ {symbol} — No 5m records. "
                        f"1m range: {earliest[0]} → {latest_1m[0]} "
                        f"⏱️ Duration: {time_diff}")
            else:
                return f"❌ {symbol} — No data in 1m table either."
    finally:
        session.close()


def main():
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [
            executor.submit(fetch_latest_or_time_diff, symbol, model_5m, model_1m)
            for symbol, (model_5m, model_1m) in SYMBOL_MODEL_MAP.items()
        ]

        for future in futures:
            print(future.result())


if __name__ == '__main__':
    main()
