import os
import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from datetime import datetime
from decimal import Decimal
import os
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from main_app.models.database_table_models import (
    MarketDataZB1m, MarketDataZB5m, MarketDataZB15m, MarketDataZB30m, MarketDataZB60m,
    MarketDataZN1m, MarketDataZN5m, MarketDataZN15m, MarketDataZN30m, MarketDataZN60m,
    MarketDataZF1m, MarketDataZF5m, MarketDataZF15m, MarketDataZF30m, MarketDataZF60m,
    MarketDataZT1m, MarketDataZT5m, MarketDataZT15m, MarketDataZT30m, MarketDataZT60m,
)

# Update this with your actual PostgreSQL URI
DATABASE_URL = "postgresql://postgres:FiTrading!123@40.172.109.175:5432/fi_trading"



engine = create_engine(DATABASE_URL)
Session = sessionmaker(bind=engine)
session = Session()

# Mapping: folder -> interval suffix in model
INTERVAL_FOLDER_MAP = {
    "1_min": "1m",
    "5_min": "5m",
    "15_min": "15m",
    "30_min": "30m",
    "60_min": "60m"
}

# Mapping: symbol -> uppercase used in model class
SYMBOL_MODEL_MAP = {
    "zb": "ZB",
    "zn": "ZN",
    "zf": "ZF",
    "zt": "ZT"
}

# Master map to class names
MODEL_CLASS_MAP = {
    "ZB1m": MarketDataZB1m,
    "ZB5m": MarketDataZB5m,
    "ZB15m": MarketDataZB15m,
    "ZB30m": MarketDataZB30m,
    "ZB60m": MarketDataZB60m,
    "ZN1m": MarketDataZN1m,
    "ZN5m": MarketDataZN5m,
    "ZN15m": MarketDataZN15m,
    "ZN30m": MarketDataZN30m,
    "ZN60m": MarketDataZN60m,
    "ZF1m": MarketDataZF1m,
    "ZF5m": MarketDataZF5m,
    "ZF15m": MarketDataZF15m,
    "ZF30m": MarketDataZF30m,
    "ZF60m": MarketDataZF60m,
    "ZT1m": MarketDataZT1m,
    "ZT5m": MarketDataZT5m,
    "ZT15m": MarketDataZT15m,
    "ZT30m": MarketDataZT30m,
    "ZT60m": MarketDataZT60m,
}

BASE_PATH = "raw_data_continuous_utc"

def insert_data_from_csv(folder, symbol_file):
    interval = INTERVAL_FOLDER_MAP[folder]
    symbol = os.path.splitext(symbol_file)[0]
    key = f"{SYMBOL_MODEL_MAP[symbol]}{interval}"
    model = MODEL_CLASS_MAP.get(key)

    if model is None:
        print(f"❌ Model not found for {key}")
        return

    file_path = os.path.join(BASE_PATH, folder, symbol_file)
    df = pd.read_csv(file_path)

    if df.empty:
        print(f"⚠️ Empty CSV skipped: {file_path}")
        return

    # Rename and parse columns if needed
    df.columns = [col.lower().strip() for col in df.columns]
    df.rename(columns={'time': 'time_utc'}, inplace=True)

    # Convert time string to datetime
    if 'datetime' in df.columns:
        df.rename(columns={'datetime': 'time_utc'}, inplace=True)
    else:
        raise ValueError(f"❌ 'datetime' column not found in {filepath}")

    df['time_utc'] = pd.to_datetime(df['time_utc'], utc=True)


    # Convert rows to list of model instances
    records = []
    for _, row in df.iterrows():
        try:
            obj = model(
                time_utc=row['time_utc'],
                open_price=Decimal(str(row['open'])),
                high_price=Decimal(str(row['high'])),
                low_price=Decimal(str(row['low'])),
                close_price=Decimal(str(row['close'])),
                volume=int(row['volume']) if not pd.isna(row['volume']) else 0
            )
            records.append(obj)
        except Exception as e:
            print(f"❌ Error on row: {row}, Error: {e}")

    # Bulk insert
    try:
        session.bulk_save_objects(records)
        session.commit()
        print(f"✅ Inserted {len(records)} into {key}")
    except Exception as e:
        session.rollback()
        print(f"❌ DB Error for {key}: {e}")

def main():
    for folder in os.listdir(BASE_PATH):
        folder_path = os.path.join(BASE_PATH, folder)
        if not os.path.isdir(folder_path):
            continue
        for file in os.listdir(folder_path):
            if file.endswith(".csv"):
                insert_data_from_csv(folder, file)

if __name__ == "__main__":
    main()
