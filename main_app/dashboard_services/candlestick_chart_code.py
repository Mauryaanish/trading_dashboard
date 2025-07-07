import os
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from dash import Dash, dcc, html
from dash.dependencies import Input, Output
import plotly.graph_objects as go
import pandas as pd
from sqlalchemy import create_engine
import warnings
from sqlalchemy.exc import SAWarning
from datetime import datetime, timezone
from main_app.models.database_table_models import *
from sqlalchemy.orm import declarative_base, sessionmaker, scoped_session
import pytz
from dotenv import load_dotenv


warnings.filterwarnings("ignore")
load_dotenv()

def create_dash_app(flask_app):
    db_ip = os.getenv('db_ip')
    db_username = os.getenv('db_username')
    db_password = os.getenv('db_password')
    db_name = os.getenv('db_name')

    DATABASE_URI = f'postgresql://{db_username}:{db_password}@{db_ip}/{db_name}'
    engine = create_engine(DATABASE_URI)
    Base = declarative_base()
    Session = scoped_session(sessionmaker(bind=engine))
    session = Session()

    dash_app = Dash(__name__, server=flask_app, url_base_pathname='/candlestick/', external_stylesheets=["https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css"])

    dash_app.layout = html.Div([
        dcc.Dropdown(
            id='symbol-dropdown',
            options=[{'label': sym, 'value': sym.lower()} for sym in ["ZN", "ZB", "ZF", "ZT"]],
            value='zn',
            style={'width': '40%', 'margin': 'auto'}
        ),
        dcc.Dropdown(
            id='timeframe-dropdown',
            options=[
                {'label': '5 Min', 'value': '5min'},
                {'label': '15 Min', 'value': '15min'},
                {'label': '30 Min', 'value': '30min'},
                {'label': '1 Hour', 'value': '60min'},
            ],
            value='60min',
            style={'width': '40%', 'margin': 'auto', 'marginTop': '10px'}
        ),
        dcc.Graph(id='candlestick-chart'),
        dcc.Interval(id='interval-component', interval=5000, n_intervals=0)
    ])

    def convert_price_format(price):
        big_handle = int(price)
        small_handle = (price - big_handle) * 32
        return f"{big_handle} - {small_handle}"

    def format_tick(price, symbol):
        big_handle = int(price)
        remainder = price - big_handle

        if symbol == "zb":
            small_handle = round(remainder * 32)
            return f"{big_handle}-{small_handle}"
        elif symbol == "zn":
            small_handle = round(remainder * 64) / 2
            return f"{big_handle}-{small_handle:.1f}"
        elif symbol == "zf":
            small_handle = round(remainder * 128) / 4
            return f"{big_handle}-{small_handle:.2f}"
        elif symbol == "zt":
            small_handle = round(remainder * 256) / 8
            return f"{big_handle}-{small_handle:.3f}"
        else:
            return f"{price:.2f}"

    def fetch_data(symbol, time_frame="60min", start_time=None):
        table_name = f"market_data_{symbol}_{time_frame}"
        table_name_1min = f"market_data_{symbol}_1min"

        # Define mapping from time frame string to minutes
        time_delta_map = {
            "60min": 60,
            "30min": 30,
            "15min": 15,
            "5min": 5
        }

        minutes_to_add = time_delta_map.get(time_frame)
        if minutes_to_add is None:
            raise ValueError(f"Unsupported time_frame: {time_frame}")

        live_tick_df = pd.DataFrame()

        try:
            # Get latest midpoint price (live tick)
            midpoint_data = LiveMarketData.query.filter_by(symbol=symbol.upper()).first()
            tick_price = None

            if midpoint_data:
                tick_price = midpoint_data.midpoint_price
                live_tick_utc_now = datetime.now(timezone.utc)
                live_tick_data = {
                    'time_utc': live_tick_utc_now,
                    'open_price': tick_price,
                    'high_price': tick_price,
                    'low_price': tick_price,
                    'close_price': tick_price
                }
                live_tick_df = pd.DataFrame([live_tick_data])

            # Fetch time frame (e.g., 60min) data
            if start_time:
                query = f"""
                    SELECT time_utc, open_price, high_price, low_price, close_price
                    FROM {table_name}
                    WHERE time_utc >= %(start_time)s
                    ORDER BY time_utc ASC
                """
                df = pd.read_sql(query, engine, params={"start_time": start_time})
            else:
                query = f"""
                    SELECT time_utc, open_price, high_price, low_price, close_price
                    FROM {table_name}
                    ORDER BY time_utc DESC
                    LIMIT 90
                """
                df = pd.read_sql(query, engine)

            if df.empty:
                print("No data in higher time frame table.")
                return pd.DataFrame(columns=['time_utc', 'open_price', 'high_price', 'low_price', 'close_price'])

            df['time_utc'] = pd.to_datetime(df['time_utc'], utc=True)
            last_record_time = df.iloc[0]['time_utc']
            df['time_utc'] = df['time_utc'].dt.tz_convert('Asia/Kolkata')

            last_record_time_ist = df.iloc[0]['time_utc']
            # print('last record time utc:', last_record_time)

            last_record_time += pd.Timedelta(minutes=minutes_to_add)
            # print('last record time ist:', last_record_time_ist)
            # print('table name 1 min:', table_name_1min)

            query_1_min = f"""
                SELECT time_utc, open_price, high_price, low_price, close_price
                FROM {table_name_1min}
                WHERE time_utc > %(last_record_time)s
                ORDER BY time_utc ASC
            """
            df_1_min_data = pd.read_sql(query_1_min, engine, params={"last_record_time": last_record_time})

            # print('-------------------- df_1_min_data -----------------')
            # print(df_1_min_data)

            if df_1_min_data.empty:
                print("No recent 1-min data found.")
                df_1_min_data_utc_time_ist = last_record_time_ist + pd.Timedelta(minutes=minutes_to_add)
                df_1_min_data_recent = {
                    'time_utc': df_1_min_data_utc_time_ist,
                    'open_price': tick_price,
                    'high_price': tick_price,
                    'low_price': tick_price,
                    'close_price': tick_price
                }
                df_1_min_data_recent = pd.DataFrame([df_1_min_data_recent])
                # print('df_1_min_data_recent ++++++++++++', df_1_min_data_recent)

                df = pd.concat([df, df_1_min_data_recent], ignore_index=True)

                return df
               

            df_1_min_data_utc_time_ist = last_record_time_ist + pd.Timedelta(minutes=minutes_to_add)

            open_price = df_1_min_data.iloc[0]['open_price']
            high_price = df_1_min_data['high_price'].max()
            low_price = df_1_min_data['low_price'].min()
            close_price = tick_price if tick_price is not None else df_1_min_data.iloc[-1]['close_price']

            df_1_min_data_recent = {
                'time_utc': df_1_min_data_utc_time_ist,
                'open_price': open_price,
                'high_price': high_price,
                'low_price': low_price,
                'close_price': close_price
            }
            df_1_min_data_recent = pd.DataFrame([df_1_min_data_recent])
            # print('df_1_min_data_recent ++++++++++++', df_1_min_data_recent)

            df = pd.concat([df, df_1_min_data_recent], ignore_index=True)

            return df

        except Exception as e:
            current_datetime = import_dubai_time()
            print(f"{current_datetime} | Database error in candlestick.py file : {e}")
            return pd.DataFrame(columns=['time_utc', 'open_price', 'high_price', 'low_price', 'close_price'])


    @dash_app.callback(
        Output('candlestick-chart', 'figure'),
        [Input('interval-component', 'n_intervals'),
         Input('symbol-dropdown', 'value'),
         Input('timeframe-dropdown', 'value'),
         Input('candlestick-chart', 'relayoutData')]
    )
    def update_chart(n_intervals, selected_symbol, selected_timeframe, relayout_data):
        try:
            start_time = None
            if relayout_data and 'xaxis.range[0]' in relayout_data:
                try:
                    start_time_str = relayout_data['xaxis.range[0]']
                    start_time = pd.to_datetime(start_time_str)
                    start_time = start_time.tz_localize('Asia/Kolkata').tz_convert('UTC')
                except Exception as e:
                    print(f"Failed to parse relayoutData time: {e}")
                    start_time = None

            df = fetch_data(selected_symbol, selected_timeframe, start_time=start_time)

            if df.empty:
                return go.Figure()
            df['hover_text'] = df.apply(lambda row: (
                f"Time: {row['time_utc'].strftime('%Y-%m-%d %H:%M')}<br>"
                f"Open: {convert_price_format(row['open_price'])}<br>"
                f"High: {convert_price_format(row['high_price'])}<br>"
                f"Low: {convert_price_format(row['low_price'])}<br>"
                f"Close: {convert_price_format(row['close_price'])}"), axis=1)
            
            if selected_symbol == 'zb':
                tick_step = 1 / 32
            elif selected_symbol == 'zn':
                tick_step = 1 / 64
            elif selected_symbol == 'zf':
                tick_step = 1 / 128
            elif selected_symbol == 'zt':
                tick_step = 1 / 256
            else:
                tick_step = (df['high_price'].max() - df['low_price'].min()) / 6

            y_min = df['low_price'].min()
            y_max = df['high_price'].max()

            tick_vals = []
            current_tick = y_min
            while current_tick <= y_max:
                tick_vals.append(round(current_tick, 6))
                current_tick += tick_step

            max_labels = 12
            skip = max(1, len(tick_vals) // max_labels)
            tick_vals = tick_vals[::skip]
            tick_labels = [format_tick(val, selected_symbol) for val in tick_vals]

            last_close_price = df['close_price'].iloc[-1]
            last_close_formatted = format_tick(last_close_price, selected_symbol)

            fig = go.Figure(data=[
                go.Candlestick(
                    x=df['time_utc'],
                    open=df['open_price'],
                    high=df['high_price'],
                    low=df['low_price'],
                    close=df['close_price'],
                    increasing_line_color='green',
                    decreasing_line_color='red',
                    hovertext=df['hover_text'],
                    hoverinfo="text",
                    showlegend=False
                ),
                go.Scatter(
                    x=df['time_utc'],
                    y=df['close_price'],
                    mode='markers',
                    marker=dict(color='rgba(0,0,0,0)'),
                    hoverinfo='skip',
                    showlegend=False
                )
            ])

            fig.add_shape(
                type="line",
                x0=df['time_utc'].min(),
                x1=df['time_utc'].max(),
                y0=last_close_price,
                y1=last_close_price,
                line=dict(color="green", width=0.8, dash="dot"),
                xref='x',
                yref='y'
            )

            fig.add_annotation(
                xref="paper", yref="y",
                x=1.0, y=last_close_price,
                xanchor="left",
                text=f"<span style='color:blue;font-size:14px;'>•</span> {last_close_formatted}",
                showarrow=False,
                font=dict(color="blue", size=12),
                bgcolor="#ccffcc",
                bordercolor="blue",
                borderwidth=1,
                borderpad=4
            )

            fig.update_layout(
                title=f'Candlestick Chart for {selected_symbol.upper()} ({selected_timeframe})',
                xaxis_title='Time',
                yaxis_title='Price',
                xaxis_rangeslider_visible=False,
                autosize=True,
                height=600,
                margin=dict(l=20, r=20, t=50, b=20),
                yaxis=dict(
                    side='right',
                    tickvals=tick_vals,
                    ticktext=tick_labels,
                ),
                hovermode="x unified",
                xaxis=dict(
                rangebreaks=[
                    # Skip full-day weekends (Saturday and Sunday)
                    dict(bounds=["sat", "sun"]),
                    dict(bounds=["sun", "mon"]),
                ]
            )

            )
            return fig
        except Exception as e:
            current_datetime = import_dubai_time()
            print(f'{current_datetime} | error in update_chart : {e}')

    return dash_app
