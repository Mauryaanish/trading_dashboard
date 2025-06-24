import pandas as pd
import matplotlib.pyplot as plt
import pytz
from datetime import datetime, timedelta
from sqlalchemy import create_engine, text
import io
import base64


def create_db_engine():
    db_ip = '40.172.109.175'
    db_username = 'postgres'
    db_password = 'FiTrading!123'
    db_name = 'fi_trading'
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

def plot_volume_histogram_base64(df: pd.DataFrame, symbol: str, session_name: str) -> str:
    grouped = df.groupby('close_price', as_index=False)['volume'].sum()

    fig, ax = plt.subplots(figsize=(12, 6))
    bars = ax.bar(grouped['close_price'], grouped['volume'], width=0.01, color='skyblue', edgecolor='black')

    ax.set_xlabel('Close Price')
    ax.set_ylabel('Total Volume')
    ax.set_title(f'{symbol.upper()} - Volume by Close Price ({session_name.upper()} Session)')

    tick_positions = grouped['close_price'].values
    tick_labels = [bond_price_formatter(x, None) for x in tick_positions]
    ax.set_xticks(tick_positions)
    ax.set_xticklabels(tick_labels, rotation=45)
    ax.xaxis.set_major_formatter(plt.FuncFormatter(bond_price_formatter))

    for bar in bars:
        height = bar.get_height()
        if height > 0:
            ax.text(bar.get_x() + bar.get_width() / 2, height, f'{int(height)}',
                    ha='center', va='bottom', fontsize=10, rotation=90)

    buf = io.BytesIO()
    plt.tight_layout()
    plt.savefig(buf, format='png')
    buf.seek(0)
    image_base64 = base64.b64encode(buf.getvalue()).decode('utf-8')
    plt.close(fig)
    return image_base64

# # Database connection setup
# def create_db_engine(db_ip: str, db_username: str, db_password: str, db_name: str):
#     uri = f'postgresql://{db_username}:{db_password}@{db_ip}/{db_name}'
#     return create_engine(uri)


# def fetch_intraday_data_ist(engine, symbol: str) -> pd.DataFrame:
#     """
#     Fetch data for current IST day, converted to UTC range.
#     """
#     ist = pytz.timezone('Asia/Kolkata')
#     today_ist = datetime.now(ist).date()
#     start_ist = ist.localize(datetime.combine(today_ist, datetime.min.time()))
#     end_ist = start_ist + timedelta(days=1)
#     start_utc = start_ist.astimezone(pytz.utc)
#     end_utc = end_ist.astimezone(pytz.utc)

#     table = f"market_data_{symbol}_1min"
#     sql = f"""
#         SELECT *
#         FROM {table}
#         WHERE time_utc >= :start_utc AND time_utc < :end_utc;
#     """

#     with engine.connect() as conn:
#         result = conn.execute(text(sql), {"start_utc": start_utc, "end_utc": end_utc})
#         df = pd.DataFrame(result.fetchall(), columns=result.keys())

#     df['time_utc'] = pd.to_datetime(df['time_utc'])
#     return df


# def filter_by_ist_time(df: pd.DataFrame, start_time_str: str, end_time_str: str) -> pd.DataFrame:
#     """
#     Filter data between IST time range (e.g., '09:30' to '15:30').
#     """
#     ist = pytz.timezone('Asia/Kolkata')
#     df['time_ist'] = df['time_utc'].dt.tz_convert(ist)

#     start_time = datetime.strptime(start_time_str, "%H:%M").time()
#     end_time = datetime.strptime(end_time_str, "%H:%M").time()

#     return df[(df['time_ist'].dt.time >= start_time) & (df['time_ist'].dt.time <= end_time)]


# def bond_price_formatter(x, _):
#     big = int(x)
#     small = ((x - big) * 32)
#     return f"{big}-{small}"


# def plot_volume_histogram(df: pd.DataFrame, symbol: str, session_name: str):
#     """
#     Plot volume histogram grouped by close price.
#     """
#     grouped = df.groupby('close_price', as_index=False)['volume'].sum()

#     print(f"[{symbol.upper()} - {session_name.upper()}] Grouped Data (rows: {len(grouped)}):")
#     print(grouped.head(10))

#     plt.figure(figsize=(12, 6))
#     bars = plt.bar(grouped['close_price'], grouped['volume'], width=0.01,
#                    color='skyblue', edgecolor='black')

#     plt.xlabel('Close Price', fontsize=14)
#     plt.ylabel('Total Volume', fontsize=14)
#     plt.title(f'{symbol.upper()} - Volume by Close Price ({session_name.capitalize()} Session)', fontsize=16)

#     tick_positions = grouped['close_price'].values
#     tick_labels = [bond_price_formatter(x, None) for x in tick_positions]

#     plt.xticks(tick_positions, tick_labels, rotation=45, fontsize=12)
#     plt.yticks(fontsize=12)
#     plt.gca().xaxis.set_major_formatter(plt.FuncFormatter(bond_price_formatter))

#     for bar in bars:
#         height = bar.get_height()
#         if height > 0:
#             plt.text(
#                 bar.get_x() + bar.get_width() / 2,
#                 height,
#                 f'{int(height)}',
#                 ha='center',
#                 va='bottom',
#                 fontsize=10,
#                 rotation=90,
#                 color='black'
#             )

#     plt.tight_layout()
#     plt.show()


# def analyze_symbol_volume(
#     symbol: str,
#     session: str = 'asia',
#     custom_start: Optional[str] = None,
#     custom_end: Optional[str] = None
# ):
#     db_config = {
#         "db_ip": '40.172.109.175',
#         "db_username": 'postgres',
#         "db_password": 'FiTrading!123',
#         "db_name": 'fi_trading'
#     }

#     session_times = {
#         'asia': ('03:30', '11:29'),
#         'london': ('11:30', '19:29'),
#         'us': ('19:30', '01:29'),
#         'custom': (custom_start, custom_end)
#     }

#     if session not in session_times:
#         raise ValueError(f"Invalid session name: {session}. Choose from {list(session_times.keys())}")

#     start_time, end_time = session_times[session]
#     print(f"⏱ Fetching data for {symbol.upper()} session '{session.upper()}' (IST {start_time} to {end_time})")

#     engine = create_db_engine(**db_config)

#     try:
#         df = fetch_intraday_data_ist(engine, symbol)
#         print(f"✅ Retrieved {len(df)} rows for {symbol.upper()} (UTC range covering today's IST)")

#         df_filtered = filter_by_ist_time(df, start_time, end_time)
#         print(f"🔍 Filtered {len(df_filtered)} rows between {start_time} and {end_time} IST")

#         plot_volume_histogram(df_filtered, symbol, session)

#     except Exception as e:
#         print(f"❌ Error during analysis for {symbol.upper()}: {e}")


# # Run section
# if __name__ == "__main__":
#     analyze_symbol_volume(
#         symbol='zn',
#         session='asia',
#         custom_start='11:30',
#         custom_end='19:29'
#     )
