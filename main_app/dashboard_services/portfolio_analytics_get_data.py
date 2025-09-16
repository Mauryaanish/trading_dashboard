
from datetime import datetime, timedelta
from sqlalchemy import create_engine, Column, String, Numeric,Integer,Date
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy import func, cast, Date
from sqlalchemy import text
from decimal import Decimal
import numpy as np
from main_app.dashboard_services.db_connection import *
from main_app.models.database_table_models import *





engine, Session = get_engine_and_session()
def fetch_summary_from_db(selected_filter , month , year):
    session = Session()
    summary = {}
    percent_summary = {}
    
    if selected_filter == 'All':
        table_name = PortFolio_analytics_pnl.__tablename__
    elif selected_filter == 'ZN_Volume_Spike_60':
        table_name = PortfolioAnalyticsZNVolumeSpike.__tablename__

    elif selected_filter == 'ZN_Trend_60':
        table_name = PortfolioAnalyticsZNTrend60.__tablename__

    elif selected_filter == 'ZN_Chop_30':
        table_name = PortfolioAnalyticsZNChop30.__tablename__

    elif selected_filter == 'ZN_Momentum_5':
        table_name = PortfolioAnalyticsZNMomentum.__tablename__

    elif selected_filter == 'Macro':
        table_name = PortfolioAnalyticsMacro.__tablename__

    try:
        year_month = f"{year}-{month:02d}"
        query = text(f"""
            SELECT * FROM "{table_name}"
            WHERE TO_CHAR(date_utc, 'YYYY-MM') = :year_month
        """)

        results = session.execute(query, {"year_month": year_month}).fetchall()
        # session.close()

        for row in results:
            try:
                # Convert date object to string in 'YYYY-MM-DD' format
                date_str = row.date_utc.strftime("%Y-%m-%d")
                summary[date_str] = float(row.daily_pnl or 0)
                daily_pnl = float(row.daily_pnl or 0)
                starting_cash = float(row.starting_cash or 0)
                if starting_cash != 0:
                     percent_pnl = round((daily_pnl / starting_cash) * 100, 3)
                else:
                    percent_pnl = 0.0
                percent_summary[date_str] = percent_pnl
            except Exception as e:
                print(f"Error parsing row: {row.date_utc} - {e}")
    finally:
        session.close()
   
    return summary,percent_summary





def fetch_data_frequency_wise(frequency, start_date=None, end_date=None, quarter=None , selected_filter='All'):
    session = Session()
    today = datetime.today().date()
    if selected_filter == 'All':
        table_name = PortFolio_analytics_pnl.__tablename__
    elif selected_filter == 'ZN_Volume_Spike_60':
        table_name = PortfolioAnalyticsZNVolumeSpike.__tablename__
    elif selected_filter == 'ZN_Trend_60':
        table_name = PortfolioAnalyticsZNTrend60.__tablename__
    elif selected_filter == 'ZN_Chop_30':
        table_name = PortfolioAnalyticsZNChop30.__tablename__
    elif selected_filter == 'ZN_Momentum_5':
        table_name = PortfolioAnalyticsZNMomentum.__tablename__
    elif selected_filter == 'Macro':
        table_name = PortfolioAnalyticsMacro.__tablename__
    
    if frequency == "mtd":
        start_date = today.replace(day=1)
        end_date = today

    elif frequency == "quarterly":
        year = today.year
        if quarter == "Q1":
            start_date = datetime(year, 1, 1).date()
            end_date = datetime(year, 3, 31).date()
        elif quarter == "Q2":
            start_date = datetime(year, 4, 1).date()
            end_date = datetime(year, 6, 30).date()
        elif quarter == "Q3":
            start_date = datetime(year, 7, 1).date()
            end_date = datetime(year, 9, 30).date()
        elif quarter == "Q4":
            start_date = datetime(year, 10, 1).date()
            end_date = datetime(year, 12, 31).date()
        else:
            # Default: Current quarter based on today's month
            start_month = today.month - (today.month - 1) % 3
            start_date = today.replace(month=start_month, day=1)
            end_date = today

    elif frequency == "yearly":
        start_date = today.replace(month=1, day=1)
        end_date = today

    elif frequency == "custom":
        if isinstance(start_date, str):
            start_date = datetime.strptime(start_date, "%Y-%m-%d").date()
            print('start_date--', start_date)
        if isinstance(end_date, str):
            end_date = datetime.strptime(end_date, "%Y-%m-%d").date()
            print('end_date--', end_date)
    else:
        raise ValueError("Invalid frequency")

    query = text(f"""
        SELECT * FROM "{table_name}"
        WHERE date_utc BETWEEN :start AND :end
    """)

    
    
    result = session.execute(query, {"start": start_date, "end": end_date})
    rows = result.fetchall()
    session.close()
    
    return rows



def calculate_pnl_metrics(row_data):
    """
    Calculate total PnL, win rate, highest profit/loss, Sharpe ratio, and Sortino ratio from row_data.
    """

    pnl_list = [float(row[2]) for row in row_data]
    total_net_pnl = sum([float(row[6]) for row in row_data if row[6] is not None])
    print('total_net_pnl list' , total_net_pnl)

    total_pnl_mtm = sum(pnl_list)
    # total_net_pnl = sum(pnl_list) - abs(sum(commission_list))

    # print('total_net_pnl' , total_net_pnl)
    wins = [p for p in pnl_list if p > 0]
    
    losses = [p for p in pnl_list if p < 0]

    count_non_zero = len([x for x in pnl_list if x != 0])
    if count_non_zero == 0:
        win_rate = 0
    else:
        win_rate = (len(wins) / count_non_zero) * 100



    highest_profit = max(pnl_list) if pnl_list else 0
    highest_loss = min(pnl_list) if pnl_list else 0

    returns = np.array(pnl_list)
    mean_return = np.mean(returns)
    std_return = np.std(returns)
    sharpe_ratio = mean_return / std_return if std_return != 0 else 0

    downside_returns = [r for r in returns if r < 0]
    std_downside = np.std(downside_returns)
    sortino_ratio = mean_return / std_downside if std_downside != 0 else 0

   
    # === Convert to summary dictionary ===
    # Build summary dict from your row_data
    summary = {
        d.strftime('%Y-%m-%d'): float(daily_pnl)
        for _, d, daily_pnl, _,_ ,_,_,_,in row_data}

    # Determine the year and month dynamically from your summary (or specify)
    if summary:
        # Get first date in the summary
        first_date_in_summary = min(datetime.strptime(dt, '%Y-%m-%d') for dt in summary)
        year = first_date_in_summary.year
        month = first_date_in_summary.month
    else:
        today = datetime.today()
        year = today.year
        month = today.month

    # Start and end of the month
    start_date = datetime(year, month, 1)
    if month == 12:
        end_date = datetime(year + 1, 1, 1) - timedelta(days=1)
    else:
        end_date = datetime(year, month + 1, 1) - timedelta(days=1)

    labels = []
    cumulative_data = []
    cumulative_sum = 0
    started = False  # Track if we have encountered first record

    loop_date = start_date
    while loop_date <= end_date:
        date_str = loop_date.strftime('%Y-%m-%d')
        labels.append(loop_date.strftime('%d-%b'))

        if date_str in summary:
            cumulative_sum += summary[date_str]
            started = True
        
        # Before first record, cumulative PnL is 0
        cumulative_data.append(round(cumulative_sum if started else 0, 2))
        loop_date += timedelta(days=1)

    
    return {
        'Total_net_pnl' : round((total_net_pnl),2),
        "Total PnL": round((total_pnl_mtm),2),
        "Win Rate (%)": round(win_rate, 2),
        "Highest Profit": round(highest_profit, 2),
        "Highest Loss": round(highest_loss, 2),
        "Sharpe Ratio": round(sharpe_ratio, 2),
        "Sortino Ratio": round(sortino_ratio, 2),
        "lables" : labels,
        "cumulative_data" :cumulative_data
    }


def fetch_monthly_data(year, month, selected_filter):
    if selected_filter == 'All':
        table_name = PortFolio_analytics_pnl.__tablename__
    elif selected_filter == 'ZN_Volume_Spike_60':
        table_name = PortfolioAnalyticsZNVolumeSpike.__tablename__
    elif selected_filter == 'ZN_Trend_60':
        table_name = PortfolioAnalyticsZNTrend60.__tablename__
    elif selected_filter == 'ZN_Chop_30':
        table_name = PortfolioAnalyticsZNChop30.__tablename__
    elif selected_filter == 'ZN_Momentum_5':
        table_name = PortfolioAnalyticsZNMomentum.__tablename__
    elif selected_filter == 'Macro':
        table_name = PortfolioAnalyticsMacro.__tablename__

    session = Session()
    year_month = f"{year}-{month:02d}"

    query = text(f"""
        SELECT * FROM "{table_name}"
        WHERE TO_CHAR(date_utc, 'YYYY-MM') = :year_month
    """)

    result = session.execute(query, {"year_month": year_month}).fetchall()
    session.close()

    return result

