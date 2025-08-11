# fi_trading/fi_trading_dashboard/raw_data_continuous_utc/append_csv_to_tables.py
import os
import sys
import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from datetime import datetime
from decimal import Decimal

# Add parent directory to path for imports
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from main_app.models.database_table_models import (
    MarketDataZB1m, MarketDataZB5m, MarketDataZB15m, MarketDataZB30m, MarketDataZB60m, MarketDataZB1d,
    MarketDataZN1m, MarketDataZN5m, MarketDataZN15m, MarketDataZN30m, MarketDataZN60m, MarketDataZN1d,
    MarketDataZF1m, MarketDataZF5m, MarketDataZF15m, MarketDataZF30m, MarketDataZF60m, MarketDataZF1d,
    MarketDataZT1m, MarketDataZT5m, MarketDataZT15m, MarketDataZT30m, MarketDataZT60m, MarketDataZT1d,
)

# Update with your actual DB URI
DATABASE_URL = "postgresql://postgres:FiTrading!123@40.172.109.175:5432/fi_trading"

engine = create_engine(DATABASE_URL)
Session = sessionmaker(bind=engine)
session = Session()

# Folder to model suffix mapping
INTERVAL_FOLDER_MAP = {
    "1_min": "1m",
    "5_min": "5m",
    "15_min": "15m",
    "30_min": "30m",
    "60_min": "60m",
    "1_day": "1d",
}

# Symbol to class prefix mapping
SYMBOL_MODEL_MAP = {
    "zb": "ZB",
    "zn": "ZN",
    "zf": "ZF",
    "zt": "ZT"
}

# Full class mapping
MODEL_CLASS_MAP = {
    "ZB1m": MarketDataZB1m, "ZB5m": MarketDataZB5m, "ZB15m": MarketDataZB15m,
    "ZB30m": MarketDataZB30m, "ZB60m": MarketDataZB60m, "ZB1d": MarketDataZB1d,
    "ZN1m": MarketDataZN1m, "ZN5m": MarketDataZN5m, "ZN15m": MarketDataZN15m,
    "ZN30m": MarketDataZN30m, "ZN60m": MarketDataZN60m, "ZN1d": MarketDataZN1d,
    "ZF1m": MarketDataZF1m, "ZF5m": MarketDataZF5m, "ZF15m": MarketDataZF15m,
    "ZF30m": MarketDataZF30m, "ZF60m": MarketDataZF60m, "ZF1d": MarketDataZF1d,
    "ZT1m": MarketDataZT1m, "ZT5m": MarketDataZT5m, "ZT15m": MarketDataZT15m,
    "ZT30m": MarketDataZT30m, "ZT60m": MarketDataZT60m, "ZT1d": MarketDataZT1d,
}

BASE_PATH = "raw_data_continuous_utc"


def insert_data_from_csv(folder, symbol_file):
    interval = INTERVAL_FOLDER_MAP.get(folder)
    symbol = os.path.splitext(symbol_file)[0]
    key = f"{SYMBOL_MODEL_MAP.get(symbol)}{interval}"
    model = MODEL_CLASS_MAP.get(key)

    if not model:
        print(f"❌ Model not found for {key}")
        return

    file_path = os.path.join(BASE_PATH, folder, symbol_file)
    df = pd.read_csv(file_path)

    if df.empty:
        print(f"⚠️ Empty CSV skipped: {file_path}")
        return

    df.columns = [col.lower().strip() for col in df.columns]
    df.rename(columns={'datetime': 'time_utc'}, inplace=True)
    df['time_utc'] = pd.to_datetime(df['time_utc'], utc=True)

    records = []
    skipped_count = 0
    updated_count = 0
    unchanged_count = 0

    for _, row in df.iterrows():
        try:
            time_utc = row['time_utc']
            volume = int(row['volume']) if not pd.isna(row['volume']) else 0

            if volume == 0:
                skipped_count += 1
                print(f"⏭ Skipped zero-volume row: {row.to_dict()}")
                continue

            open_price = Decimal(str(row['open']))
            high_price = Decimal(str(row['high']))
            low_price = Decimal(str(row['low']))
            close_price = Decimal(str(row['close']))

            existing = session.query(model).filter(model.time_utc == time_utc).first()

            if existing:
                # Compare values
                if (existing.open_price != open_price or
                    existing.high_price != high_price or
                    existing.low_price != low_price or
                    existing.close_price != close_price):

                    # Update fields
                    existing.open_price = open_price
                    existing.high_price = high_price
                    existing.low_price = low_price
                    existing.close_price = close_price
                    existing.volume = volume
                    updated_count += 1
                    print(f"🔄 Updated row for {model} {symbol} at {time_utc} | Open: {existing.open_price}={open_price}, High: {existing.high_price}={high_price}, Low: {existing.low_price}={low_price}, Close: {existing.close_price}={close_price}, Volume: {existing.volume}={volume}")


                else:
                    unchanged_count += 1
                    print(f"✅ No change for  {model} {symbol} at {time_utc} | Open: {existing.open_price}={open_price}, High: {existing.high_price}={high_price}, Low: {existing.low_price}={low_price}, Close: {existing.close_price}={close_price}, Volume: {existing.volume}={volume}")

            else:
                # New row
                print(f"Model is {model.__name__}, Time: {time_utc}, Open: {open_price}, High: {high_price}, Low: {low_price}, Close: {close_price}, Volume: {volume}")
                obj = model(
                    time_utc=time_utc,
                    open_price=open_price,
                    high_price=high_price,
                    low_price=low_price,
                    close_price=close_price,
                    volume=volume
                )
                records.append(obj)
                print(f"🆕 Will insert row: {row.to_dict()}")

        except Exception as e:
            print(f"❌ Error on row: {row.to_dict()}, Error: {e}")

    # Commit to DB
    try:
        if records:
            session.bulk_save_objects(records)
        session.commit()
        print(f"\n✅ Summary for {symbol_file} in {folder}:")
        print(f"Inserted: {len(records)} rows")
        print(f"Updated : {updated_count} rows")
        print(f"Skipped : {skipped_count} zero-volume rows")
        print(f"Unchanged: {unchanged_count} rows\n")
    except Exception as e:
        session.rollback()
        print(f"❌ DB Error for {key}: {e}")

def main():
    for folder in os.listdir(BASE_PATH):
        folder_path = os.path.join(BASE_PATH, folder)
        if not os.path.isdir(folder_path):
            continue
        for file in os.listdir(folder_path):
            # Only process ZB CSV files
            if file.lower() == "zt.csv":
                insert_data_from_csv(folder, file)


if __name__ == "__main__":
    main()