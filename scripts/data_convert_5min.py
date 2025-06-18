# scripts/data_convert_5min.py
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
# from database_table_models import (
#     HistoricalDataZB_1m, HistoricalDataZB_5m,
#     HistoricalDataZN_1m, HistoricalDataZN_5m,
#     HistoricalDataZF_1m, HistoricalDataZF_5m,
#     HistoricalDataZT_1m, HistoricalDataZT_5m
# )

symbol_map = {
    'ZB': (HistoricalDataZB_1m, HistoricalDataZB_5m),
    'ZN': (HistoricalDataZN_1m, HistoricalDataZN_5m),
    'ZF': (HistoricalDataZF_1m, HistoricalDataZF_5m),
    'ZT': (HistoricalDataZT_1m, HistoricalDataZT_5m),
}

def resample_and_save_5m(symbol: str):
    table_1m, table_5m = symbol_map[symbol]
    engine, Session = get_engine_and_session()
    session = Session()

    try:
        last_row = session.query(table_5m).order_by(table_5m.time.desc()).first()
        

        if last_row.time.minute % 5 != 0:
            last_two_rows = session.query(table_5m).order_by(table_5m.time.desc()).limit(2).all()
            for row in last_two_rows:
                session.delete(row)
                print(f"✅ Deleted record from {table_5m.__tablename__} with time {row.time}")
            session.commit()
            print(f"✅ Deleted last record from {table_5m.__tablename__} with time {last_row.time}")
            last_row = session.query(table_5m).order_by(table_5m.time.desc()).first()

        elif last_row.time.minute % 5 == 0:
            session.delete(last_row)
            session.commit()
            print(f"✅ Deleted last record from {table_5m.__tablename__} with time {last_row.time}")
        
        else:
            print("⚠️ No record found to delete.")

        # Get last record time from 5-min table
        # last_row = session.query(table_5m).order_by(table_5m.time.desc()).first()
        
        if last_row:
            print('Last 5-minute record time:', last_row.time)
            query = session.query(table_1m).filter(table_1m.time >= last_row.time).order_by(table_1m.time.asc())
        else:
            query = session.query(table_1m).order_by(table_1m.time.asc())
            
        current_time = import_dubai_time()
        df = pd.read_sql(query.statement, session.bind)
        print(f'before resample 5 min candle {symbol}  | Current time {current_time}' , df )
        # print('dataframe' , df.head(100))
        last_record =  df.iloc[-1]
        df = df.drop(df.index[-1])
        print('after last record drop data frame : ' , df )
       
        if df.empty:
            print(f"⚠️ No 1-minute data found for {symbol}")
            return
        
        df['time'] = pd.to_datetime(df['time'])
        df['bucket'] = df['time'].dt.floor('5min')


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

       
        df_5m = df.drop(columns='bucket').groupby(df['bucket']).apply(custom_ohlc).reset_index()

        df_5m = df_5m.rename(columns={'bucket': 'time'})
        print(f'after resample 5 min candle {symbol}  | Current time {current_time}' , df_5m )

        # add custom open price in dataframe
        last_row_df = pd.DataFrame([last_record])
        # Append it to the original DataFrame
        df_5m = pd.concat([df_5m, last_row_df], ignore_index=True)

        now = datetime.now(timezone.utc)
        print('current datetime' , now)    
        # Fetch existing times in 5-min table to avoid duplicates
        existing_times = set(
            t[0] for t in session.query(table_5m.time).filter(
                table_5m.time.in_(df_5m['time'].to_list())
            ).all()
        )

        # Filter out rows with times already in DB
        # No need for 'timestamps' list — we already have datetime in df_5m['time']
        filtered_records = [
            table_5m(
                time=row.time.to_pydatetime(),
                open=float(row.open),
                high=float(row.high),
                low=float(row.low),
                close=float(row.close),
                volume=float(row.volume)
            )
            for _, row in df_5m.iterrows()
            if row.time.to_pydatetime() not in existing_times
        ]


        if not filtered_records:
            print("No new 5-min records to insert.")
            return
        
        #print('filtered_records' , filtered_records)
        session.bulk_save_objects(filtered_records)
        session.commit()

        print(f"[{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}] ✅ Saved {len(filtered_records)} new rows for {symbol}")

    except Exception as e:
        session.rollback()
        print(f"❌ Error during resampling: {e}")
    finally:
        session.close()




def run_every_5min_aligned(symbol):
    while True:
        now = datetime.now(timezone.utc)
        print(f"\n🚀 Running resample at: {now.strftime('%H:%M:%S')}")

        resample_and_save_5m(symbol)

        # Calculate next run time aligned to the next multiple of 5 minutes
        next_run_minute = (math.floor(now.minute / 5) + 1) * 5
        # Handle case when next_run_minute is 60 or more
        if next_run_minute >= 60:
            next_hour = now.replace(minute=0, second=8, microsecond=0) + pd.Timedelta(hours=1)
            next_run_time = next_hour
        else:
            next_run_time = now.replace(minute=next_run_minute, second=8, microsecond=0)

        sleep_seconds = (next_run_time - now).total_seconds()
        print(f"⏳ Sleeping until next 5-minute mark ({next_run_time.strftime('%H:%M:%S')}), about {int(sleep_seconds)} seconds...\n")

        time.sleep(sleep_seconds)


def start_symbol_thread(symbol):
    # now = datetime.now(timezone.utc)
    # print('Start first aligned 5 Min ')
    # # Align to the next 5-minute mark + 10 seconds
    # minute = now.minute
    # next_minute = (minute // 5 + 1) * 5
    # if next_minute >= 60:
    #     next_time = now.replace(minute=0, second=10, microsecond=0) + timedelta(hours=1)
    # else:
    #     next_time = now.replace(minute=next_minute, second=10, microsecond=0)

    # wait_seconds = (next_time - now).total_seconds()
    # print(f"[{symbol}] ⏳ Waiting for first aligned run at {next_time.strftime('%H:%M:%S')} ({int(wait_seconds)} seconds)...\n")
    # time.sleep(wait_seconds)

    run_every_5min_aligned(symbol)

if __name__ == "__main__":
    symbols = ["ZN" , "ZB" , "ZT" , "ZF"]
    threads = []

    for sym in symbols:
        t = threading.Thread(target=start_symbol_thread, args=(sym,), daemon=True)
        t.start()
        threads.append(t)

    # Keep the main thread alive
    for t in threads:
        t.join()




