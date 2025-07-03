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

# ------------------ PLOT VOLUME HISTOGRAM ------------------
def plot_volume_histogram_base64(df: pd.DataFrame, symbol: str, session_name: str) -> str:
    grouped = df.groupby('close_price', as_index=False)['volume'].sum()
    grouped.sort_values(by='close_price', inplace=True)

    fig, ax = plt.subplots(figsize=(10, 5))

    # Dynamically calculate bar width
    close_prices = grouped['close_price'].astype(float).values
    if len(close_prices) > 1:
        diffs = pd.Series(close_prices).diff().dropna()
        bar_width = diffs.min() * 0.8  # 80% of minimum spacing to leave gap
    else:
        bar_width = 0.015  # fallback for single data point

    # Plot bars with dynamic width
    ax.bar(close_prices, grouped['volume'], width=bar_width, color='skyblue', edgecolor='black')

    # Labels & titles
    ax.set_xlabel('Close Price')
    ax.set_ylabel('Total Volume')
    ax.set_title(f'{symbol.upper()} - Volume by Close Price ({session_name.upper()} Session)', pad=20)

    # X ticks with bond-style labels
    ax.set_xticks(close_prices)
    ax.set_xticklabels([bond_price_formatter(x, None) for x in close_prices], rotation=45)
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(bond_price_formatter))

    # Tight layout and export to base64
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    buf = io.BytesIO()
    plt.savefig(buf, format='png')
    buf.seek(0)
    image_base64 = base64.b64encode(buf.getvalue()).decode('utf-8')
    plt.close(fig)
    return image_base64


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
    
        # Convert to UTC
        start_utc = start_ist.astimezone(UTC)
        end_utc = end_ist.astimezone(UTC)
    
        return start_utc, end_utc

# ------------------ GENERATE CHARTS ------------------
def generate_all_charts_for_session(engine, session_name: str, custom_start=None, custom_end=None) -> dict:
    symbols = ['zb', 'zn', 'zf', 'zt']
    charts_base64 = {}
    for symbol in symbols:
        if session_name == 'custom':
            if not custom_start or not custom_end:
                continue
            start_utc, end_utc = get_session_utc_datetime(session_name =session_name , custom_start = custom_start ,custom_end =  custom_end)
            df = fetch_intraday_data(engine, symbol, start_utc, end_utc)
           

        else:
            start_utc, end_utc = get_session_utc_datetime(session_name =session_name , custom_start = custom_start ,custom_end =  custom_end)
            df = fetch_intraday_data(engine, symbol, start_utc, end_utc)

        if df.empty:
            print(f"No data found for {symbol.upper()} in {session_name} session.")
            continue

        img_base64 = plot_volume_histogram_base64(df, symbol, session_name)
        charts_base64[symbol] = img_base64

    return charts_base64
