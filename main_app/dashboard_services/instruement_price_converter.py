# fi_trading/fi_trading_dashboard/main_app/dashboard_services/instruement_price_converter.py

import pandas as pd
import numpy as np
from datetime import datetime,timedelta
import pytz
from dateutil.relativedelta import relativedelta
import os
from dotenv import load_dotenv,set_key
import math
from main_app.dashboard_services.instruement_price_converter import *


# Convert big and small handle to decimal
def handle_to_decimal(price):
    try:
        big_handle = int(price.split('-')[0])
        small_handle = float(price.split('-')[1])
        small_handle = small_handle/32
        limit_price = big_handle + small_handle
    except Exception as e:
        current_datetime = import_dubai_time()
        print(f'{current_datetime} | error in handle to decimal : {e}')
    return limit_price



def decimal_to_handle(price):
    try:
        big_handle = int(price)
        small_handle = (price - big_handle)/0.03125
        price = f"{big_handle}-{small_handle}"
    except Exception as e:
        current_datetime = import_dubai_time()
        print(f'{current_datetime} | error in decimal to handle : {e}')
    return price



# Function to format order_executed_time
def format_datetime(date_time_str):
    if not date_time_str:
        return None  # Return None if the value is missing
    
    try:
        # Convert from "YYYYMMDD HH:MM:SS" to "YYYY-MM-DD HH:MM:SS"
        dt_obj = datetime.strptime(date_time_str, "%Y%m%d %H:%M:%S")
        return dt_obj.strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        current_datetime = import_dubai_time()
        print(f'{current_datetime} | error in format datetime ')
        return date_time_str  # Return as is if formatting fails
    


def convert_time_utc_to_dubai(datetime_str):
    # Split datetime and timezone
    parts = datetime_str.rsplit(' ', 1)
    if len(parts) != 2:
        raise ValueError("Invalid format. Expected 'YYYYMMDD HH:MM:SS TIMEZONE'")
    
    dt_part, tz_name = parts
    naive_dt = datetime.strptime(dt_part, "%Y%m%d %H:%M:%S")

    # Localize and convert timezone
    try:
        local_tz = pytz.timezone(tz_name)
    except pytz.UnknownTimeZoneError:
        raise ValueError(f"{naive_dt} | Unknown timezone: {tz_name}")
    
    local_dt = local_tz.localize(naive_dt)
    dubai_tz = pytz.timezone("Asia/Dubai")
    dubai_time = local_dt.astimezone(dubai_tz)

    # Return formatted string without offset
    return dubai_time.strftime("%Y-%m-%d %H:%M:%S")





def auto_shift_expiry():
    notice_day_str = os.getenv('notice_day')
    expiry_day_str = os.getenv('expiry_day')
    # Convert the string to a datetime object
    notice_day_obj = datetime.strptime(notice_day_str, "%d %b %Y")

    # Get the current date (ignoring time)
    current_date = import_dubai_time()
    current_date = datetime.strptime(current_date, "%Y-%m-%d %H:%M:%S")
    current_date = current_date.date()
    # Convert datetime_obj to date (ignoring time)
    notice_day_obj_date = notice_day_obj.date()

    # Calculate the difference in days
    difference = (notice_day_obj_date - current_date).days

    # If the difference is exactly 3 day, add 4 months
    if difference == 3:
        # Add 4 months to the datetime_obj_date
        new_date = notice_day_obj + relativedelta(months=4)
        
        # Extract the year and month as "YYYYMM" format
        expiry_day_str = new_date.strftime("%Y%m")
        set_key('.env', 'expiry_day', expiry_day_str)
    else:
      pass
    return expiry_day_str





## For position convert price to big and small handle
def convert_price_to_handle(price , symbol , position):
    try:
        if symbol in ['ZB' , 'ZN' , 'ZF' ,'ZT']:
            big_handle = int(price)
            
            small_handle = price - big_handle
            
            if symbol == 'ZB':
                tick_value = 32
            elif symbol == 'ZN':
                tick_value = 64
            elif symbol == 'ZF':
                tick_value = 128
            elif symbol == 'ZT':
                tick_value = 256

            
            if int(position) < 0:
                small_handle = math.ceil(small_handle * tick_value) / tick_value   ## Round Up 
            
            elif int(position) > 0:
                small_handle = math.floor(small_handle * tick_value) / tick_value  ## Round Down   
                

            small_handle = small_handle*32
            price_str = f'{str(big_handle)}-{str(small_handle)}'
        else:
            price_str = price

    except Exception as e:
        current_datetime = import_dubai_time()
        print(f'{current_datetime} : error in convert price to handle: {e}')



    return price_str



# import Utc time
def import_utc_time():
    try:
        utc_time = datetime.now(pytz.utc)
        utc_datetime = utc_time.strftime("%Y-%m-%d %H:%M:%S")
    except Exception as e:
        current_datetime = import_dubai_time()
        print(f'{current_datetime} | error in import utc time: {e}')
    return utc_datetime


## This use for datetime in str
def import_dubai_time():
    try:
        dubai_tz = pytz.timezone("Asia/Dubai")
        dubai_time = datetime.now(dubai_tz)
        dubai_datetime = dubai_time.strftime("%Y-%m-%d %H:%M:%S")
    except Exception as e:
        print(f'error in import dubai time: {e}')
    return dubai_datetime 




# Import Chicago Date Only
def import_chicago_date():
    try:
        chicago_tz = pytz.timezone("America/Chicago")
        chicago_date = datetime.now(chicago_tz).date()  # returns datetime.date object
    except Exception as e:
        current_datetime = import_dubai_time()
        print(f'{current_datetime} | error in import chicago date: {e}')
        return None
    return chicago_date








def utc_to_dubai_datetime(dt_str):
    if not dt_str:
        return None

    # Parse the string to datetime in UTC
    utc = pytz.timezone('UTC')
    dubai = pytz.timezone('Asia/Dubai')

    try:
        utc_dt = utc.localize(datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S"))
    except ValueError:
        return None  # invalid input format

    # Convert to Dubai time
    dubai_dt = utc_dt.astimezone(dubai)

    # Return in desired format
    return dubai_dt.strftime("%Y-%m-%d %H:%M:%S")



def utc_to_ist_datetime(dt_str):
    if not dt_str:
        return None

    # Timezones
    utc = pytz.timezone('UTC')
    ist = pytz.timezone('Asia/Kolkata')

    try:
        # Parse string as UTC datetime
        utc_dt = utc.localize(datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S"))
    except ValueError:
        return None  # invalid input format

    # Convert to IST
    ist_dt = utc_dt.astimezone(ist)

    # Return as string in same format
    return ist_dt.strftime("%Y-%m-%d %H:%M:%S")