import os
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from ibapi.client import EClient
from ibapi.wrapper import EWrapper
from ibapi.contract import Contract
from ibapi.common import BarData
import threading
import time
from datetime import datetime, timedelta, timezone  # use only this import for datetime stuff
import pandas as pd

from sqlalchemy import select
from main_app.models.database_table_models import *
from main_app.dashboard_services.db_connection import *

# # Add the project root directory to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

engine, Session = get_engine_and_session()
class MultiSymbolClient(EWrapper, EClient):
    def __init__(self):
        EWrapper.__init__(self)
        EClient.__init__(self, self)
        self.contract_map = {1: HistoricalDataZB_1m, 2: HistoricalDataZN_1m, 3: HistoricalDataZF_1m, 4: HistoricalDataZT_1m}
        self.symbols = {
            1: ("ZB", "202509"),
            2: ("ZN", "202509"),
            3: ("ZF", "202509"),
            4: ("ZT", "202509"),
        }

    def error(self, reqId, errorCode, errorString, advancedOrderRejectJson=''):
        current_time = import_dubai_time()
        print( f"current time {current_time} | Error {reqId}| {errorCode} | {errorString}")

    def historicalData(self, reqId: int, bar: BarData):
        table_class = self.contract_map.get(reqId, None)
        if not table_class:
            return

        try:
            session = Session()
            symbol = self.symbols[reqId][0]

            # Convert bar.date to UTC-aware datetime
            bar_time_str = bar.date.replace('-', ' ')
            try:
                bar_time = datetime.strptime(bar_time_str, "%Y%m%d %H:%M:%S").replace(tzinfo=timezone.utc)
            except ValueError as e:
                print(f"⚠️ Date parsing error: {bar.date} -> {e}")
                return

            print(f"{symbol} | {bar.date} | O: {bar.open} H: {bar.high} L: {bar.low} C: {bar.close} V: {bar.volume}")

            # Check if record with same time exists
            existing = session.query(table_class).filter_by(time=bar_time).first()

            if existing:
                # Update existing record
                existing.open = bar.open
                existing.high = bar.high
                existing.low = bar.low
                existing.close = bar.close
                existing.volume = bar.volume
                print(f"🔁 Updated existing record for {symbol} at {bar_time}")
            else:
                # Insert new record
                new_data = table_class(
                    time=bar_time,
                    open=bar.open,
                    high=bar.high,
                    low=bar.low,
                    close=bar.close,
                    volume=bar.volume
                )
                session.add(new_data)
                print(f"➕ Inserted new record for {symbol} at {bar_time}")

            session.commit()

        except Exception as e:
            session.rollback()
            print(f"❌ DB Error: {e}")

        finally:
            session.close()

    

    def historicalDataEnd(self, reqId: int, start: str, end: str):
        symbol = self.symbols[reqId][0]
        print(f"{symbol} | End of data\n")

    def request_all_symbols(self):
        now = datetime.now(timezone.utc)
        print(f"\n📥 Fetching at: {now.strftime('%H:%M:%S')} UTC")
        try:
            session = Session()
            for reqId, (symbol, expiry) in self.symbols.items():
                contract = Contract()
                contract.symbol = symbol
                contract.secType = "FUT"
                contract.exchange = "CBOT"
                contract.currency = "USD"
                contract.lastTradeDateOrContractMonth = expiry

                table_class = self.contract_map.get(reqId)
            
                if not table_class:
                    continue

                # ✅ Correct usage of table_class to query last row
                last_row = session.query(table_class).order_by(table_class.time.desc()).first()
                if last_row:
                    print(f"🕒 Last record in {symbol}: {last_row.time}")
                    time_diff_seconds = int((now - last_row.time).total_seconds())
                    if time_diff_seconds > 86400:
                        duration_str = '2 D'
                        delay = 900.10
                    else:
                        duration_str = str(time_diff_seconds) + " S"
                        now = datetime.now(timezone.utc)
                        next_minute = now + timedelta(minutes=1)
                        next_run = next_minute.replace(second=7, microsecond=0)
                        delay = (next_run - now).total_seconds()
                        
                    print(f"⏳ Time difference: {duration_str} seconds")
                else:
                    print(f"❌ No records in DB for {symbol}")
                self.reqHistoricalData(
                    reqId=reqId,
                    contract=contract,
                    endDateTime='',
                    durationStr = duration_str,
                    barSizeSetting='1 min',
                    whatToShow='TRADES',
                    useRTH=0,
                    formatDate=1,
                    keepUpToDate=False,
                    chartOptions=[]
                )
                time.sleep(0.1)
                print(f"📊 Requesting {symbol} historical data for {duration_str}...")
                print(f"contract: {contract.symbol}, expiry: {contract.lastTradeDateOrContractMonth}, reqId: {reqId}")
        except Exception as e:
            session.rollback()
        finally:
             session.close() 

        # Schedule next run at the next HH:MM:05 in UTC
        now = datetime.now(timezone.utc)
        next_minute = now + timedelta(minutes=1)
        next_run = next_minute.replace(second=8, microsecond=0)
        delay = (next_run - now).total_seconds()

        print(f"⏭️  Next run scheduled at: {next_run.strftime('%H:%M:%S')} UTC (in {delay:.2f} sec)")
        threading.Timer(delay, self.request_all_symbols).start()


def run_loop(app):
    app.run()


if __name__ == "__main__":
    app = MultiSymbolClient()
    ip = os.getenv('ip')
    port = int(os.getenv('port'))
    client_id = int(os.getenv('historical_data_client_id'))
    
    app.connect(ip, port, client_id)
    print("App is connected",ip, port, client_id)

    thread = threading.Thread(target=run_loop, args=(app,), daemon=True)
    thread.start()

    time.sleep(2)  # Let the connection stabilize

    # Wait until the next `HH:MM:05` in UTC
    now = datetime.now(timezone.utc)
    if now.second >= 3:
        next_run = (now + timedelta(minutes=1)).replace(second=8, microsecond=0)
    else:
        next_run = now.replace(second=8, microsecond=0)
    delay = (next_run - now).total_seconds()

    print(f"First fetch will start at: {next_run.strftime('%H:%M:%S')} UTC (in {delay:.2f} sec)")
    threading.Timer(delay, app.request_all_symbols).start()

    while True:
        time.sleep(1)






