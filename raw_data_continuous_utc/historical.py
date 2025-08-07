#ZN_Momentum_5/historical.py
from ibapi.client import *
from ibapi.wrapper import *
from ibapi.contract import Contract
import time
import threading
import csv
from datetime import datetime, timezone
import os
from dotenv import load_dotenv

load_dotenv()
script_dir = os.path.dirname(os.path.abspath(__file__))
historical_hostname = os.getenv('historical_hostname')
historical_port = int(os.getenv('port', 4002)) 
historical_client_id = int(os.getenv('historical_client_id',46))

port = historical_port

class TestApp(EClient, EWrapper):
    def __init__(self):
        EClient.__init__(self, self)
        self.historderId = 1
        # self.orderId = 1000  # Initialize orderId
        self.seen_entries = set()  # Set to track seen (bar.date, bar.open, bar.high, bar.low, bar.close, bar.volume)
        self.latest_entry = ()

    # def nextValidId(self, orderId: OrderId):
    #     self.orderId = orderId
    
    def nextId(self):
        self.historderId += 1
        return self.historderId
    
    def error(self, reqId, errorCode, errorString, advancedOrderReject=""):
        print(f"reqId: {reqId}, errorCode: {errorCode}, errorString: {errorString}, orderReject: {advancedOrderReject}")
    
    def historicalData(self, reqId, bar):
        # Each bar contains the following properties:
        # bar.date, bar.open, bar.high, bar.low, bar.close, bar.volume
        print(f"📊 Received: {bar.date}, O:{bar.open}, H:{bar.high}, L:{bar.low}, C:{bar.close}")
        print("bar format is ",bar.date)
        # Format the datetime (remove timezone part)
        print("full bar format is ",bar)
        # date_str = bar.date.split('  ')[0] + ' ' + bar.date.split('  ')[1]
        # date_str = bar.date.split(' ')[0] + ' ' + bar.date.split(' ')[1]
        date_str = " ".join(bar.date.split())
        print("Raw Historical cleaned Date str is:", date_str)
        if date_str.endswith("Universal"):
            date_str = date_str.replace(" Universal", "")
            try:
                bar_time = datetime.strptime(date_str, "%Y%m%d %H:%M:%S")
                # date_str = date_str.replace("  ", " ") # for live
            except ValueError as e:
                print("❌ Failed to parse date:", date_str)
                raise e
        else:
            date_str = date_str.replace("-", " ") # for local
        # date_parts = bar.date.split()
        # date_str = date_parts[0] + ' ' + date_parts[1] if len(date_parts) >= 2 else bar.date
        print("Date str is ",date_str)
        
        # Convert the datetime string into a Python datetime object
        # date_str = date_str.replace("  ", " ") # for live

        bar_time = datetime.strptime(date_str, "%Y%m%d" if len(date_str) == 8 else "%Y%m%d %H:%M:%S")

        formatted_time = bar_time.strftime("%Y-%m-%d %H:%M:%S")
        
        # Create a unique key using all relevant fields (date, open, high, low, close, volume)
        entry_key = (bar.date, bar.open, bar.high, bar.low, bar.close, bar.volume)
        
        # Save to CSV (only if this entry hasn't been seen before)
        if entry_key in self.seen_entries:
            print(f"Duplicate entry detected: {entry_key}. Skipping saving this data.")
            return
        
        # If it's not a duplicate, save the data
        self.seen_entries.add(entry_key)  # Mark this combination as seen
        self.latest_entry = entry_key
        self.save_to_csv(formatted_time, bar)
        # print(f"Appended new row: {bar_time}, {symbol}, {open_price}, {high_price}, {low_price}, {close_price}, {volume}")
        # print(f"Data: {formatted_time}: CBOT:ZB1!, {bar.open}, {bar.high}, {bar.low}, {bar.close}, {bar.volume}")
    
    def get_latest(self):
        return self.latest_entry

    def save_to_csv(self, bar_time, bar):
        # Prepare the data for saving
        symbol = "CBOT:ZN1!"  # Static symbol; you can dynamically set it if needed
        open_price = bar.open
        high_price = bar.high
        low_price = bar.low
        close_price = bar.close
        volume = bar.volume

        # File path to the CSV file
        file_path = os.path.join(script_dir, "historical_data_zn.csv")
        print("file_path is ",file_path)
        # file_path = '/home/eanand/ean/fi_trading/ZN_Momentum_5/historical_data.csv' # for local
        # file_path = '/home/ubuntu/ZN_Momentum_5/historical_data.csv' # for live

        
        # Read the existing CSV to check if we need to overwrite any entry
        rows = []
        row_updated = False
        if os.path.exists(file_path):
            with open(file_path, mode='r', newline='') as file:
                reader = csv.reader(file)
                rows = list(reader)

            # Check if we need to update an existing row based on bar_time
            for row in rows:
                if row[0] == bar_time:  # Same timestamp, update the row
                    row[1] = symbol  # Update the symbol (if needed)
                    row[2] = open_price  # Update open price
                    row[3] = high_price  # Update high price
                    row[4] = low_price  # Update low price
                    row[5] = close_price  # Update close price
                    row[6] = volume  # Update volume
                    row_updated = True
                    # print(f"Updated existing row: {bar_time}, {symbol}, {open_price}, {high_price}, {low_price}, {close_price}, {volume}")
                    break
        
        # If the row was not updated, append a new row
        if not row_updated:
            rows.append([bar_time, symbol, open_price, high_price, low_price, close_price, volume])
            # print(f"Appended new row: {bar_time}, {symbol}, {open_price}, {high_price}, {low_price}, {close_price}, {volume}")
        
        # Write the rows back to the CSV file
        with open(file_path, mode='w', newline='') as file:
            writer = csv.writer(file)
            # Write headers if the file is empty or the file is being created
            if len(rows) == 1:  # This would be the first row
                writer.writerow(["datetime", "symbol", "open", "high", "low", "close", "Volume"])
            writer.writerows(rows)

    def historicalDataEnd(self, reqId, start, end):
        print(f"Historical Data Ended for {reqId}. Started at {start}, ending at {end}")
        # self.cancelHistoricalData(reqId)


def get_last_datetime_from_csv():
    file_path = os.path.join(script_dir, "historical_data_zb.csv")
    if not os.path.exists(file_path):
        return None
    with open(file_path, 'r') as f:
        lines = f.readlines()
        if len(lines) < 2:
            return None
        last_line = lines[-1].strip().split(',')
        try:
            return datetime.strptime(last_line[0], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        except Exception as e:
            print("Error parsing last timestamp from CSV:", e)
            return None


def calculate_duration_string(last_time, now):
    delta = now - last_time
    total_minutes = delta.total_seconds() / 60
    total_days = delta.total_seconds() / (60 * 60 * 24)

    if total_minutes <= 60:
        return "1 D"
    elif total_days <= 1:
        return "1 D"
    elif total_days <= 7:
        return f"{int(total_days)} D"
    elif total_days <= 30:
        return f"{int(total_days // 7)} W"
    elif total_days <= 60:
        return "1 M"
    else:
        return "2 M"




if __name__ == "__main__":
    # Start the app in a separate thread
    app = TestApp()
    app.connect("40.172.109.175", 4002, 59)  # Connect to the IB Gateway/IB Server

    threading.Thread(target=app.run).start()
    time.sleep(1)

    while True:
        now = datetime.now(timezone.utc)
        last_time = get_last_datetime_from_csv()
        
        if last_time:
            duration_str = calculate_duration_string(last_time, now)
            print(f"🕒 Last data at: {last_time}, now: {now}, duration to fetch: {duration_str}")
            end_time_str = now.strftime("%Y%m%d-%H:%M:%S")


        else:
            duration_str = "60 D"
            end_time_str = ""

        # Create contract
        mycontract = Contract()
        mycontract.symbol = "ZN"
        mycontract.secType = "FUT"
        mycontract.exchange = "CBOT"
        mycontract.currency = "USD"
        mycontract.lastTradeDateOrContractMonth = "202509"

        print(f"📥 Requesting historical data with end_time='{end_time_str}' and duration='{duration_str}'")
        # app.reqHistoricalData(app.nextId(), mycontract, end_time_str, duration_str, "1 day", "TRADES", 0, 1, False, []) # for 1 day and rth false
        app.reqHistoricalData(app.nextId(), mycontract, end_time_str, duration_str, "1 hour", "TRADES", 0, 1, False, []) # for 1 day and rth false

        time.sleep(2)
        break
