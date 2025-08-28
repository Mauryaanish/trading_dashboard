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
        self.daily_bars = []
        self.current_symbol = None
        self.expiry = None

    def contract(self, symbol, expiry):
        print(f"📄 Building contract for {symbol} {expiry}")
        c = Contract()
        c.symbol = symbol
        c.secType = "FUT"
        c.exchange = "CBOT"
        c.currency = "USD"
        c.lastTradeDateOrContractMonth = expiry
        return c

    def historicalData(self, reqId: int, bar: BarData):
        print(f"[{self.current_symbol}] 📊 Received bar: {bar.date} | O:{bar.open} H:{bar.high} L:{bar.low} C:{bar.close} V:{bar.volume}")
        self.daily_bars.append(bar)

    def historicalDataEnd(self, reqId: int, start: str, end: str):
        print(f"[{self.current_symbol}] ✅ Data fetch complete for request {reqId}. Start: {start}, End: {end}")
        self.data_ready = True

    def error(self, reqId, errorCode, errorString, advancedOrderRejectJson=''):
        now = datetime.now(pytz.timezone("Asia/Kolkata")).strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{now}] ❌ ERROR {errorCode}: {errorString} (reqId: {reqId})")
        if errorCode in [162, 200, 300, 354]:
            self.data_ready = True

    def fetch_daily_bar(self, symbol, expiry):
        print(f"🔍 Starting fetch for {symbol} - expiry {expiry}")
        self.current_symbol = symbol
        self.expiry = expiry
        self.daily_bars = []
        self.data_ready = False

        self.reqHistoricalData(
            reqId=1,
            contract=self.contract(symbol, expiry),
            endDateTime="",
            durationStr="30 D",
            barSizeSetting="1 day",
            whatToShow="TRADES",
            useRTH=0,
            formatDate=1,
            keepUpToDate=False,
            chartOptions=[]
        )

        # Wait for response
        timeout = time.time() + 15
        print(f"⏳ Waiting for data for {symbol} (max 15 seconds)...")
        while not self.data_ready and time.time() < timeout:
            time.sleep(0.1)

        if self.daily_bars:
            try:
                # Sort bars by date (ascending)
                self.daily_bars.sort(key=lambda bar: bar.date)

                print(f"💾 Preparing to save data for {symbol}")
                model = SYMBOL_TABLE_MAPPING[symbol]
                with get_db_session() as session:
                    for bar in self.daily_bars:
                        dt_utc = datetime.strptime(bar.date, "%Y%m%d")
                        print(f"🔎 Checking DB for {symbol} at {dt_utc}")
                        
                        # Query DB in ascending order by time_utc
                        existing = session.query(model).filter_by(time_utc=dt_utc).first()

                        if existing:
                            diffs = []
                            if round(existing.open_price, 5) != round(bar.open, 5):
                                diffs.append(f"open: {existing.open_price} → {bar.open}")
                                existing.open_price = bar.open
                            if round(existing.high_price, 5) != round(bar.high, 5):
                                diffs.append(f"high: {existing.high_price} → {bar.high}")
                                existing.high_price = bar.high
                            if round(existing.low_price, 5) != round(bar.low, 5):
                                diffs.append(f"low: {existing.low_price} → {bar.low}")
                                existing.low_price = bar.low
                            if round(existing.close_price, 5) != round(bar.close, 5):
                                diffs.append(f"close: {existing.close_price} → {bar.close}")
                                existing.close_price = bar.close
                            if round(existing.volume, 2) != round(bar.volume, 2):
                                diffs.append(f"volume: {existing.volume} → {bar.volume}")
                                existing.volume = bar.volume

                            if diffs:
                                print(f"📝 Updated {symbol} for {dt_utc.date()} | " + ", ".join(diffs))
                            else:
                                print(f"[{symbol}] ⏩ No change needed for {dt_utc.date()}")

                        else:
                            print(f"[{symbol}] ➕ Inserting new row for {dt_utc.date()}")
                            new_row = model(
                                time_utc=dt_utc,
                                open_price=bar.open,
                                high_price=bar.high,
                                low_price=bar.low,
                                close_price=bar.close,
                                volume=bar.volume
                            )
                            session.add(new_row)

                    print(f"📤 Committing DB changes for {symbol}")
                    session.commit()
            except Exception as e:
                print(f"[{symbol}] ❌ DB Save Error:", e)
                session.rollback()
        else:
            print(f"[{symbol}] ⚠️ No data received from IBKR.")


def main():
    instruments = {
        "ZB": "202512",
        "ZN": "202512",
        "ZF": "202512",
        "ZT": "202512",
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
        print(f"\n🚀 Fetching last 5 daily bars for {symbol}...")
        app.fetch_daily_bar(symbol, expiry)
        time.sleep(1)

    app.disconnect()
    print("🎉 All daily OHLCV fetches complete.")


if __name__ == "__main__":
    main()
