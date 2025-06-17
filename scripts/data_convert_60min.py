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


symbol_map_60m = {
    'ZB': (HistoricalDataZB_1m, HistoricalDataZB_60m),
    'ZN': (HistoricalDataZN_1m, HistoricalDataZN_60m),
    'ZF': (HistoricalDataZF_1m, HistoricalDataZF_60m),
    'ZT': (HistoricalDataZT_1m, HistoricalDataZT_60m),
}

def resample_and_save_60m(symbol: str):
    table_1m, table_60m = symbol_map_60m[symbol]
    engine, Session = get_engine_and_session()
    session = Session()

    try:
        last_row = session.query(table_60m).order_by(table_60m.time.desc()).first()
        if last_row:
            session.delete(last_row)
            session.commit()
            print(f"✅ Deleted last record from {table_60m.__tablename__} with time {last_row.time}")
        else:
            print("⚠️ No record found to delete.")

        last_row = session.query(table_60m).order_by(table_60m.time.desc()).first()
        if last_row:
            query = session.query(table_1m).filter(table_1m.time > last_row.time).order_by(table_1m.time.asc())
        else:
            query = session.query(table_1m).order_by(table_1m.time.asc())

       

        current_time = import_dubai_time()
        df = pd.read_sql(query.statement, session.bind)
        print(f'before resample 60 min candle {symbol}  | Current time {current_time}' , df )

        last_record = df.iloc[-1]
        df = df.drop(df.index[-1])

        if df.empty:
            print(f"⚠️ No 1-minute data found for {symbol}")
            return

        df['time'] = pd.to_datetime(df['time'])
        df['bucket'] = df['time'].dt.floor('60min')

        def custom_ohlc(group):
            nonzero = group[group['volume'] > 0]
            source = nonzero if not nonzero.empty else group
            return pd.Series({
                'open': source['open'].iloc[0],
                'high': source['high'].max(),
                'low': source['low'].min(),
                'close': source['close'].iloc[-1],
                'volume': source['volume'].sum()
            })

        df_60m = df.drop(columns='bucket').groupby(df['bucket']).apply(custom_ohlc).reset_index()

        print(f'after resample 60 min candle {symbol}  | Current time {current_time}' , df_60m )

        df_60m = df_60m.rename(columns={'bucket': 'time'})
        df_60m = pd.concat([df_60m, pd.DataFrame([last_record])], ignore_index=True)

        existing_times = set(
            t[0] for t in session.query(table_60m.time).filter(
                table_60m.time.in_(df_60m['time'].to_list())
            ).all()
        )

        filtered_records = [
            table_60m(
                time=row.time.to_pydatetime(),
                open=float(row.open),
                high=float(row.high),
                low=float(row.low),
                close=float(row.close),
                volume=float(row.volume)
            )
            for _, row in df_60m.iterrows()
            if row.time.to_pydatetime() not in existing_times
        ]

        if not filtered_records:
            print("No new 60-min records to insert.")
            return

        session.bulk_save_objects(filtered_records)
        session.commit()

        print(f"[{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}] ✅ Saved {len(filtered_records)} new 60-min rows for {symbol}")

    except Exception as e:
        session.rollback()
        print(f"❌ Error during 60m resampling: {e}")
    finally:
        session.close()





def run_every_60min_aligned(symbol):
    while True:
        now = datetime.now(timezone.utc)
        print(f"\n🚀 Running 60m resample at: {now.strftime('%H:%M:%S')}")

        resample_and_save_60m(symbol)

        next_run_minute = (math.floor(now.minute / 60) + 1) * 60
        if next_run_minute >= 60:
            next_hour = now.replace(minute=0, second=10, microsecond=0) + pd.Timedelta(hours=1)
            next_run_time = next_hour
        else:
            next_run_time = now.replace(minute=next_run_minute, second=10, microsecond=0)

        sleep_seconds = (next_run_time - now).total_seconds()
        print(f"⏳ Sleeping until next 60-minute mark ({next_run_time.strftime('%H:%M:%S')}) — {int(sleep_seconds)}s...\n")
        time.sleep(sleep_seconds)


def start_symbol_thread(symbol):
    now = datetime.now(timezone.utc)
    print('Start first aligned 60 Min ')
    # # Align to the next 5-minute mark + 10 seconds
    # minute = now.minute
    # next_minute = (minute // 60 + 1) * 60
    # if next_minute >= 60:
    #     next_time = now.replace(minute=0, second=10, microsecond=0) + timedelta(hours=1)
    # else:
    #     next_time = now.replace(minute=next_minute, second=10, microsecond=0)

    # wait_seconds = (next_time - now).total_seconds()
    # print(f"[{symbol}] ⏳ Waiting for first aligned run at {next_time.strftime('%H:%M:%S')} ({int(wait_seconds)} seconds)...\n")
    # time.sleep(wait_seconds)

    run_every_60min_aligned(symbol)

    

if __name__ == "__main__":
    symbols = ["ZB", "ZN", "ZF", "ZT"]
    threads = []

    for sym in symbols:
        t = threading.Thread(target=start_symbol_thread, args=(sym,), daemon=True)
        t.start()
        threads.append(t)

    # Keep the main thread alive
    for t in threads:
        t.join()