# scripts/historical_1_min_to_db_02.py
import os
import sys
import time
import pytz
import threading
from datetime import datetime, timedelta, timezone
from dateutil import parser
import subprocess

from ibapi.client import EClient
from ibapi.wrapper import EWrapper
from ibapi.contract import Contract
from ibapi.utils import iswrapper

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from main_app.models.database_table_models import (
    MarketDataZB5m, MarketDataZN5m, MarketDataZF5m, MarketDataZT5m
)
from main_app.dashboard_services.db_connection import get_db_session
from dotenv import load_dotenv

load_dotenv()
# Mapping for symbol → model
SYMBOL_MODEL_MAP = {
    "ZB": MarketDataZB5m,
    "ZN": MarketDataZN5m,
    "ZF": MarketDataZF5m,
    "ZT": MarketDataZT5m,
}

class IBHistoricalApp(EWrapper, EClient):
    base_client_id = None  # shared across all instances
    increment = 2

    def __init__(self, symbol, expiry):
        EClient.__init__(self, self)
        self.symbol = symbol
        self.expiry = expiry
        self.data = []
        self.done = threading.Event()
        self.resample_triggered = False


        # First instance sets the base client ID
        if IBHistoricalApp.base_client_id is None:
            IBHistoricalApp.base_client_id = 9000 + abs(hash(symbol)) % 500
            self.client_id = IBHistoricalApp.base_client_id
        else:
            IBHistoricalApp.base_client_id += IBHistoricalApp.increment
            self.client_id = IBHistoricalApp.base_client_id

    def contract(self):
        c = Contract()
        c.symbol = self.symbol
        c.secType = "FUT"
        c.exchange = "CBOT"
        c.currency = "USD"
        c.lastTradeDateOrContractMonth = "202512"
        return c
    
    def error(self, reqId, errorCode, errorString, advancedOrderRejectJson=''):
        now = datetime.now(pytz.timezone("Asia/Kolkata")).strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{now}] 🔔 IB ERROR {errorCode}: {errorString} (reqId: {reqId})")

    def historicalData(self, reqId, bar):
        time_str = bar.date

        # Inside historicalData():
        self.data.append({
            "time_utc": parser.parse(bar.date).replace(tzinfo=timezone.utc),
            "open_price": bar.open,
            "high_price": bar.high,
            "low_price": bar.low,
            "close_price": bar.close,
            "volume": bar.volume,
        })
        
        # Print last 5 only
        last_five = self.data[-5:]
        print(f"[{self.symbol}] 📊 Last {len(last_five)} bars:")
        for row in last_five:
            print(
                f"[{self.symbol}] {row['time_utc']} | "
                f"O: {row['open_price']}, "
                f"H: {row['high_price']}, "
                f"L: {row['low_price']}, "
                f"C: {row['close_price']}, "
                f"V: {row['volume']}"
            )

    @iswrapper
    def historicalDataEnd(self, reqId, start: str, end: str):
        self.done.set()

    def fetch_and_save(self):
        model_class = SYMBOL_MODEL_MAP[self.symbol]

        # --- Establish IBKR connection once ---
        ip = os.getenv('ip')
        client_id = self.client_id
        print(f"[{self.symbol}] Connecting with client ID: {client_id}")
        self.connect(ip, 4002, clientId=client_id)
        print(f"[{self.symbol}] Connected to IBKR API at {ip} with client ID {client_id}")
        connected = self.isConnected()
        print(f"[{self.symbol}] Connected: {connected}")

        api_thread = threading.Thread(target=self.run, daemon=True)
        api_thread.start()
        time.sleep(3)

        # run_count = 0
        try:

        # while run_count < 3:
            while True:
                # 🟢 Run 1: Immediately, Runs 2 & 3: Wait for second == 2
                # if run_count == 0 or datetime.utcnow().second == 2:
                now = datetime.utcnow()
                if now.minute % 5 == 0 and now.second == 6:
                    # print(f"[{self.symbol}] 🔁 Run {run_count + 1}/3 started")
                    print(f"[{self.symbol}] 🔁 New fetch cycle started at {datetime.utcnow()}")

                    self.data = []
                    self.done.clear()

                    # --- Determine fetch range ---
                    with get_db_session() as session:
                        last_record = session.query(model_class).order_by(model_class.time_utc.desc()).first()
                        if last_record:
                            start_time = last_record.time_utc + timedelta(minutes=1)
                            days = (datetime.now(timezone.utc) - start_time).days
                            if days <= 0:
                                print(f"[{self.symbol}] Data may be up to date. Fetching last 1 day for safety.")
                                days = 2
                        else:
                            days = 7
                            start_time = datetime.now(timezone.utc) - timedelta(days=days)

                        print(f"[{self.symbol}] Fetching {days} days of 1m bars from {start_time} at ")

                    duration_str = f"{days} D"
                    query_time = datetime.now(timezone.utc).strftime("%Y%m%d-%H:%M:%S")

                    # --- Historical data request ---
                    self.reqHistoricalData(
                        reqId=client_id,
                        contract=self.contract(),
                        endDateTime='',
                        durationStr=duration_str,
                        barSizeSetting='5 mins',
                        whatToShow='TRADES',
                        useRTH=0,
                        formatDate=1,
                        keepUpToDate=False,
                        chartOptions=[]
                    )

                    print(f"[{self.symbol}] Requesting historical data... Query time: {query_time}")

                    self.done.wait(timeout=120)

                    # --- Save to DB ---
                    # --- Save to DB ---
                    if self.data:
                        current_minute_utc = datetime.utcnow().replace(second=0, microsecond=0, tzinfo=timezone.utc)

                        # Filter out volume == 0, but print them
                        for row in self.data:
                            if row["volume"] == 0:
                                print(f"[{self.symbol}] ⏭ Skipped 0-volume bar: {row['time_utc']}")
                        
                        self.data = [
                            row for row in self.data
                            if row["time_utc"] < current_minute_utc and row["volume"] > 0
                        ]

                        with get_db_session() as session:
                            existing_times = set(
                                r[0] for r in session.query(model_class.time_utc).filter(
                                    model_class.time_utc.in_([row["time_utc"] for row in self.data])
                                ).all()
                            )

                            new_records = [
                                model_class(**row)
                                for row in self.data
                                if row["time_utc"] not in existing_times
                            ]

                            if new_records:
                                session.add_all(new_records)
                                try:
                                    session.commit()
                                    print(f"[{self.symbol}] ✅ Inserted {len(new_records)} new bars:")
                                    # 🔁 Trigger resample only once
                                    if not self.resample_triggered:
                                        self.trigger_resample()
                                        self.resample_triggered = True
                                    for rec in new_records:
                                        print(f" Inserted [{self.symbol}] ✅ {rec.time_utc} | O: {rec.open_price}, H: {rec.high_price}, L: {rec.low_price}, C: {rec.close_price}, V: {rec.volume}")

                                except Exception as e:
                                    session.rollback()
                                    print(f"[{self.symbol}] ❌ DB Error during insert: {e}")
                            else:
                                print(f"[{self.symbol}] ⏭ No new data to insert.")
                    else:
                        print(f"[{self.symbol}] ⚠ No data received.")

                    # run_count += 1

                time.sleep(0.5)  # Avoid CPU hog, wait for .second == 2
                continue

            # --- Disconnect only after 3 runs ---
            # self.disconnect()
            # api_thread.join(timeout=2)
            # print(f"[{self.symbol}] 🛑 Completed all 3 runs and disconnected.")
            # run resample code here

        except KeyboardInterrupt:
                print(f"[{self.symbol}] 🛑 KeyboardInterrupt received. Disconnecting...")
                self.disconnect()
        except Exception as e:
            print(f"[{self.symbol}] ❌ Error during data fetch: {e}")
            self.disconnect()
        finally:
            if self.isConnected():
                self.disconnect()
            print(f"[{self.symbol}] 🛑 Disconnected from IBKR API.")
    
    def trigger_resample(self):
        try:
            print("🚀 Triggering resample_all via Supervisor...")
            result = subprocess.run(["supervisorctl", "restart", "resample_all"], capture_output=True, text=True)
            
            if result.returncode == 0:
                print(f"✅ Resample start triggered:\n{result.stdout.strip()}")
            else:
                print(f"❌ Failed to trigger resample:\n{result.stderr.strip()}")
        except Exception as e:
            print(f"🔥 Error while triggering resample: {e}")


def start_thread(symbol, expiry):
    app = IBHistoricalApp(symbol, expiry)
    t = threading.Thread(target=app.fetch_and_save)
    t.start()
    return t

def main():
    instruments = {
        "ZB": "202512",
        "ZN": "202512",
        "ZF": "202512",
        "ZT": "202512",
    }

    threads = []
    for symbol, expiry in instruments.items():
        threads.append(start_thread(symbol, expiry))

    for t in threads:
        t.join()

    print("✅ All historical 1-minute data fetched and saved.")



if __name__ == "__main__":
    main()
