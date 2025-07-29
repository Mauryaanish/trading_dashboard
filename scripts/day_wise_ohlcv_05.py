# scripts/fetch_daily_ohlcv_to_console.py

import os
import time
import pytz
import threading
from datetime import datetime
from ibapi.client import EClient
from ibapi.wrapper import EWrapper
from ibapi.contract import Contract
from ibapi.common import *
from dotenv import load_dotenv

load_dotenv()

class IBHistoricalDailyApp(EWrapper, EClient):
    day_wise_ohlcv_client_id = None
    increment = 2

    def __init__(self, symbol, expiry):
        EClient.__init__(self, self)
        self.symbol = symbol
        self.expiry = "202509"
        self.done = threading.Event()

        # Dynamic client ID logic
        if IBHistoricalDailyApp.day_wise_ohlcv_client_id is None:
            IBHistoricalDailyApp.day_wise_ohlcv_client_id = 9100 + abs(hash(symbol)) % 500
            self.client_id = IBHistoricalDailyApp.day_wise_ohlcv_client_id
        else:
            IBHistoricalDailyApp.day_wise_ohlcv_client_id += IBHistoricalDailyApp.increment
            self.client_id = IBHistoricalDailyApp.day_wise_ohlcv_client_id

    def contract(self):
        c = Contract()
        c.symbol = self.symbol
        c.secType = "FUT"
        c.exchange = "CBOT"
        c.currency = "USD"
        c.lastTradeDateOrContractMonth = self.expiry
        return c

    def historicalData(self, reqId: int, bar: BarData):
        print(f"[{self.symbol}] Date: {bar.date} | O: {bar.open}, H: {bar.high}, L: {bar.low}, C: {bar.close}, V: {bar.volume}")

    def historicalDataEnd(self, reqId: int, start: str, end: str):
        print(f"[{self.symbol}] ✅ Historical data fetch completed.")
        self.done.set()
        self.disconnect()

    def error(self, reqId, errorCode, errorString, advancedOrderRejectJson=''):
        now = datetime.now(pytz.timezone("Asia/Kolkata")).strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{now}] 🔔 IB ERROR {errorCode}: {errorString} (reqId: {reqId})")

    def fetch_daily(self):
        ip = os.getenv("ip", "127.0.0.1")  # fallback to localhost
        print(f"[{self.symbol}] Connecting to IB Gateway at {ip} with client ID {self.client_id}")
        self.connect(ip, 4002, clientId=self.client_id)


        api_thread = threading.Thread(target=self.run, daemon=True)
        api_thread.start()
        time.sleep(1)  # allow connection to stabilize

        # Request 1-day bar
        self.reqHistoricalData(
            reqId=self.client_id,
            contract=self.contract(),
            endDateTime="",
            durationStr="1 D",
            barSizeSetting="1 day",
            whatToShow="TRADES",
            useRTH=1,
            formatDate=1,
            keepUpToDate=False,
            chartOptions=[]
        )

        print(f"[{self.symbol}] Requesting 1-day OHLCV data...")

        # Wait max 10 seconds for response
        self.done.wait(timeout=10)

        if self.isConnected():
            self.disconnect()
        print(f"[{self.symbol}] 🛑 Disconnected from IBKR API.\n")


def start_thread(symbol, expiry):
    app = IBHistoricalDailyApp(symbol, expiry)
    t = threading.Thread(target=app.fetch_daily)
    t.start()
    return t

def main():
    instruments = {
        "ZB": "202509",
        "ZN": "202509",
        "ZF": "202509",
        "ZT": "202509",
    }

    threads = []
    for symbol, expiry in instruments.items():
        threads.append(start_thread(symbol, expiry))

    for t in threads:
        t.join()

    print("✅ All daily OHLCV fetches completed.")


if __name__ == "__main__":
    main()
