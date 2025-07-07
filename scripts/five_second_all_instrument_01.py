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
    base_req_id = None  # Shared class-level variable
    req_id_increment = 2

    def __init__(self, symbol, expiry):
        self.symbol = symbol
        self.expiry = expiry

        if TradeApp.base_req_id is None:
            # Initialize only once, based on first symbol
            TradeApp.base_req_id = 1000 + abs(hash(symbol)) % 500
            self.req_id = TradeApp.base_req_id
        else:
            # Use last req_id + 2 for next instance
            TradeApp.base_req_id += TradeApp.req_id_increment
            self.req_id = TradeApp.base_req_id

        EClient.__init__(self, self)


    def convert_time(self, timestamp):
        utc_time = datetime.fromtimestamp(timestamp, tz=timezone.utc)
        return utc_time.astimezone(pytz.timezone("Asia/Kolkata")).strftime('%Y-%m-%d %H:%M:%S')

    def realtimeBar(self, reqId, time_, open_, high, low, close, volume, wap, count):
        if reqId != self.req_id:
            return

        readable_time = self.convert_time(time_)
        print(f"[{self.symbol}] Time: {readable_time}, O: {open_}, H: {high}, L: {low}, C: {close}, V: {volume}, WAP: {wap}")
       
        if volume == 0:  # still print, but skip DB insert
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

    def start(self):
        ip = os.getenv('ip')
        print(f"Connecting to IBKR at {ip} with client ID {self.req_id}...")
        print(f"Connecting to IB for {self.symbol} with request ID {self.req_id}...")

        self.connect(ip, 4002, clientId=self.req_id)
        connected = self.isConnected()
        print(f"[{self.symbol}] Connected: {connected}")

        contract = Contract()
        contract.symbol = self.symbol
        contract.secType = "FUT"
        contract.currency = "USD"
        contract.exchange = "CBOT"
        contract.lastTradeDateOrContractMonth = self.expiry

        self.reqRealTimeBars(self.req_id, contract, 5, "TRADES", 0, [])
        self.run()  # Blocking call inside a thread


    def error(self, reqId, errorCode, errorString, advancedOrderRejectJson=''):
        now = datetime.now(pytz.timezone("Asia/Kolkata")).strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{now}] 🔔 IB ERROR {errorCode}: {errorString} (reqId: {reqId})")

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
        "ZN": "202509",
        "ZB": "202509",
        "ZF": "202509",
        "ZT": "202509",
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
