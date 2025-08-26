# pnl_engine.py
import sys
import os
import pandas as pd
from sqlalchemy import text
from datetime import datetime, timedelta

# Local imports
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from main_app.models.database_table_models import *
from main_app.dashboard_services.db_connection import *

# ========================
# Database Setup
# ========================
engine, SessionFactory = get_engine_and_session()
session = SessionFactory

# ========================
# Constants
# ========================
CONTRACT_MULTIPLIERS = {
    "ZB": 1000,
    "ZN": 1000,
    "ZF": 1000,
    "ZT": 2000,
    "SOFR": 4187,
}

ORDERREF_MODEL_MAP = {
    "Macro_Order": PortfolioAnalyticsMacro,
    "ZN_Momentum_5": PortfolioAnalyticsZNMomentum,
    "ZN_Volume_Spike_60": PortfolioAnalyticsZNVolumeSpike,
    "ZN_Trend_60": PortfolioAnalyticsZNTrend60,
    "ZN_Chop_30": PortfolioAnalyticsZNChop30,
}

# ========================
# Fetch Open Positions
# ========================
def fetch_open_positions():
    records = session.query(OpenPositionDetails).all()
    df = pd.DataFrame([
        {
            "symbol": r.symbol,
            "action": r.action,
            "ordertype": r.ordertype,
            "quantity": float(r.qty) if r.qty else None,
            "executed_price": float(r.executed_price) if r.executed_price else None,
            "orderref": r.order_ref,
            "executed_order_time": r.executed_order_time,
            "commission": float(r.commission) if r.commission else None,
        }
        for r in records
    ])
    print(f"[INFO] Fetched {len(df)} open positions from DB")
    return df

# ========================
# Generate Realized PnL
# ========================
def generate_pnl_report(df):
    df = df.copy()
    df["action"] = df["action"].replace({"SLD": "SELL", "BOT": "BUY"})
    df["executed_order_time"] = pd.to_datetime(df["executed_order_time"])
    df = df.sort_values("executed_order_time")

    pnl_records, open_positions = [], []

    for (orderref, symbol), group in df.groupby(["orderref", "symbol"]):
        group = group.sort_values("executed_order_time").reset_index(drop=True)
        multiplier = CONTRACT_MULTIPLIERS.get(symbol, 1)
        open_trades = []

        for _, row in group.iterrows():
            side, qty, price, comm, ttime = row["action"], int(row["quantity"]), float(row["executed_price"]), float(row.get("commission", 0.0)), row["executed_order_time"]

            if side == "BUY":
                open_trades.append({
                    "symbol": symbol, "side": "BUY", "qty": qty, "orig_qty": qty,
                    "price": price, "commission": comm, "orderref": orderref,
                    "executed_order_time": ttime
                })
            elif side == "SELL":
                qty_to_match, sell_orig_qty, sell_comm, i = qty, qty, comm, 0
                while qty_to_match > 0 and i < len(open_trades):
                    trade = open_trades[i]
                    if trade["side"] != "BUY":
                        i += 1
                        continue

                    matched = min(qty_to_match, trade["qty"])
                    buy_comm_match = trade["commission"] * (matched / trade["orig_qty"]) if trade["orig_qty"] > 0 else 0.0
                    sell_comm_match = sell_comm * (matched / sell_orig_qty) if sell_orig_qty > 0 else 0.0

                    pnl = (price - trade["price"]) * matched * multiplier
                    commission_total = buy_comm_match + sell_comm_match
                    net_pnl = pnl - commission_total

                    pnl_records.append({
                        "orderref": orderref, "symbol": symbol, "quantity_closed": matched,
                        "buy_price": trade["price"], "sell_price": price,
                        "gross_pnl": round(pnl, 2), "commission": round(commission_total, 2),
                        "net_pnl": round(net_pnl, 2)
                    })

                    trade["qty"] -= matched
                    trade["commission"] -= buy_comm_match
                    qty_to_match -= matched
                    sell_comm -= sell_comm_match
                    sell_orig_qty -= matched

                    if trade["qty"] == 0:
                        open_trades.pop(i)
                    else:
                        i += 1

                if qty_to_match > 0:  # open short
                    open_trades.append({
                        "symbol": symbol, "side": "SELL", "qty": qty_to_match,
                        "orig_qty": qty_to_match, "price": price,
                        "commission": sell_comm, "orderref": orderref,
                        "executed_order_time": ttime
                    })

        open_positions.extend(open_trades)

    print(f"[INFO] Generated {len(pnl_records)} realized PnL records")
    return pd.DataFrame(pnl_records), pd.DataFrame(open_positions)

# ========================
# Dump Open Positions
# ========================
def dump_open_positions(new_data):
    session.query(OpenPositionDetails).delete()
    session.commit()

    for _, row in new_data.iterrows():
        record = OpenPositionDetails(
            symbol=row["symbol"], action=row["side"], ordertype="Limit",
            qty=row["orig_qty"], executed_price=row["price"],
            order_ref=row["orderref"], executed_order_time=row["executed_order_time"],
            commission=row["commission"],
        )
        session.add(record)

    session.commit()
    print(f"[INFO] Dumped {len(new_data)} open positions to DB")

# ========================
# Generate MTM PnL
# ========================
def calculate_mtm(open_positions_df_new):
    mtm_results, mtm_date = [], None

    for _, row in open_positions_df_new.iterrows():
        symbol, qty, side, executed_price, commission, orderref, date_only = (
            row["symbol"], row["qty"], row["side"], row["price"],
            row["commission"], row["orderref"], row["executed_order_time"].date()
        )
        mtm_date = date_only

        query = text(f"""
            SELECT close_price
            FROM public.market_data_{symbol.lower()}_1day
            WHERE time_utc::date = :date_only
            ORDER BY time_utc DESC
            LIMIT 1
        """)
        df = pd.read_sql(query, session.bind, params={"date_only": date_only})

        if df.empty:
            print(f"[WARN] No OHLC found for {symbol} on {date_only}")
            continue

        latest_close = df["close_price"].iloc[0]
        multiplier = CONTRACT_MULTIPLIERS.get(symbol, 1000)
        pnl = (latest_close - executed_price) * qty * multiplier if side.upper() == "BUY" else (executed_price - latest_close) * qty * multiplier
        pnl -= commission

        mtm_results.append({
            "orderref": orderref, "symbol": symbol, "quantity_closed": qty,
            "buy_price": executed_price, "sell_price": latest_close,
            "commission": commission, "gross_pnl": pnl, "net_pnl": pnl - commission
        })

    print(f"[INFO] Generated {len(mtm_results)} MTM records")
    return pd.DataFrame(mtm_results), mtm_date

# ========================
# Summary Report
# ========================
def generate_summary(pnl_report, df_mtm):
    final_pnl = pd.concat([pnl_report, df_mtm], ignore_index=True)
    summary = final_pnl.groupby("orderref")[["gross_pnl", "net_pnl"]].sum().reset_index()
    print("[INFO] Summary Generated:\n", summary)
    return summary

def dump_orderref_pnl(session, aggregated_df, date_only, starting_cash):
    for _, row in aggregated_df.iterrows():
        orderref, gross_pnl, net_pnl = row["orderref"], row["gross_pnl"], row["net_pnl"]
        model_cls = ORDERREF_MODEL_MAP.get(orderref)

        if not model_cls:
            print(f"[WARN] Unknown orderref: {orderref}, skipping...")
            continue

        record = model_cls(
            date_utc=date_only, daily_pnl=gross_pnl, net_pnl=net_pnl,
            commissions=0, interest_accrued=0,
            other_fees_data_charge=0, starting_cash=starting_cash
        )
        session.add(record)

    session.commit()
    print(f"[INFO] Dumped aggregated PnL for {len(aggregated_df)} orderrefs")

# ========================
# Example Usage
# ========================
if __name__ == "__main__":
    yesterday = (datetime.now() - timedelta(days=1)).date()

    query = f"""
        SELECT *
        FROM "orderDetails"
        WHERE executed_order_status = 'Completed Order'
          AND NULLIF(TRIM(executed_order_time), '') IS NOT NULL
          AND executed_order_time ~ '^[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}} [0-9]{{2}}:[0-9]{{2}}:[0-9]{{2}}$'
          AND CAST(TO_TIMESTAMP(executed_order_time, 'YYYY-MM-DD HH24:MI:SS') AS DATE) = '{yesterday}'
    """
    df = pd.read_sql(query, engine)
    print(f"[INFO] Loaded {len(df)} executed orders for {yesterday}")

    df["executed_price"] = df["executed_price"].apply(lambda p: int(p.split("-")[0]) + float(p.split("-")[1]) / 32)
    df_filter = df[["symbol", "action", "ordertype", "quantity", "orderref", "executed_price", "executed_order_time", "commission"]]
    df_filter['executed_order_time'] = pd.to_datetime(df_filter['executed_order_time'])
    open_positions_df = fetch_open_positions()
    # open_positions_df['executed_price'] = pd.to_datetime(df_filter['df_filter'])
    df_all = pd.concat([df_filter, open_positions_df], ignore_index=True).sort_values("executed_order_time")

    pnl_report, open_positions_df_new = generate_pnl_report(df_all)
    dump_open_positions(open_positions_df_new)

    df_mtm, mtm_date = calculate_mtm(open_positions_df_new)
    summary = generate_summary(pnl_report, df_mtm)

    last_pnl_report_data = session.query(PortFolio_analytics_pnl).filter_by(date_utc=mtm_date).first()
    starting_cash = last_pnl_report_data.starting_cash if last_pnl_report_data else 0

    dump_orderref_pnl(session, summary, mtm_date, starting_cash)
