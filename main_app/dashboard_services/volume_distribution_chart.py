# fi_trading_dashboard/main_app/dashboard_services/volume_distribution_chart.py

import pandas as pd
import matplotlib.pyplot as plt
import pytz
from datetime import datetime, timedelta
from sqlalchemy import create_engine, text
import io
import base64
from dotenv import load_dotenv
import os

def create_db_engine():
    db_ip = os.getenv('db_ip')
    db_username = os.getenv('db_username')
    db_password = os.getenv('db_password')
    db_name = os.getenv('db_name')
    uri = f'postgresql://{db_username}:{db_password}@{db_ip}/{db_name}'
    return create_engine(uri)

def fetch_intraday_data_ist(engine, symbol: str) -> pd.DataFrame:
    ist = pytz.timezone('Asia/Kolkata')
    today_ist = datetime.now(ist).date()
    start_ist = ist.localize(datetime.combine(today_ist, datetime.min.time()))
    end_ist = start_ist + timedelta(days=1)
    start_utc = start_ist.astimezone(pytz.utc)
    end_utc = end_ist.astimezone(pytz.utc)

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

def filter_by_ist_time(df: pd.DataFrame, start_time_str: str, end_time_str: str) -> pd.DataFrame:
    ist = pytz.timezone('Asia/Kolkata')
    df['time_ist'] = df['time_utc'].dt.tz_convert(ist)

    start_time = datetime.strptime(start_time_str, "%H:%M").time()
    end_time = datetime.strptime(end_time_str, "%H:%M").time()

    return df[(df['time_ist'].dt.time >= start_time) & (df['time_ist'].dt.time <= end_time)]

def bond_price_formatter(x, _):
    big = int(x)
    small = ((x - big) * 32)
    return f"{big}-{small}"

# def plot_volume_histogram_base64(df: pd.DataFrame, symbol: str, session_name: str) -> str:
#     grouped = df.groupby('close_price', as_index=False)['volume'].sum()

#     fig, ax = plt.subplots(figsize=(12, 6))
#     bars = ax.bar(grouped['close_price'], grouped['volume'], width=0.01, color='skyblue', edgecolor='black')

#     ax.set_xlabel('Close Price')
#     ax.set_ylabel('Total Volume')
#     ax.set_title(f'{symbol.upper()} - Volume by Close Price ({session_name.upper()} Session)')

#     tick_positions = grouped['close_price'].values
#     tick_labels = [bond_price_formatter(x, None) for x in tick_positions]
#     ax.set_xticks(tick_positions)
#     ax.set_xticklabels(tick_labels, rotation=45)
#     ax.xaxis.set_major_formatter(plt.FuncFormatter(bond_price_formatter))

#     for bar in bars:
#         height = bar.get_height()
#         if height > 0:
#             ax.text(bar.get_x() + bar.get_width() / 2, height, f'{int(height)}',
#                     ha='center', va='bottom', fontsize=10, rotation=90)

#     buf = io.BytesIO()
#     plt.tight_layout()
#     plt.savefig(buf, format='png')
#     buf.seek(0)
#     image_base64 = base64.b64encode(buf.getvalue()).decode('utf-8')
#     plt.close(fig)
#     return image_base64

def plot_volume_histogram_base64(df: pd.DataFrame, symbol: str, session_name: str) -> str:
    grouped = df.groupby('close_price', as_index=False)['volume'].sum()

    fig, ax = plt.subplots(figsize=(12, 6))
    bars = ax.bar(grouped['close_price'], grouped['volume'], width=0.01, color='skyblue', edgecolor='black')

    ax.set_xlabel('Close Price')
    ax.set_ylabel('Total Volume')
    ax.set_title(f'{symbol.upper()} - Volume by Close Price ({session_name.upper()} Session)', pad=20)

    tick_positions = grouped['close_price'].values
    tick_labels = [bond_price_formatter(x, None) for x in tick_positions]
    ax.set_xticks(tick_positions)
    ax.set_xticklabels(tick_labels, rotation=45)
    ax.xaxis.set_major_formatter(plt.FuncFormatter(bond_price_formatter))

    # for bar in bars:
    #     height = bar.get_height()
    #     if height > 0:
    #         ax.text(bar.get_x() + bar.get_width() / 2, height, f'{int(height)}',
    #                 ha='center', va='bottom', fontsize=10, rotation=90)

    # Add padding above the plot to avoid title overlap
    plt.tight_layout(rect=[0, 0, 1, 0.95])  # top=0.95 leaves space for the title

    buf = io.BytesIO()
    plt.savefig(buf, format='png')
    buf.seek(0)
    image_base64 = base64.b64encode(buf.getvalue()).decode('utf-8')
    plt.close(fig)
    return image_base64
