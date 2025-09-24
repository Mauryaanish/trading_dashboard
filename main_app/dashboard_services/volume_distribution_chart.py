import matplotlib
matplotlib.use('Agg')  # Use non-GUI backend for server environments
import pandas as pd
import matplotlib.pyplot as plt
import pytz
from datetime import datetime, timedelta
from sqlalchemy import create_engine, text
import io
import base64
import os
from dotenv import load_dotenv
from datetime import datetime, timedelta
import pytz
# Assign a colormap per symbol
import matplotlib.cm as cm
import matplotlib.colors as mcolors
import plotly.graph_objects as go
from dashboard_services.instruement_price_converter import *
load_dotenv()

# ------------------ DB ENGINE ------------------
def create_db_engine():
    db_ip = os.getenv('db_ip')
    db_username = os.getenv('db_username')
    db_password = os.getenv('db_password')
    db_name = os.getenv('db_name')
    uri = f'postgresql://{db_username}:{db_password}@{db_ip}/{db_name}'
    return create_engine(uri)


# ------------------ FETCH INTRADAY DATA ------------------
def fetch_intraday_data(engine, symbol: str, start_utc: datetime, end_utc: datetime) -> pd.DataFrame:
    table = f"market_data_{symbol}_1min"
    sql = f"""
        SELECT *
        FROM {table}
        WHERE time_utc >= :start_utc AND time_utc < :end_utc;
    """
    with engine.connect() as conn:
        result = conn.execute(text(sql), {"start_utc": start_utc, "end_utc": end_utc})
        df = pd.DataFrame(result.fetchall(), columns=result.keys())

    df['time_utc'] = pd.to_datetime(df['time_utc'])
    return df


# ------------------ BOND PRICE FORMATTER ------------------
def bond_price_formatter(x, _):
    big = int(x)
    small = ((x - big) * 32)
    return f"{big}-{small}"




def get_session_utc_datetime(session_name , custom_start , custom_end):
    # IST and UTC timezones
    IST = pytz.timezone('Asia/Kolkata')
    UTC = pytz.utc

    SESSION_TIMES = {
        'asia': ('03:30', '10:59'),
        'london': ('11:00', '17:59'),
        'us': ('18:00', '02:29'),
    }
    
    ist_now = datetime.now(IST)
    today_ist_date = ist_now.date()

    if session_name == 'custom':
        # Combine with today's date
        start_ist = IST.localize(datetime.strptime(custom_start, "%Y-%m-%dT%H:%M"))
        end_ist = IST.localize(datetime.strptime(custom_end,  "%Y-%m-%dT%H:%M"))
    
        # If end time is past midnight (e.g., '02:29'), roll over to next day
        if end_ist < start_ist:
            end_ist += timedelta(days=1)
    
        # Convert to UTC
        start_utc = start_ist.astimezone(UTC)
        end_utc = end_ist.astimezone(UTC)
    
        return start_utc, end_utc
    else:
        start_str, end_str = SESSION_TIMES[session_name]
        
        # Combine with today's date
        start_ist = IST.localize(datetime.strptime(f"{today_ist_date} {start_str}", "%Y-%m-%d %H:%M"))
        end_ist = IST.localize(datetime.strptime(f"{today_ist_date} {end_str}", "%Y-%m-%d %H:%M"))
       
        # If end time is past midnight (e.g., '02:29'), roll over to next day
        if end_ist < start_ist:
            end_ist += timedelta(days=1)
        start_utc = start_ist.astimezone(UTC)
        end_utc = end_ist.astimezone(UTC)
        return start_utc, end_utc



def convert_df_to_volume_data(df):
    """
    Converts a DataFrame with 'close_price' and 'volume' columns
    into the format required by ECharts.
    """
    # Group by close price and sum the volume
    grouped = df.groupby('close_price', as_index=False)['volume'].sum()
    
    # Sort by close price
    grouped = grouped.sort_values('close_price')
    
    # Convert to list of dicts
    volume_list = [{'name': f"{decimal_to_handle(float(row['close_price']))}", 'value': int(row['volume'])} 
                   for _, row in grouped.iterrows()]
    return volume_list

def generate_all_charts_for_session(engine, session_name: str, custom_start=None, custom_end=None) -> dict:
    symbols = ['zb', 'zn', 'zf', 'zt']
    volume_data = {}

    for symbol in symbols:
        start_utc, end_utc = get_session_utc_datetime(
            session_name=session_name,
            custom_start=custom_start,
            custom_end=custom_end
        )
        df = fetch_intraday_data(engine, symbol, start_utc, end_utc)
        
        if df.empty:
            print(f"No data found for {symbol.upper()} in {session_name} session.")
            return volume_data
        
        # Convert df to chart-ready format
        volume_data[symbol] = convert_df_to_volume_data(df)
    
    return volume_data
