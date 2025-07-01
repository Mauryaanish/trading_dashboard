# scripts\real_time_ltp.py

import os
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from ibapi.client import EClient
from ibapi.wrapper import EWrapper
from ibapi.contract import Contract
from threading import Thread
import time

from sqlalchemy.exc import OperationalError, SQLAlchemyError
from datetime import datetime, timezone
import os
from main_app.dashboard_services.instruement_price_converter import *
from main_app.dashboard_services.error_save import *
from main_app.dashboard_services.db_connection import *
from main_app.models.database_table_models import *
from scripts.email_alert import *
from dotenv import load_dotenv

load_dotenv()


# import data base connection
engine, Session = get_engine_and_session()

class IBApp(EWrapper, EClient):
    def __init__(self):
        EClient.__init__(self, self)
        self.symbol_map = {}
        self.connected_flag = True

    def error(self, reqId, errorCode, errorString, advancedOrderRejectJson=''):
        print( f"Error {reqId}: {errorCode} - {errorString}")
        error_msg = f"Error {reqId}: {errorCode} - {errorString}"
        current_datetime = import_dubai_time()
        error_log_save_hist_ltp(current_datetime = current_datetime , error_code = errorCode, massage = errorString , py_file ='Ltp_error')

        if errorCode in [502, 504, 1100, 1300]:  # Disconnection or session issues
            self.connected_flag = False

    def tickPrice(self, reqId, tickType, price, attrib):
        if tickType == 4:  # Last Traded Price (LTP)
            symbol = self.symbol_map.get(reqId, f"Unknown_{reqId}")
            time_readable = datetime.now(tz=timezone.utc).strftime('%Y-%m-%d-%H:%M:%S')
            
            # send to alert on email  path = scripts\email_alert.py
            fetch_price_sent_alert(symbol=symbol , price = price)
            
            session = Session()
            try:
                existing_data = session.query(LiveMarketData).filter_by(symbol=symbol).first()
                if existing_data:
                    existing_data.midpoint_price = price
                else:
                    session.add(LiveMarketData(symbol=symbol, midpoint_price=price))
                session.commit()
            except SQLAlchemyError as e:
                error_msg = f"DB Error while updating {symbol} : {e}"
                current_datetime = import_dubai_time()
                error_log_save_hist_ltp(current_datetime = current_datetime , error_code = '1', massage = error_msg , py_file ='Ltp_error')

                session.rollback()
            finally:
                session.close()

    def make_future_contract(self, symbol, expiry, exchange):
        contract = Contract()
        contract.symbol = symbol
        contract.secType = "FUT"
        contract.exchange = exchange
        contract.currency = "USD"
        contract.lastTradeDateOrContractMonth = expiry
        return contract

    def start_streaming(self):
        expiry_day = os.getenv('expiry_day_historical_ltp')
        print('expiry_day'  ,expiry_day)
        contracts = {
            "ZB": self.make_future_contract("ZB", expiry_day, "CBOT"),
            "ZN": self.make_future_contract("ZN", expiry_day, "CBOT"),
            "ZF": self.make_future_contract("ZF", expiry_day, "CBOT"),
            "ZT": self.make_future_contract("ZT", expiry_day, "CBOT"),
        }

        for i, symbol in enumerate(contracts, start=3001):
            contract = contracts[symbol]
            self.symbol_map[i] = symbol
            try:
                self.reqMktData(i, contract, "", False, False, [])
                time.sleep(1)
            except Exception as e:
                error_msg = f"Streaming request failed for {symbol}: {e}"
                current_datetime = import_dubai_time()
                error_log_save_hist_ltp(current_datetime = current_datetime , error_code = '1', massage = error_msg , py_file ='Ltp_error')

def run_loop(app):
    try:
        app.run()
    except Exception as e:
        error_msg = f"Exception in run_loop: {e}"
        current_datetime = import_dubai_time()
        error_log_save_hist_ltp(current_datetime = current_datetime , error_code = '1', massage = error_msg , py_file ='Ltp_error')

if __name__ == "__main__":
    try:
        conn = engine.connect()
        conn.close()
    except OperationalError as e:
        error_msg = f"❌ DB connection failed: {e}"
        current_datetime = import_dubai_time()
        error_log_save_hist_ltp(current_datetime = current_datetime , error_code = '1', massage = error_msg , py_file ='Ltp_error')
        exit(1)

    while True:
        try:
            client_id = os.getenv('ltp_client_id')
            app = IBApp()
            print("⏳ Connecting to IB API...")
            ip = os.getenv('ip')
            port = 4002
            app.connect(ip, port, client_id)

            api_thread = Thread(target=run_loop, args=(app,), daemon=True)
            api_thread.start()

            time.sleep(3)

            app.connected_flag = True
            app.start_streaming()

            while app.connected_flag:
                time.sleep(1)
            error_msg = "Connection lost or error occurred."
            current_datetime = import_dubai_time()
            error_log_save_hist_ltp(current_datetime = current_datetime , error_code = '1', massage = error_msg , py_file ='Ltp_error')
        except Exception as e:
            error_msg = f"❌ Exception in main loop: {e}"
            current_datetime = import_dubai_time()
            error_log_save_hist_ltp(current_datetime = current_datetime , error_code = '1', massage = error_msg , py_file ='Ltp_error')
        
        finally:
            try:
                app.disconnect()
            except Exception as e:
                error_msg = f"Failed to disconnect cleanly: {e}"
                current_datetime = import_dubai_time()
                error_log_save_hist_ltp(current_datetime = current_datetime , error_code = '1', massage = error_msg , py_file ='Ltp_error')
               
            time.sleep(60)
