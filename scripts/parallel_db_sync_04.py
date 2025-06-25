import threading
import time
from datetime import timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from dotenv import load_dotenv

load_dotenv()

import os
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
# ✅ Import your pre-declared models
from main_app.models.database_table_models import (
    MarketDataZB1m, MarketDataZB5m, MarketDataZB15m, MarketDataZB30m, MarketDataZB60m,
    MarketDataZN1m, MarketDataZN5m, MarketDataZN15m, MarketDataZN30m, MarketDataZN60m,
    MarketDataZF1m, MarketDataZF5m, MarketDataZF15m, MarketDataZF30m, MarketDataZF60m,
    MarketDataZT1m, MarketDataZT5m, MarketDataZT15m, MarketDataZT30m, MarketDataZT60m,
)

db_user = os.getenv("db_username")
db_pass = os.getenv("db_password")
db_name = os.getenv("db_name")
paper_db_name = os.getenv("db_paper_name")
paper_db_pass = os.getenv("db_paper_password")
db_host = os.getenv("db_ip", "40.172.109.175")  # optional default

# ✅ DB URIs
# LIVE_DB_URI = "postgresql://postgres:FiTrading!123@40.172.109.175:5432/fi_trading"
# PAPER_DB_URI = "postgresql://postgres:FiTrading!123@40.172.109.175:5432/paper_fi_trading"

LIVE_DB_URI = f"postgresql://{db_user}:{db_pass}@{db_host}:5432/{db_name}"
PAPER_DB_URI = f"postgresql://{db_user}:{paper_db_pass}@{db_host}:5432/{paper_db_name}"
print(f"Connecting to Live DB: {LIVE_DB_URI} and Paper DB: {PAPER_DB_URI} db_host: {db_host}")

# 🔄 Symbol & timeframe mappings
INSTRUMENTS = ["zb", "zn", "zf", "zt"]
TIMEFRAMES = ["1min", "5min", "15min", "30min", "60min"]

MODEL_MAPPING = {
    "zb": {
        "1min": MarketDataZB1m, "5min": MarketDataZB5m, "15min": MarketDataZB15m,
        "30min": MarketDataZB30m, "60min": MarketDataZB60m
    },
    "zn": {
        "1min": MarketDataZN1m, "5min": MarketDataZN5m, "15min": MarketDataZN15m,
        "30min": MarketDataZN30m, "60min": MarketDataZN60m
    },
    "zf": {
        "1min": MarketDataZF1m, "5min": MarketDataZF5m, "15min": MarketDataZF15m,
        "30min": MarketDataZF30m, "60min": MarketDataZF60m
    },
    "zt": {
        "1min": MarketDataZT1m, "5min": MarketDataZT5m, "15min": MarketDataZT15m,
        "30min": MarketDataZT30m, "60min": MarketDataZT60m
    }
}

# 🔌 Setup SQLAlchemy engine and sessions
# Engines and sessions (increased pool size to avoid connection timeout)
live_engine = create_engine(
    LIVE_DB_URI,
    pool_size=20,
    max_overflow=10,
    pool_timeout=30,
    pool_pre_ping=True
)

paper_engine = create_engine(
    PAPER_DB_URI,
    pool_size=20,
    max_overflow=10,
    pool_timeout=30,
    pool_pre_ping=True
)


LiveSession = sessionmaker(bind=live_engine)
PaperSession = sessionmaker(bind=paper_engine)

# 🔁 Sync one table
def sync_table(symbol: str, tf: str):
    Model = MODEL_MAPPING[symbol][tf]

    with LiveSession() as live_sess, PaperSession() as paper_sess:
        try:
            # Fetch last row in paper DB
            last_row = paper_sess.query(Model).order_by(Model.time_utc.desc()).first()
            if last_row:
                start_time = last_row.time_utc + timedelta(minutes=1)
                live_rows = live_sess.query(Model).filter(Model.time_utc >= start_time).order_by(Model.time_utc).all()
            else:
                # Full fetch
                live_rows = live_sess.query(Model).order_by(Model.time_utc).all()

            if not live_rows:
                print(f"[{symbol.upper()}-{tf}] ⏭ No new rows to sync.")
                return

            for row in live_rows:
                paper_sess.merge(Model(
                    time_utc=row.time_utc,
                    open_price=row.open_price,
                    high_price=row.high_price,
                    low_price=row.low_price,
                    close_price=row.close_price,
                    volume=row.volume
                ))

            paper_sess.commit()
            print(f"[{symbol.upper()}-{tf}] ✅ Synced {len(live_rows)} rows.")
        except Exception as e:
            paper_sess.rollback()
            print(f"[{symbol.upper()}-{tf}] ❌ Error: {e}")

# 🧵 Run all syncs in parallel
def run_all():
    threads = []
    for symbol in INSTRUMENTS:
        for tf in TIMEFRAMES:
            t = threading.Thread(target=sync_table, args=(symbol, tf))
            t.start()
            threads.append(t)
    for t in threads:
        t.join()

# 🕒 Continuous Sync Loop
if __name__ == "__main__":
    while True:
        print(f"\n🔁 Syncing all tables at {time.strftime('%Y-%m-%d %H:%M:%S')}...")
        run_all()
        time.sleep(60)  # Repeat every minute
