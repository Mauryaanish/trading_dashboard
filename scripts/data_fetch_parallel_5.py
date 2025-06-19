# scripts/data_fetch_parallel_5.py

import os
from datetime import datetime, timedelta
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from dotenv import load_dotenv
from concurrent.futures import ThreadPoolExecutor
from sqlalchemy.orm import scoped_session
from main_app.dashboard_services.db_connection import get_engine_and_session
from main_app.models.database_table_models import (
    HistoricalDataZB_1m, HistoricalDataZN_1m,
    HistoricalDataZF_1m, HistoricalDataZT_1m
)
from datetime import datetime, timedelta, timezone

from datetime import timezone

now = datetime.now(timezone.utc)


# Load env vars and get session
load_dotenv()
engine, Session = get_engine_and_session()

# Map of symbols to models
SYMBOL_MODEL_MAP = {
    'ZB': HistoricalDataZB_1m,
    'ZN': HistoricalDataZN_1m,
    'ZF': HistoricalDataZF_1m,
    'ZT': HistoricalDataZT_1m,
}

# Resample windows (e.g., 0–5, 5–10, 10–15 minutes ago)
def get_time_window():
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)

    # Floor to most recent 5-minute mark
    minutes_to_subtract = now.minute % 5
    floored = now - timedelta(minutes=minutes_to_subtract)

    # Go back one full 5-minute window
    start = floored - timedelta(minutes=5)
    end = floored  # inclusive end

    return start, end

def fetch_symbol_data(symbol: str, model, start, end):
    session = Session()
    try:
        result = (
            session.query(model)
            .filter(model.time >= start, model.time <= end)
            .order_by(model.time.asc())
            .all()
        )
    finally:
        session.close()
    return symbol, start.strftime('%H:%M'), end.strftime('%H:%M'), result


def main():
    start, end = get_time_window()

    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = []
        for symbol, model in SYMBOL_MODEL_MAP.items():
            futures.append(executor.submit(fetch_symbol_data, symbol, model, start, end))

        for future in futures:
            symbol, start_str, end_str, rows = future.result()
            print(f"\n📈 {symbol} Data ({start_str} to {end_str}) — {len(rows)} rows Time is {now}")
            for row in rows:
                print(f"  {row.time} | O: {row.open}, H: {row.high}, L: {row.low}, C: {row.close}, V: {row.volume}")

if __name__ == '__main__':
    main()

