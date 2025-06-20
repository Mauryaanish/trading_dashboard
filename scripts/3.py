import os
import sys
import time
import threading
from datetime import datetime, timedelta, timezone
from ibapi.client import EClient
from ibapi.wrapper import EWrapper
from ibapi.contract import Contract
from ibapi.common import BarData
from sqlalchemy.dialects.postgresql import insert

# Add project root to import paths
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from main_app.dashboard_services.db_connection import get_engine_and_session
from main_app.models.database_table_models import (
    MarketDataZT1m, MarketDataZN1m, MarketDataZB1m, MarketDataZF1m
)

# SQLAlchemy setup
engine, SessionFactory = get_engine_and_session()
def get_session():
    return SessionFactory()

# Request IDs and model mapping
INSTRUMENTS = {
    "ZT": (3001, MarketDataZT1m),
    "ZN": (3002, MarketDataZN1m),
    "ZB": (3003, MarketDataZB1m),
    "ZF": (3004, MarketDataZF1m),
}

class IBApp(EWrapper, EClient):
    def __init__(self):
        EClient.__init__(self, self)
        self.data_buffer = {}
        self.completed = set()
        self.lock = threading.Lock()

    def error(self, reqId, errorCode, errorString, _=None):
        print(f"❌ Error {reqId} | Code {errorCode} | {errorString}")

    def historicalData(self, reqId: int, bar: BarData):
        symbol = [sym for sym, (r_id, _) in INSTRUMENTS.items() if r_id == reqId][0]
        model = INSTRUMENTS[symbol][1]
        try:
            if ' ' in bar.date:
                bar_time = datetime.strptime(bar.date, "%Y%m%d %H:%M:%S").replace(tzinfo=timezone.utc)
            else:
                bar_time = datetime.strptime(bar.date, "%Y%m%d-%H:%M:%S").replace(tzinfo=timezone.utc)
        except ValueError as e:
            print(f"⚠️ Date parse error for {symbol}: {bar.date} | {e}")
            return

        print(f"📊 {symbol} | {bar_time} | O: {bar.open}, H: {bar.high}, L: {bar.low}, C: {bar.close}, V: {bar.volume}")

        with self.lock:
            self.data_buffer.setdefault(symbol, []).append(model(
                time_utc=bar_time,
                open_price=bar.open,
                high_price=bar.high,
                low_price=bar.low,
                close_price=bar.close,
                volume=int(bar.volume)
            ))

    def historicalDataEnd(self, reqId: int, start: str, end: str):
        symbol = [sym for sym, (r_id, _) in INSTRUMENTS.items() if r_id == reqId][0]
        print(f"✅ Finished receiving data for {symbol}")
        self.save_data(symbol)
        self.completed.add(symbol)

        if len(self.completed) == len(INSTRUMENTS):
            print("✅ All instruments completed. Disconnecting.")
            self.disconnect()

    def save_data(self, symbol):
        model = INSTRUMENTS[symbol][1]
        records = self.data_buffer.get(symbol, [])
        if not records:
            print(f"⚠️ No records to save for {symbol}")
            return

        print(f"💾 Attempting to save {len(records)} records for {symbol}")
        session = get_session()
        try:
            inserted_count = 0
            for record in records:
                stmt = insert(model).values(
                    time_utc=record.time_utc,
                    open_price=record.open_price,
                    high_price=record.high_price,
                    low_price=record.low_price,
                    close_price=record.close_price,
                    volume=record.volume
                ).on_conflict_do_nothing(index_elements=['time_utc'])
                result = session.execute(stmt)
                if result.rowcount:
                    inserted_count += 1

            session.commit()
            print(f"✅ Inserted: {inserted_count} | Skipped (duplicates): {len(records) - inserted_count}")
        except Exception as e:
            session.rollback()
            print(f"❌ DB error while saving {symbol}: {e}")
        finally:
            session.close()

    def create_contract(self, symbol):
        contract = Contract()
        contract.symbol = symbol
        contract.secType = "FUT"
        contract.exchange = "CBOT"
        contract.currency = "USD"
        contract.lastTradeDateOrContractMonth = "202509"  # September 2025
        return contract

    def fetch_for_symbol(self, symbol, reqId):
        model = INSTRUMENTS[symbol][1]
        session = get_session()
        try:
            last_record = session.query(model).order_by(model.time_utc.desc()).first()
        finally:
            session.close()

        now = datetime.now(timezone.utc)

        if last_record:
            print(f"🕒 {symbol} | Last DB time: {last_record.time_utc}")
            time_diff_seconds = int((now - last_record.time_utc).total_seconds())

            if time_diff_seconds > 86400:  # > 1 day
                duration_str = '2 D'
                delay = 900.0  # 15 minutes if you want to wait (not used in this function)
            else:
                duration_str = f"{time_diff_seconds} S"
                # Schedule next run at :07 of next minute (not used here, but can be logged)
                next_minute = now + timedelta(minutes=1)
                next_run = next_minute.replace(second=7, microsecond=0)
                delay = (next_run - now).total_seconds()
        else:
            print(f"🆕 {symbol} | No DB data. Fetching last 7 days.")
            duration_str = "7 D"

        print(f"📥 Requesting {symbol} from {now - timedelta(seconds=int(duration_str.split()[0])) if 'S' in duration_str else 'dynamic'} to {now} | Duration: {duration_str}")

        self.reqHistoricalData(
            reqId=reqId,
            contract=self.create_contract(symbol),
            endDateTime="",  # current time
            durationStr=duration_str,
            barSizeSetting="1 min",
            whatToShow="TRADES",
            useRTH=0,
            formatDate=1,
            keepUpToDate=False,
            chartOptions=[]
        )


# def run():
#     app = IBApp()
#     app.connect("40.172.109.175", 4002, clientId=63)
#     print("🔌 Connected to IBKR TWS")

#     thread = threading.Thread(target=app.run, daemon=True)
#     thread.start()

#     time.sleep(2)  # Let IB client warm up

#     for symbol, (reqId, _) in INSTRUMENTS.items():
#         app.fetch_for_symbol(symbol, reqId)
#         time.sleep(1)  # Sequential request delay
#         print(f"📥 Request sent for {symbol} with ReqId {reqId}")

#     # Wait for completion
#     while thread.is_alive():
#         if len(app.completed) == len(INSTRUMENTS):
#             break
#         time.sleep(1)

#     # Give some buffer time to finish disconnect cleanly
#     time.sleep(2)
#     print("🛑 Script exiting now.")

def run():
    app = IBApp()
    app.connect("40.172.109.175", 4002, clientId=63)
    print("🔌 Connected to IBKR TWS")

    thread = threading.Thread(target=app.run, daemon=True)
    thread.start()

    time.sleep(2)  # Let IB client warm up

    fetch_threads = []

    for symbol, (reqId, _) in INSTRUMENTS.items():
        t = threading.Thread(target=app.fetch_for_symbol, args=(symbol, reqId))
        t.start()
        fetch_threads.append(t)
        print(f"🚀 Launched fetch thread for {symbol} (ReqId: {reqId})")

    # Wait for all fetch threads to finish
    for t in fetch_threads:
        t.join()

    # Wait for all data to be received and saved
    while thread.is_alive():
        if len(app.completed) == len(INSTRUMENTS):
            break
        time.sleep(1)

    time.sleep(2)
    print("🛑 Script exiting now.")



if __name__ == "__main__":
    run()
