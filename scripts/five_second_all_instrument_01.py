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

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from main_app.models.database_table_models import (
    MarketDataZB5s, MarketDataZN5s, MarketDataZF5s, MarketDataZT5s
)
from main_app.dashboard_services.db_connection import get_db_session
from dotenv import load_dotenv

load_dotenv()

# Map each symbol to its SQLAlchemy model
SYMBOL_MODEL_MAP = {
    "ZB": MarketDataZB5s,
    "ZN": MarketDataZN5s,
    "ZF": MarketDataZF5s,
    "ZT": MarketDataZT5s,
}

class TradeApp(EWrapper, EClient):
    def __init__(self, symbol, expiry, req_id):
        EClient.__init__(self, self)
        self.symbol = symbol
        self.expiry = expiry
        self.req_id = req_id

    def convert_time(self, timestamp):
        utc_time = datetime.fromtimestamp(timestamp, tz=timezone.utc)
        return utc_time.astimezone(pytz.timezone("Asia/Kolkata")).strftime('%Y-%m-%d %H:%M:%S')

    def realtimeBar(self, reqId, time_, open_, high, low, close, volume, wap, count):
        if reqId != self.req_id:
            return

        readable_time = self.convert_time(time_)
        print(f"[{self.symbol}] Time: {readable_time}, O: {open_}, H: {high}, L: {low}, C: {close}, V: {volume}, WAP: {wap}")

        model_class = SYMBOL_MODEL_MAP.get(self.symbol)
        if not model_class:
            print(f"[{self.symbol}] ❌ No model class found.")
            return

        with get_db_session() as session:
            try:
                record = model_class(
                    time_utc=datetime.fromtimestamp(time_, tz=timezone.utc),
                    open_price=open_,
                    high_price=high,
                    low_price=low,
                    close_price=close,
                    volume=volume,
                    wap=wap,
                    count=count
                )
                session.add(record)
                session.commit()
            except Exception as e:
                session.rollback()
                print(f"[{self.symbol}] ❌ DB Insert Error: {e}")



    def start(self):
        ip = os.getenv('ip')
        self.connect(ip, 4002, clientId=self.req_id)
        print(f"Connecting to IBKR at {ip} with client ID {self.req_id}...")
        print(f"Connecting to IB for {self.symbol} with request ID {self.req_id}...")
        contract = Contract()
        contract.symbol = self.symbol
        contract.secType = "FUT"
        contract.currency = "USD"
        contract.exchange = "CBOT"
        contract.lastTradeDateOrContractMonth = self.expiry

        self.reqRealTimeBars(self.req_id, contract, 5, "TRADES", 0, [])
        self.run()  # This blocks, so must be in a thread

# Starts one real-time stream per instrument
def start_streaming_thread(symbol, expiry, req_id):
    app = TradeApp(symbol, expiry, req_id)
    thread = threading.Thread(target=app.start, daemon=True)
    thread.start()
    return thread

def main():
    instruments = {
        "ZB": "202509",
        "ZN": "202509",
        "ZF": "202509",
        "ZT": "202509",
    }

    threads = []
    for i, (symbol, expiry) in enumerate(instruments.items(), start=51):
        thread = start_streaming_thread(symbol, expiry, req_id=i)
        threads.append(thread)
        time.sleep(5)

    try:
        while True:
            time.sleep(1.5)
    except KeyboardInterrupt:
        print("Stopping all real-time streams...")

if __name__ == "__main__":
    main()
