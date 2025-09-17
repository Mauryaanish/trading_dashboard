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
# Utilities
# ========================
def parse_price(p):
    if p is None:
        return None
    if isinstance(p, (int, float)):
        return float(p)
    s = str(p).strip()
    if "-" in s:
        main, frac = s.split("-", 1)
        try:
            return int(main) + float(frac) / 32.0
        except:
            return float(main)
    try:
        return float(s)
    except:
        return None

# ========================
# Fetch Open Positions
# ========================
def fetch_open_positions():
    records = session.query(OpenPositionDetails).all()
    rows = []
    for r in records:
        rows.append({
            "symbol": r.symbol,
            "action": (r.action or "").upper(),
            "ordertype": r.ordertype,
            "quantity": float(r.qty) if r.qty is not None else 0.0,
            "executed_price": parse_price(r.executed_price),
            "orderref": r.order_ref,
            "executed_order_time": pd.to_datetime(r.executed_order_time),
            "commission": float(r.commission) if r.commission is not None else 0.0,
        })
    df = pd.DataFrame(rows)
    print(f"[INFO] Fetched {len(df)} open positions from DB")
    return df

# ========================
# FIFO PnL Engine
# ========================
def generate_realized_pnl_fifo(df_all):
    """
    df_all: DataFrame with columns
      - symbol, action (BUY/SELL), ordertype, quantity, orderref, executed_price, executed_order_time, commission
    Returns:
      pnl_df: realized trades (one row per matched chunk) - gross_pnl and commission per chunk
      open_lots_df: remaining open lots (per-lot entries) after FIFO matching
    """
    df = df_all.copy()
    df["action"] = df["action"].replace({"SLD": "SELL", "BOT": "BUY"}).str.upper()
    df = df.sort_values("executed_order_time").reset_index(drop=True)

    pnl_records = []
    open_lots = []

    for (orderref, symbol), group in df.groupby(["orderref", "symbol"], sort=False):
        multiplier = CONTRACT_MULTIPLIERS.get(symbol, 1)
        group = group.sort_values("executed_order_time").reset_index(drop=True)

        fifo_queue = []  # will hold open lots as dicts

        for _, row in group.iterrows():
            side = row["action"]
            qty = int(row["quantity"])
            price = float(row["executed_price"])
            comm = float(row["commission"]) if pd.notna(row["commission"]) else 0.0
            ttime = row["executed_order_time"]

            if side == "BUY":
                # matching against previous SELL lots
                qty_to_match = qty
                i = 0
                while qty_to_match > 0 and i < len(fifo_queue):
                    lot = fifo_queue[i]
                    if lot["side"] != "SELL":
                        i += 1
                        continue
                    matched = min(qty_to_match, lot["qty"])

                    # Explicitly define sell_price (older lot) and buy_price (current)
                    buy_price = price
                    sell_price = lot["price"]

                    gross_pnl = (sell_price - buy_price) * matched * multiplier
                    buy_comm_share = comm * (matched / qty) if qty > 0 else 0.0
                    sell_comm_share = lot["commission"] * (matched / lot["orig_qty"]) if lot["orig_qty"] > 0 else 0.0
                    commission_total = buy_comm_share + sell_comm_share
                    net_pnl = gross_pnl - commission_total

                    pnl_records.append({
                        "orderref": orderref, "symbol": symbol, "quantity_closed": matched,
                        "buy_price": round(buy_price, 6), "sell_price": round(sell_price, 6),
                        "gross_pnl": round(gross_pnl, 6), "commission_chunk": round(commission_total, 6),
                        "net_pnl_chunk": round(net_pnl, 6)
                    })

                    lot["qty"] -= matched
                    lot["commission"] -= sell_comm_share
                    qty_to_match -= matched
                    comm -= buy_comm_share

                    if lot["qty"] == 0:
                        fifo_queue.pop(i)
                    else:
                        i += 1

                if qty_to_match > 0:
                    fifo_queue.append({
                        "symbol": symbol, "side": "BUY", "qty": qty_to_match, "orig_qty": qty_to_match,
                        "price": price, "commission": comm, "orderref": orderref,
                        "executed_order_time": ttime
                    })

            elif side == "SELL":
                # matching against previous BUY lots
                qty_to_match = qty
                i = 0
                while qty_to_match > 0 and i < len(fifo_queue):
                    lot = fifo_queue[i]
                    if lot["side"] != "BUY":
                        i += 1
                        continue
                    matched = min(qty_to_match, lot["qty"])

                    # Explicitly define buy_price (older lot) and sell_price (current)
                    buy_price = lot["price"]
                    sell_price = price

                    gross_pnl = (sell_price - buy_price) * matched * multiplier
                    sell_comm_share = comm * (matched / qty) if qty > 0 else 0.0
                    buy_comm_share = lot["commission"] * (matched / lot["orig_qty"]) if lot["orig_qty"] > 0 else 0.0
                    commission_total = buy_comm_share + sell_comm_share
                    net_pnl = gross_pnl - commission_total

                    pnl_records.append({
                        "orderref": orderref, "symbol": symbol, "quantity_closed": matched,
                        "buy_price": round(buy_price, 6), "sell_price": round(sell_price, 6),
                        "gross_pnl": round(gross_pnl, 6), "commission_chunk": round(commission_total, 6),
                        "net_pnl_chunk": round(net_pnl, 6)
                    })

                    lot["qty"] -= matched
                    lot["commission"] -= buy_comm_share
                    qty_to_match -= matched
                    comm -= sell_comm_share

                    if lot["qty"] == 0:
                        fifo_queue.pop(i)
                    else:
                        i += 1

                if qty_to_match > 0:
                    fifo_queue.append({
                        "symbol": symbol, "side": "SELL", "qty": qty_to_match, "orig_qty": qty_to_match,
                        "price": price, "commission": comm, "orderref": orderref,
                        "executed_order_time": ttime
                    })

        open_lots.extend(fifo_queue)

    print(f"[INFO] Generated {len(pnl_records)} realized PnL records")
    pnl_df = pd.DataFrame(pnl_records)
    open_lots_df = pd.DataFrame(open_lots)
    if open_lots_df.empty:
        open_lots_df = pd.DataFrame(columns=["symbol","side","qty","orig_qty","price","commission","orderref","executed_order_time"])

    return pnl_df, open_lots_df


# ========================
# Aggregate Open Positions (net VWAP for DB persistence)
# ========================
def aggregate_open_positions_net(df_all):
    rows = []
    for (orderref, symbol), group in df_all.groupby(["orderref", "symbol"], sort=False):
        group = group.copy()
        group["action"] = group["action"].replace({"SLD":"SELL","BOT":"BUY"}).str.upper()
        buy_qty, sell_qty = group.loc[group["action"]=="BUY","quantity"].sum(), group.loc[group["action"]=="SELL","quantity"].sum()
        buy_val = (group.loc[group["action"]=="BUY","executed_price"] * group.loc[group["action"]=="BUY","quantity"]).sum()
        sell_val = (group.loc[group["action"]=="SELL","executed_price"] * group.loc[group["action"]=="SELL","quantity"]).sum()

        net_qty = int(round(buy_qty - sell_qty))
        if net_qty == 0:
            continue
        side = "BUY" if net_qty > 0 else "SELL"
        avg_price = (buy_val / buy_qty) if net_qty > 0 else (sell_val / sell_qty)
        qty = abs(net_qty)
        last_time = group["executed_order_time"].max()

        rows.append({"symbol": symbol, "orderref": orderref, "side": side, "qty": qty,
                     "avg_price": round(float(avg_price),6), "commission": 0.0,
                     "executed_order_time": last_time})

    df = pd.DataFrame(rows)
    print(f"[INFO] Aggregated open positions into {len(df)} net rows")
    return df

# ========================
# Persist Open Positions (reset entry = LTP)
# ========================
def dump_open_positions_aggregated(agg_df):
    session.query(OpenPositionDetails).delete()
    session.commit()

    for _, row in agg_df.iterrows():
        query = text(f"""
            SELECT close_price FROM public.market_data_{row['symbol'].lower()}_1day
            WHERE time_utc::date = :date_only ORDER BY time_utc DESC LIMIT 1
        """)
        df = pd.read_sql(query, session.bind, params={"date_only": row['executed_order_time'].date()})
        ltp = float(df["close_price"].iloc[0]) if not df.empty else row["avg_price"]

        rec = OpenPositionDetails(symbol=row["symbol"], action=row["side"], ordertype="Limit",
                                  qty=row["qty"], executed_price=ltp, order_ref=row["orderref"],
                                  executed_order_time=datetime.now(), commission=row["commission"])
        session.add(rec)
    session.commit()
    print(f"[INFO] Dumped {len(agg_df)} aggregated open positions (reset to LTP entry)")

# ========================
# MTM Calculation
# ========================
def calculate_mtm(open_positions_df_new ):
    mtm_results = []
    if open_positions_df_new.empty:
        print("[INFO] No open positions to MTM")
        return pd.DataFrame(mtm_results), None

    for _, row in open_positions_df_new.iterrows():
        symbol, qty, side = row["symbol"], row["qty"], row["side"]
        executed_price, orderref = row["avg_price"], row["orderref"]
        date_only = pd.to_datetime(row["executed_order_time"]).date()

        query = text(f"""
            SELECT close_price FROM public.market_data_{symbol.lower()}_1day
            WHERE time_utc::date = :date_only ORDER BY time_utc DESC LIMIT 1
        """)
        df = pd.read_sql(query, session.bind, params={"date_only": date_only})
        if df.empty:
            continue

        latest_close, multiplier = float(df["close_price"].iloc[0]), CONTRACT_MULTIPLIERS.get(symbol, 1000)
        gross_pnl = (latest_close - executed_price) * qty * multiplier if side=="BUY" else (executed_price - latest_close) * qty * multiplier
        mtm_results.append({"orderref": orderref, "symbol": symbol, "quantity_open": qty, "gross_pnl": round(gross_pnl,6)})

    return pd.DataFrame(mtm_results), date_only

# ========================
# Summary Report
# ========================
def generate_summary(pnl_report, df_mtm, commission_map):
    realized = pnl_report.groupby("orderref")["gross_pnl"].sum().reset_index().rename(columns={"gross_pnl":"realized"}) if not pnl_report.empty else pd.DataFrame(columns=["orderref","realized"])
    mtm = df_mtm.groupby("orderref")["gross_pnl"].sum().reset_index().rename(columns={"gross_pnl":"mtm"}) if not df_mtm.empty else pd.DataFrame(columns=["orderref","mtm"])
    merged = pd.merge(realized, mtm, on="orderref", how="outer").fillna(0)

    rows = []
    for _, r in merged.iterrows():
        orderref, gross = r["orderref"], r["realized"] + r["mtm"]
        comm = float(commission_map.get(orderref, 0.0))
        rows.append({"orderref": orderref, "gross_pnl": round(gross,6), "net_pnl": round(gross-comm,6), "commission": round(comm,6)})

    df = pd.DataFrame(rows)
    print("[INFO] Summary Generated:\n", df)
    return df
def dump_orderref_pnl(session, aggregated_df, date_only, starting_cash ,risk_free_interest):
    for _, row in aggregated_df.iterrows():
        orderref, gross_pnl, net_pnl = row["orderref"], row["gross_pnl"], row["net_pnl"]
        model_cls = ORDERREF_MODEL_MAP.get(orderref)

        if not model_cls:
            print(f"[WARN] Unknown orderref: {orderref}, skipping...")
            continue

        record = model_cls(
            date_utc=date_only, daily_pnl=gross_pnl, net_pnl=net_pnl,
            commissions=0, interest_accrued=0,
            other_fees_data_charge=0, starting_cash=starting_cash ,risk_free_interest = risk_free_interest
        )
        session.add(record)

    session.commit()
    print(f"[INFO] Dumped aggregated PnL for {len(aggregated_df)} orderrefs")
# ========================
# Main flow
# ========================
if __name__ == "__main__":
    # process yesterday trades
    yesterday = (datetime.now() - timedelta(days=1)).date()

    query = f"""
        SELECT *
        FROM "order_placed_details"
        WHERE executed_order_status = 'Completed Order'
          AND NULLIF(TRIM(executed_order_time), '') IS NOT NULL
          AND executed_order_time ~ '^[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}} [0-9]{{2}}:[0-9]{{2}}:[0-9]{{2}}$'
          AND CAST(TO_TIMESTAMP(executed_order_time, 'YYYY-MM-DD HH24:MI:SS') AS DATE) = '{yesterday}'
    """
    df = pd.read_sql(query, engine)
    print(f"[INFO] Loaded {len(df)} executed orders for {yesterday}")

    # Normalize prices
    df["executed_price"] = df["executed_price"].apply(parse_price)

    # Select useful columns and force a copy to avoid SettingWithCopyWarning
    df_filter = df[["symbol", "action", "ordertype", "quantity", "orderref", "executed_price", "executed_order_time", "commission"]].copy()
    df_filter.loc[:, "executed_order_time"] = pd.to_datetime(df_filter["executed_order_time"])
    print(f'filter {yesterday} data in order details : {df_filter}')

    # Load previous open positions (already normalized in fetch_open_positions)
    open_positions_df = fetch_open_positions()
    print('Get open positions' , open_positions_df)

    # Align columns and combine previous open + today's trades
    if not open_positions_df.empty:
        # ensure same column order and types
        for col in df_filter.columns:
            if col not in open_positions_df.columns:
                open_positions_df[col] = None
        open_positions_df = open_positions_df[df_filter.columns].copy()
        df_all = pd.concat([open_positions_df, df_filter], ignore_index=True)
    else:
        df_all = df_filter.copy()

    # Ensure datetime and sort
    df_all.loc[:, "executed_order_time"] = pd.to_datetime(df_all["executed_order_time"])
    df_all = df_all.sort_values("executed_order_time").reset_index(drop=True)
    print('after marge trades data and all open data' , df_all)

    # --- Build commission map: total commission per orderref (count only once per orderref on summary)
    commission_map = df_all.groupby("orderref")["commission"].sum().to_dict()
    print("[INFO] Commission per orderref (sum from trades+open):", commission_map)

    # 1) Detailed FIFO realized PnL and detailed open lots
    pnl_report, open_lots_df = generate_realized_pnl_fifo(df_all)

    print('pnl report data' , pnl_report)
    print('-----------------------------------------------------')
    print('open lot data in df' , open_lots_df)

    # 2) Aggregated net open positions per orderref+symbol (this matches your expected net/VWAP)
    agg_open = aggregate_open_positions_net(df_all)

    print('after agg open data ' , agg_open)

    # Persist aggregated open positions (overwrite) with executed_price replaced by LTP as you requested
    dump_open_positions_aggregated(agg_open)

    # MTM (using aggregated open)
    df_mtm, mtm_date = calculate_mtm(agg_open)

    print('------------------------------------------')
    print('MTM data frame ' , df_mtm)

    # Summary - combine realized + mtm and subtract commission once per orderref
    summary = generate_summary(pnl_report, df_mtm, commission_map)
    print('------------------------')
    print('summary of pnl report' , summary)

    # Dump orderref PnL into appropriate tables
    last_pnl_report_data = session.query(PortFolio_analytics_pnl).filter_by(date_utc=yesterday).first()
    starting_cash = last_pnl_report_data.starting_cash if last_pnl_report_data else 0
    risk_free_interest = last_pnl_report_data.risk_free_interest if last_pnl_report_data else 0

    dump_orderref_pnl(session, summary, yesterday, starting_cash,risk_free_interest)

    print("[INFO] Done.")
