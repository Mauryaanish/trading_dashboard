# scripts/five_second_all_instrument_01.py
import threading
import time
import os
import sys
from datetime import datetime, timezone
from decimal import Decimal

import pytz
from ibapi.client import EClient
from ibapi.wrapper import EWrapper
from ibapi.contract import Contract
from sqlalchemy.dialects.postgresql import insert
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from main_app.models.database_table_models import (
    MarketDataZB5s, MarketDataZN5s, MarketDataZF5s, MarketDataZT5s
)
from main_app.dashboard_services.db_connection import get_db_session

# Symbol to DB table mapping
SYMBOL_MODEL_MAP = {
    "ZB": MarketDataZB5s,
    "ZN": MarketDataZN5s,
    "ZF": MarketDataZF5s,
    "ZT": MarketDataZT5s,
}

class TradeApp(EWrapper, EClient):
    base_client_id = None
    increment = 2

    def __init__(self, symbol, expiry):
        EClient.__init__(self, self)
        self.symbol = symbol
        self.expiry = expiry

        # Handle client ID assignment (shared base)
        if TradeApp.base_client_id is None:
            TradeApp.base_client_id = 8000 + abs(hash(symbol)) % 500
            self.client_id = TradeApp.base_client_id
        else:
            TradeApp.base_client_id += TradeApp.increment
            self.client_id = TradeApp.base_client_id

        self.api_thread = None

    def contract(self):
        c = Contract()
        c.symbol = self.symbol
        c.secType = "FUT"
        c.currency = "USD"
        c.exchange = "CBOT"
        c.lastTradeDateOrContractMonth = self.expiry
        return c

    def convert_time(self, timestamp):
        utc_time = datetime.fromtimestamp(timestamp, tz=timezone.utc)
        return utc_time.astimezone(pytz.timezone("Asia/Kolkata")).strftime('%Y-%m-%d %H:%M:%S')

    def realtimeBar(self, reqId, time_, open_, high, low, close, volume, wap, count):
        if reqId != self.client_id:
            return

        readable_time = self.convert_time(time_)
        print(f"[{self.symbol}] Time: {readable_time}, O: {open_}, H: {high}, L: {low}, C: {close}, V: {volume}, WAP: {wap}")
       
        if volume == 0:
            return

        model_class = SYMBOL_MODEL_MAP.get(self.symbol)
        if not model_class:
            print(f"[{self.symbol}] ❌ No model class found.")
            return

        with get_db_session() as session:
            try:
                insert_stmt = insert(model_class).values(
                    time_utc=datetime.fromtimestamp(time_, tz=timezone.utc),
                    open_price=open_,
                    high_price=high,
                    low_price=low,
                    close_price=close,
                    volume=volume,
                    wap=wap,
                    count=count
                ).on_conflict_do_nothing(index_elements=['time_utc'])

                session.execute(insert_stmt)
                session.commit()
            except Exception as e:
                session.rollback()
                print(f"[{self.symbol}] ❌ DB Insert Error: {e}")

    def error(self, reqId, errorCode, errorString, advancedOrderRejectJson=''):
        now = datetime.now(pytz.timezone("Asia/Kolkata")).strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{now}] 🔔 IB ERROR {errorCode}: {errorString} (reqId: {reqId})")

    def start(self):
        ip = os.getenv('ip')
        print(f"[{self.symbol}] Connecting to IBKR at {ip} with client ID {self.client_id}")
        self.connect(ip, 4002, clientId=self.client_id)
        time.sleep(2)

        connected = self.isConnected()
        print(f"[{self.symbol}] Connected: {connected}")

        if not connected:
            print(f"[{self.symbol}] ❌ Connection failed.")
            return

        contract = self.contract()
        self.reqRealTimeBars(self.client_id, contract, 5, "TRADES", 0, [])

        # Run the IBKR API client loop in a background thread
        self.api_thread = threading.Thread(target=self.run, daemon=True)
        self.api_thread.start()

    def stop(self):
        print(f"[{self.symbol}] 🛑 Disconnecting from IBKR...")
        self.disconnect()
        if self.api_thread:
            self.api_thread.join(timeout=3)


def clear_existing_data():
    print("🧹 Clearing existing 5s market data tables...")
    with get_db_session() as session:
        try:
            for model in SYMBOL_MODEL_MAP.values():
                num_deleted = session.query(model).delete()
                print(f"🗑️ Cleared {num_deleted} rows from {model.__tablename__}")
            session.commit()
        except Exception as e:
            session.rollback()
            print(f"❌ Error clearing data: {e}")


def start_streaming_thread(symbol, expiry):
    app = TradeApp(symbol, expiry)
    thread = threading.Thread(target=app.start, daemon=True)
    thread.start()

    return thread

def main():
    # Clear existing data before starting new streams
    print("🔄 Clearing existing 5s market data...")
    clear_existing_data()


    instruments = {
        "ZN": "202512",
        "ZB": "202512",
        "ZF": "202512",
        "ZT": "202512",
    }

    threads = []
    for symbol, expiry in instruments.items():
        thread = start_streaming_thread(symbol, expiry)
        threads.append(thread)
        time.sleep(15)  # Delay between each connection

    try:
        while True:
            time.sleep(1.5)
    except KeyboardInterrupt:
        print("🛑 Stopping all real-time streams...")

if __name__ == "__main__":
    main()
