import time
import threading
import logging
from datetime import datetime, timedelta
import pytz
from ibapi.client import EClient
from ibapi.wrapper import EWrapper
from ibapi.contract import Contract
from sqlalchemy import create_engine, Column, Integer, Numeric, TIMESTAMP, func
from sqlalchemy.orm import declarative_base, sessionmaker, scoped_session
import os
from main_app.dashboard_services.instruement_price_converter import *
from main_app.dashboard_services.error_save import *
from main_app.models.database_table_models import *
from dotenv import load_dotenv

load_dotenv()



# import data base connection
engine, Session = get_engine_and_session()
# 📡 IB API Client
class IBApp(EWrapper, EClient):
    def __init__(self):
        EClient.__init__(self, self)
        self.is_connected = False
        self.contract_map = {1: HistoricalDataZB_1m, 2: HistoricalDataZN_1m, 3: HistoricalDataZF_1m, 4: HistoricalDataZT_1m}
        self.last_time_map = {}

    def historicalData(self, reqId, bar):
        table_class = self.contract_map.get(reqId, None)
        if not table_class:
            return
        
        session = Session()
        try:
            # print('*********' , bar.date)
            bar_time = datetime.strptime(bar.date, "%Y%m%d %H:%M:%S").replace(tzinfo=pytz.utc) # local for windows
            # print('----' , bar_time)
            # bar_time = datetime.strptime(bar.date, "%Y%m%d-%H:%M:%S").replace(tzinfo=pytz.utc) # for live + ubuntu
            
            last_time = self.last_time_map.get(reqId, None)

            if last_time and bar_time <= last_time:
                #print(f"⚠ Skipping {bar_time} for {table_class.__tablename__} (Already Stored)")
                return

            new_data = table_class(
                time=bar_time, open=bar.open, high=bar.high, low=bar.low, close=bar.close, volume=bar.volume
            )
            session.add(new_data)
            session.commit()
            #print(f"✅ Inserted {bar_time} into {table_class.__tablename__}")

            # count = session.query(table_class).count()
            # if count > 5000:
            #     oldest_record = session.query(table_class).order_by(table_class.time.asc()).first()
            #     if oldest_record:
            #         session.delete(oldest_record)
            #         session.commit()
            #         #print(f"🗑 Deleted oldest record: {oldest_record.time} from {table_class.__tablename__}")
        except Exception as e:
            session.rollback()
            error_msg = f"Error committing data for {table_class.__tablename__}: {e}"
            #logging.error(f"Error committing data for {table_class.__tablename__}: {e}")
            current_datetime = import_dubai_time()
            error_log_save_hist_ltp(current_datetime = current_datetime , error_code = '1', massage = error_msg , py_file ='Historical_error')
        finally:
            session.close()

    def error(self, reqId, errorCode, errorString , advancedOrderRejectJson = ''):
        msg = f"❌ Error {errorCode} on reqId {reqId}: {errorString}"
        current_datetime = import_dubai_time()
        error_log_save_hist_ltp(current_datetime = current_datetime , error_code = errorCode, massage = errorString , py_file ='Historical_error')

    def nextValidId(self, orderId):
        self.is_connected = True

# 📝 Fetch last recorded time
def get_last_saved_time():
    contract_map = {1: HistoricalDataZB_1m, 2: HistoricalDataZN_1m, 3: HistoricalDataZF_1m, 4: HistoricalDataZT_1m}
    last_time_map = {}
    session = Session()
    try:
        for reqId, table_class in contract_map.items():
            last_record = session.query(func.max(table_class.time)).scalar()
            last_time_map[reqId] = last_record if last_record else None
    except Exception as e:
       
        error_msg = f"Error fetching last saved time : {e}"
        current_datetime = import_dubai_time()
        error_log_save_hist_ltp(current_datetime = current_datetime , error_code = '1', massage = error_msg , py_file ='Historical_error')
    finally:
        session.close()
    return last_time_map

# 📝 Create IB Contract
def create_contract(symbol, expiry):
    contract = Contract()
    contract.symbol = symbol
    contract.secType = "FUT"
    contract.exchange = "CBOT"
    contract.currency = "USD"
    contract.lastTradeDateOrContractMonth = expiry
    return contract

# 📡 Fetch Historical Data
def fetch_historical_data(app):
    try:
        expiry_day = os.getenv('expiry_day_historical_ltp')
        contracts = {1: ("ZB", expiry_day), 2: ("ZN", expiry_day), 3: ("ZF", expiry_day), 4: ("ZT", expiry_day)}
        end_time = datetime.now(pytz.utc).strftime("%Y%m%d-%H:%M:%S")
        app.last_time_map = get_last_saved_time()

        for reqId, (symbol, expiry) in contracts.items():
            contract = create_contract(symbol, expiry)
            last_time = app.last_time_map.get(reqId, None)
            
            if last_time:
                duration_seconds = int((datetime.now(pytz.utc) - last_time).total_seconds())
                duration = f"{duration_seconds} S"
                sleep_duration = 70
                if duration_seconds >= 86400:
                    duration = '1 D'
                    sleep_duration = 5000
                # elif duration_seconds <= 172800:
                #     duration = '2 D'
                #     sleep_duration = 10000
                # elif duration_seconds <= 259200:
                #     duration = '3 D'
                #     sleep_duration = 15000
                # else:
                #     duration = '4 D'
                #     sleep_duration = 20000
            else:
                duration = "1 D"
                sleep_duration = 5000

            # print(f"📡 Requesting {symbol} data ({duration})")
            app.reqHistoricalData(reqId, contract, end_time, duration, "1 min", "TRADES", 0, 1, False, [])

        time.sleep(5)
        return sleep_duration
    except Exception as e:
        
        error_msg = f"Error during fetch_historical_data : {e}"
        current_datetime = import_dubai_time()
        error_log_save_hist_ltp(current_datetime = current_datetime , error_code = '1', massage = error_msg , py_file ='Historical_error')
        return 60

# 🚀 Main Function
def main():
    app = IBApp()
    try:
        ip = os.getenv('ip')
        port = 4002
        client_id = os.getenv('historical_data_client_id')
        app.connect(ip, port, client_id)
       
        thread = threading.Thread(target=app.run, daemon=True)
        thread.start()

        time.sleep(2)
        if app.is_connected:
            # print("✅ Connected to IB API")
            while True:
                sleep_duration = fetch_historical_data(app)
                # print('💤 Sleeping for', sleep_duration)
                time.sleep(sleep_duration)
        else:
            print("⚠ Could not connect to IB API.")
    except Exception as e:
       
        error_msg = f"Exception in main()"
        current_datetime = import_dubai_time()
        error_log_save_hist_ltp(current_datetime = current_datetime , error_code = '1', massage = error_msg , py_file ='Historical_error')
    finally:
        if app.isConnected():
            app.disconnect()
            # print("🔌 Disconnected from IB API")

if __name__ == "__main__":
    main()