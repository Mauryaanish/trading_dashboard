# pnl_engine.py
import sys
import os
import pandas as pd
from sqlalchemy import text
from datetime import datetime, timedelta

# Local imports (same as yours)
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
    """
    Accepts strings like '112-19.5' or decimals and returns float decimal price.
    Fraction is interpreted as (fraction / 32).
    """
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
# Fetch Open Positions (from DB) - normalized to trade schema
# ========================
def fetch_open_positions():
    records = session.query(OpenPositionDetails).all()
    rows = []
    for r in records:
        rows.append({
            "symbol": r.symbol,
            "action": (r.action or "").upper(),  # BUY/SELL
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
# FIFO Realized PnL (detailed) - returns realized PnL rows and detailed open lots (per-lot)
# ========================
def generate_realized_pnl_fifo(df_all):
    """
    df_all: DataFrame with columns
      - symbol, action (BUY/SELL), ordertype, quantity, orderref, executed_price, executed_order_time, commission
    Returns:
      pnl_df: realized trades (one row per matched chunk)
      open_lots_df: remaining open lots (per-lot entries) after FIFO matching
    """
    df = df_all.copy()
    df["action"] = df["action"].replace({"SLD": "SELL", "BOT": "BUY"}).str.upper()
    df = df.sort_values("executed_order_time").reset_index(drop=True)

    pnl_records = []
    open_lots = []  # list of dicts: each is an open lot (symbol, side, qty, orig_qty, price, commission, orderref, executed_order_time)

    # Group by orderref+symbol to preserve strategy grouping (like your previous logic)
    for (orderref, symbol), group in df.groupby(["orderref", "symbol"], sort=False):
        multiplier = CONTRACT_MULTIPLIERS.get(symbol, 1)
        # We process chronologically within this group
        group = group.sort_values("executed_order_time").reset_index(drop=True)

        # We'll maintain open_lots_for_group as FIFO queue for that orderref+symbol
        open_lots_for_group = []

        for _, row in group.iterrows():
            side = row["action"]
            qty = int(row["quantity"])
            price = float(row["executed_price"])
            comm = float(row["commission"]) if pd.notna(row["commission"]) else 0.0
            ttime = row["executed_order_time"]

            if side == "BUY":
                # Match against existing SELL open lots (FIFO)
                qty_to_match = qty
                i = 0
                while qty_to_match > 0 and i < len(open_lots_for_group):
                    lot = open_lots_for_group[i]
                    if lot["side"] != "SELL":
                        i += 1
                        continue
                    matched = min(qty_to_match, lot["qty"])
                    # commissions allocated proportionally
                    buy_comm_share = comm * (matched / qty) if qty > 0 else 0.0
                    sell_comm_share = lot["commission"] * (matched / lot["orig_qty"]) if lot["orig_qty"] > 0 else 0.0
                    gross_pnl = (price - lot["price"]) * matched * multiplier
                    commission_total = buy_comm_share + sell_comm_share
                    net_pnl = gross_pnl - commission_total

                    pnl_records.append({
                        "orderref": orderref, "symbol": symbol, "quantity_closed": matched,
                        "buy_price": price, "sell_price": lot["price"],
                        "gross_pnl": round(gross_pnl, 6), "commission": round(commission_total, 6),
                        "net_pnl": round(net_pnl, 6)
                    })

                    lot["qty"] -= matched
                    lot["commission"] -= sell_comm_share
                    qty_to_match -= matched
                    # reduce comm from current buy comm left
                    comm -= buy_comm_share

                    if lot["qty"] == 0:
                        open_lots_for_group.pop(i)
                    else:
                        i += 1

                # leftover becomes open BUY lot
                if qty_to_match > 0:
                    open_lots_for_group.append({
                        "symbol": symbol, "side": "BUY", "qty": qty_to_match, "orig_qty": qty_to_match,
                        "price": price, "commission": comm, "orderref": orderref,
                        "executed_order_time": ttime
                    })

            elif side == "SELL":
                # Match against existing BUY open lots (FIFO)
                qty_to_match = qty
                i = 0
                while qty_to_match > 0 and i < len(open_lots_for_group):
                    lot = open_lots_for_group[i]
                    if lot["side"] != "BUY":
                        i += 1
                        continue
                    matched = min(qty_to_match, lot["qty"])
                    sell_comm_share = comm * (matched / qty) if qty > 0 else 0.0
                    buy_comm_share = lot["commission"] * (matched / lot["orig_qty"]) if lot["orig_qty"] > 0 else 0.0
                    gross_pnl = (lot["price"] - price) * matched * multiplier
                    commission_total = buy_comm_share + sell_comm_share
                    net_pnl = gross_pnl - commission_total

                    pnl_records.append({
                        "orderref": orderref, "symbol": symbol, "quantity_closed": matched,
                        "buy_price": lot["price"], "sell_price": price,
                        "gross_pnl": round(gross_pnl, 6), "commission": round(commission_total, 6),
                        "net_pnl": round(net_pnl, 6)
                    })

                    lot["qty"] -= matched
                    lot["commission"] -= buy_comm_share
                    qty_to_match -= matched
                    comm -= sell_comm_share

                    if lot["qty"] == 0:
                        open_lots_for_group.pop(i)
                    else:
                        i += 1

                # leftover becomes open SELL lot
                if qty_to_match > 0:
                    open_lots_for_group.append({
                        "symbol": symbol, "side": "SELL", "qty": qty_to_match, "orig_qty": qty_to_match,
                        "price": price, "commission": comm, "orderref": orderref,
                        "executed_order_time": ttime
                    })

        # extend global open_lots with group's remaining lots
        open_lots.extend(open_lots_for_group)

    print(f"[INFO] Generated {len(pnl_records)} realized PnL records")
    pnl_df = pd.DataFrame(pnl_records)
    open_lots_df = pd.DataFrame(open_lots)
    # normalize columns if empty
    if open_lots_df.empty:
        open_lots_df = pd.DataFrame(columns=["symbol","side","qty","orig_qty","price","commission","orderref","executed_order_time"])

    return pnl_df, open_lots_df

# ========================
# Aggregate open positions into single row per orderref+symbol (net VWAP)
# ========================
def aggregate_open_positions_net(df_all, fixed_comm_per_qty=None):
    """
    Net all buys and sells per (orderref, symbol).
    fixed_comm_per_qty: optional dict like {'ZN': 1.67} to force per-contract commission.
    Returns aggregated rows: symbol, orderref, side (BUY/SELL), qty (net), avg_price (VWAP of side),
    commission (commission attributable to the open net).
    """
    rows = []
    for (orderref, symbol), group in df_all.groupby(["orderref", "symbol"], sort=False):
        group = group.copy()
        group["action"] = group["action"].replace({"SLD":"SELL","BOT":"BUY"}).str.upper()

        buys = group[group["action"] == "BUY"]
        sells = group[group["action"] == "SELL"]

        buy_qty = buys["quantity"].sum()
        sell_qty = sells["quantity"].sum()
        buy_value = (buys["executed_price"] * buys["quantity"]).sum() if buy_qty > 0 else 0.0
        sell_value = (sells["executed_price"] * sells["quantity"]).sum() if sell_qty > 0 else 0.0

        buy_comm_total = buys["commission"].sum() if buy_qty > 0 else 0.0
        sell_comm_total = sells["commission"].sum() if sell_qty > 0 else 0.0

        net_qty = int(round(buy_qty - sell_qty))  # positive => net long, negative => net short

        if net_qty > 0:
            # Net long: use buy-side VWAP & buy-side commissions (or override if provided)
            avg_price = buy_value / buy_qty if buy_qty > 0 else None
            side = "BUY"
            qty = net_qty
            if fixed_comm_per_qty and symbol in fixed_comm_per_qty:
                per_unit_comm = float(fixed_comm_per_qty[symbol])
            else:
                per_unit_comm = (buy_comm_total / buy_qty) if buy_qty > 0 else 0.0
            total_comm_for_open = per_unit_comm * qty

        elif net_qty < 0:
            # Net short: use sell-side VWAP & sell-side commissions (or override if provided)
            avg_price = sell_value / sell_qty if sell_qty > 0 else None
            side = "SELL"
            qty = abs(net_qty)
            if fixed_comm_per_qty and symbol in fixed_comm_per_qty:
                per_unit_comm = float(fixed_comm_per_qty[symbol])
            else:
                per_unit_comm = (sell_comm_total / sell_qty) if sell_qty > 0 else 0.0
            total_comm_for_open = per_unit_comm * qty

        else:
            # flat - no open position to persist
            continue

        last_time = group["executed_order_time"].max() if "executed_order_time" in group.columns else None

        rows.append({
            "symbol": symbol,
            "orderref": orderref,
            "side": side,
            "qty": qty,
            "avg_price": round(float(avg_price), 6) if avg_price is not None else None,
            "commission": round(float(total_comm_for_open), 6),
            "executed_order_time": last_time
        })

    agg_df = pd.DataFrame(rows)
    print(f"[INFO] Aggregated open positions into {len(agg_df)} net rows")
    return agg_df


# ========================
# Dump Open Positions (overwrite DB) - writes aggregated open rows
# ========================
def dump_open_positions_aggregated(agg_df):
    session.query(OpenPositionDetails).delete()
    session.commit()

    for _, row in agg_df.iterrows():
        # 🔹 get LTP for symbol & day (reset entry price to LTP)
        query = text(f"""
            SELECT close_price
            FROM public.market_data_{row['symbol'].lower()}_1day
            WHERE time_utc::date = :date_only
            ORDER BY time_utc DESC
            LIMIT 1
        """)
        df = pd.read_sql(query, session.bind, params={"date_only": row['executed_order_time'].date()})

        if not df.empty:
            ltp = float(df["close_price"].iloc[0])
        else:
            ltp = row["avg_price"]  # fallback to trade VWAP

        rec = OpenPositionDetails(
            symbol = row["symbol"],
            action = row["side"],
            ordertype = "Limit",
            qty = row["qty"],
            executed_price = ltp,   # 🔹 reset entry price = last LTP
            order_ref = row["orderref"],
            executed_order_time = row["executed_order_time"],
            commission = row["commission"],
        )
        session.add(rec)

    session.commit()
    print(f"[INFO] Dumped {len(agg_df)} aggregated open positions (reset to LTP entry)")

# ========================
# Calculate MTM from aggregated open positions
# ========================
def calculate_mtm(open_positions_df_new):
    mtm_results = []
    mtm_date = None

    if open_positions_df_new.empty:
        print("[INFO] No open positions to MTM")
        return pd.DataFrame(mtm_results), mtm_date

    for _, row in open_positions_df_new.iterrows():
        symbol = row["symbol"]
        qty = row["qty"]
        side = row["side"]
        executed_price = row["avg_price"]
        commission = row["commission"]
        orderref = row["orderref"]
        date_only = pd.to_datetime(row["executed_order_time"]).date() if pd.notna(row["executed_order_time"]) else (datetime.utcnow().date())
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

        latest_close = float(df["close_price"].iloc[0])
        multiplier = CONTRACT_MULTIPLIERS.get(symbol, 1000)
        if side.upper() == "BUY":
            gross_pnl = (latest_close - executed_price) * qty * multiplier
        else:
            gross_pnl = (executed_price - latest_close) * qty * multiplier

        net_pnl = gross_pnl - commission
        mtm_results.append({
            "orderref": orderref, "symbol": symbol, "quantity_closed": qty,
            "buy_price": executed_price if side.upper()=="BUY" else None,
            "sell_price": latest_close if side.upper()=="BUY" else None,
            "commission": commission, "gross_pnl": round(gross_pnl, 6), "net_pnl": round(net_pnl, 6)
        })

    print(f"[INFO] Generated {len(mtm_results)} MTM records")
    return pd.DataFrame(mtm_results), mtm_date

# ========================
# Summary Report
# ========================
def generate_summary(pnl_report, df_mtm):
    if pnl_report is None or pnl_report.empty:
        final_pnl = df_mtm.copy() if df_mtm is not None else pd.DataFrame()
    else:
        final_pnl = pd.concat([pnl_report, df_mtm], ignore_index=True)
    if final_pnl.empty:
        print("[INFO] No PnL to summarize")
        return pd.DataFrame(columns=["orderref","gross_pnl","net_pnl"])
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
# Main flow
# ========================
if __name__ == "__main__":
    # process yesterday trades (same as your original)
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
    # 1) Detailed FIFO realized PnL and detailed open lots
    pnl_report, open_lots_df = generate_realized_pnl_fifo(df_all)

    print('pnl report data' , pnl_report)
    print('-----------------------------------------------------')
    print('open lot data in df' , open_lots_df) 
    # 2) Aggregated net open positions per orderref+symbol (this matches your expected 4 lots @ VWAP)
    agg_open = aggregate_open_positions_net(df_all)

    print('after agg open data ' , agg_open)
    # Persist aggregated open positions (overwrite)
    dump_open_positions_aggregated(agg_open)

    # MTM (using aggregated open)
    df_mtm, mtm_date = calculate_mtm(agg_open)

    print('------------------------------------------')
    print('MTM data frame ' , df_mtm)

    # Summary
    summary = generate_summary(pnl_report, df_mtm)
    print('------------------------')
    print('summary of pnl report' , summary)
    # Dump orderref PnL into appropriate tables
    last_pnl_report_data = session.query(PortFolio_analytics_pnl).filter_by(date_utc=yesterday).first()
    starting_cash = last_pnl_report_data.starting_cash if last_pnl_report_data else 0

    dump_orderref_pnl(session, summary, yesterday, starting_cash)

    print("[INFO] Done.")
