from datetime import datetime, timezone, timedelta
from ibapi.client import EClient
from ibapi.wrapper import EWrapper
from ibapi.contract import Contract
from decimal import Decimal
import time
import pytz
import os
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import threading
import math
import time
from datetime import datetime, timezone, timedelta
import pandas as pd
import numpy as np
from sqlalchemy.orm import Session
from main_app.models.database_table_models import *
from main_app.dashboard_services.db_connection import *


class TradeApp(EWrapper, EClient):
    def __init__(self):
        EClient.__init__(self, self)
    
    # Convert Unix timestamp to human-readable time
    def convert_time(self, timestamp):
        utc_time = datetime.fromtimestamp(timestamp, tz=timezone.utc)
        ist_time = utc_time.astimezone(pytz.timezone("Asia/Kolkata"))
        return ist_time.strftime('%Y-%m-%d %H:%M:%S')

    # This method will handle the real-time bars returned by the API
    def realtimeBar(self, reqId: int, time: int, open_: float, high: float, low: float, close: float, volume: Decimal, wap: Decimal, count: int):
        readable_time = self.convert_time(time)
        print(f"RealTimeBar. ReqId: {reqId}, Time: {readable_time}, Open: {open_}, High: {high}, Low: {low}, Close: {close}, Volume: {volume}, WAP: {wap}, Count: {count}")

# Main entry point for the program
def main():
    app = TradeApp()

    # Connect to IB's TWS or Gateway (ensure the correct IP and port)
    app.connect("40.172.109.175", 4002, clientId=60)

    # Define the ZB futures contract (30-year Treasury Bond futures)
    contract = Contract()
    contract.symbol = "ZT"  # ZB is the symbol for 30-year Treasury Bond Futures
    contract.secType = "FUT"  # Type is Futures
    contract.currency = "USD"  # Currency is USD
    contract.exchange = "CBOT"  # Exchange is Chicago Board of Trade
    contract.lastTradeDateOrContractMonth = "202509"  # Expiration date (modify as necessary)

    # Request real-time 5-second bars (TRADES data)
    app.reqRealTimeBars(3001, contract, 5, "TRADES", 0, [])

    # Start the event loop to receive data
    try:
        app.run()
    except KeyboardInterrupt:
        # If the script is interrupted, cancel the real-time bars subscription
        app.cancelRealTimeBars(3001)  # Cancel real-time bars subscription
        print("Real-time bar request canceled and script terminated.")
        time.sleep(1)  # Give time for cancellation to process
        app.disconnect()  # Disconnect from the server
        print("Disconnected from IB.")

# Run the main function if this script is executed
if __name__ == "__main__":
    main()