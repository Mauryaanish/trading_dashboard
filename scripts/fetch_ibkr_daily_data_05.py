# scripts/fetch_daily_ohlcv_to_console.py

import os
import sys
import time
import pytz
import threading
from datetime import datetime
from ibapi.client import EClient
from ibapi.wrapper import EWrapper
from ibapi.contract import Contract
from ibapi.common import BarData
from dotenv import load_dotenv

# Add project path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from main_app.models.database_table_models import (
    MarketDataZB1d, MarketDataZN1d, MarketDataZF1d, MarketDataZT1d
)
from main_app.dashboard_services.db_connection import get_db_session

# Load environment variables
load_dotenv()


SYMBOL_TABLE_MAPPING = {
    "ZB": MarketDataZB1d,
    "ZN": MarketDataZN1d,
    "ZF": MarketDataZF1d,
    "ZT": MarketDataZT1d,
}


class IBDailyFetcher(EWrapper, EClient):
    def __init__(self):
        EClient.__init__(self, self)
        self.data_ready = False
        self.daily_bar = None
        self.current_symbol = None
        self.expiry = None

    def contract(self, symbol, expiry):
        c = Contract()
        c.symbol = symbol
        c.secType = "FUT"
        c.exchange = "CBOT"
        c.currency = "USD"
        c.lastTradeDateOrContractMonth = expiry
        return c

    def historicalData(self, reqId: int, bar: BarData):
        self.daily_bar = bar
        print(f"[{self.current_symbol}] {bar.date} | O:{bar.open} H:{bar.high} L:{bar.low} C:{bar.close} V:{bar.volume}")

    def historicalDataEnd(self, reqId: int, start: str, end: str):
        print(f"[{self.current_symbol}] ✅ Data fetch complete.")
        self.data_ready = True

    def error(self, reqId, errorCode, errorString, advancedOrderRejectJson=''):
        now = datetime.now(pytz.timezone("Asia/Kolkata")).strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{now}] ❌ ERROR {errorCode}: {errorString} (reqId: {reqId})")
        if errorCode in [162, 200, 300, 354]:
            self.data_ready = True

    def fetch_daily_bar(self, symbol, expiry):
        self.current_symbol = symbol
        self.expiry = expiry
        self.daily_bar = None
        self.data_ready = False

        self.reqHistoricalData(
            reqId=1,
            contract=self.contract(symbol, expiry),
            endDateTime="",
            durationStr="1 D",
            barSizeSetting="1 day",
            whatToShow="TRADES",
            useRTH=1,
            formatDate=1,
            keepUpToDate=False,
            chartOptions=[]
        )

        # Wait for response
        timeout = time.time() + 15
        while not self.data_ready and time.time() < timeout:
            time.sleep(0.1)

        if self.daily_bar:
            try:
                dt_utc = datetime.strptime(self.daily_bar.date, "%Y%m%d")
                model = SYMBOL_TABLE_MAPPING[symbol]
                row = model(
                    time_utc=dt_utc,
                    open_price=self.daily_bar.open,
                    high_price=self.daily_bar.high,
                    low_price=self.daily_bar.low,
                    close_price=self.daily_bar.close,
                    volume=self.daily_bar.volume
                )

                with get_db_session() as session:
                    session.merge(row)
                    session.commit()

                print(f"[{symbol}] ✅ Saved to DB.")
            except Exception as e:
                session.rollback()
                print(f"[{symbol}] ❌ DB Save Error:", e)
        else:
            print(f"[{symbol}] ⚠️ No data received.")


def main():
    instruments = {
        "ZB": "202509",
        "ZN": "202509",
        "ZF": "202509",
        "ZT": "202509",
    }

    app = IBDailyFetcher()
    ip = os.getenv("ip", "127.0.0.1")
    port = int(os.getenv("port", 4002))
    print(f"🔌 Connecting to IBKR at {ip}:{port}...")
    app.connect(ip, port, clientId=9200)

    time.sleep(1)
    app_thread = threading.Thread(target=app.run, daemon=True)
    app_thread.start()

    for symbol, expiry in instruments.items():
        print(f"🚀 Fetching daily data for {symbol}...")
        app.fetch_daily_bar(symbol, expiry)
        time.sleep(1)

    app.disconnect()
    print("🎉 All daily OHLCV fetches complete.")
    

if __name__ == "__main__":
    main()
