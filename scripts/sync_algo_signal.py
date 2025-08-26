# scripts/sync_algo_signal.py
import os
import sys
import time
from datetime import datetime
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import ProgrammingError  # ✅ import this

# Add parent directory to sys.path so imports work
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from main_app.algo_services.strategy_config import STRATEGY_MAPPING
from main_app.models.database_table_models import (
    AlgoSignalStatus,
    ZN_Momentum_Algo_Signal_Log,
    ZN_Chop_30_Algo_Signal_Log,
    ZN_Volume_Spike_60_Algo_Signal_log,
    ZN_Trend_60_Algo_Signal_log,
)
from main_app.dashboard_services.db_connection import get_db_session
from main_app.dashboard_services.instruement_price_converter import decimal_to_handle


# Mapping strategy_name in config → ORM model
MODEL_MAPPING = {
    "ZN_Momentum_5": ZN_Momentum_Algo_Signal_Log,
    "ZN_Chop_30": ZN_Chop_30_Algo_Signal_Log,
    "ZN_Volume_Spike_60": ZN_Volume_Spike_60_Algo_Signal_log,
    "ZN_Trend_60": ZN_Trend_60_Algo_Signal_log,
}


def upsert_signal(session, strategy_name, direction, entry_time_utc, entry_price):
    """UPSERT into algo_signal_status (1 row per strategy)."""
    stmt = insert(AlgoSignalStatus).values(
        strategy_name=strategy_name,
        direction=direction,
        entry_time_utc=entry_time_utc,
        entry_price=entry_price,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=['strategy_name'],  # unique key
        set_={
            "direction": direction,
            "entry_time_utc": entry_time_utc,
            "entry_price": entry_price,
        },
    )
    session.execute(stmt)
    session.commit()
    print(f"[{datetime.now()}] 🔄 Upserted {strategy_name} → {direction}")


def get_valid_entry(session, model_cls):
    """Fetch the most recent row that has a non-null entry_time_utc and entry_price."""
    return (
        session.query(model_cls)
        .filter(model_cls.entry_time_utc.isnot(None))
        .filter(model_cls.entry_price.isnot(None))
        .order_by(model_cls.utc_time.desc())
        .first()
    )


def sync_signals():
    with get_db_session() as session:
        for strat_id, strat_cfg in STRATEGY_MAPPING.items():
            strategy_name = strat_cfg["strategy_name"]
            model_cls = MODEL_MAPPING.get(strategy_name)

            if not model_cls:
                print(f"[{datetime.now()}] ⚠ No model mapping found for {strategy_name}")
                continue

            try:
                # Get the latest row for this strategy
                latest_entry = (
                    session.query(model_cls)
                    .order_by(model_cls.utc_time.desc())
                    .first()
                )
            except ProgrammingError:
                # Table does not exist
                session.rollback()  # ✅ rollback the failed transaction
                print(f"[{datetime.now()}] ⏭ Skipping {strategy_name} (table missing)")
                continue

            if not latest_entry:
                continue

            # Determine direction
            if latest_entry.position_value == 1:
                direction = "LONG"
            elif latest_entry.position_value == -1:
                direction = "SHORT"
            else:
                direction = "FLAT"

            entry_time_utc, entry_price = None, None

            if direction in ["LONG", "SHORT"]:
                # Prefer values from the latest row
                entry_time_utc = latest_entry.entry_time_utc
                entry_price = latest_entry.entry_price

                # Fallback to most recent valid values
                if not entry_time_utc or not entry_price:
                    valid_entry = get_valid_entry(session, model_cls)
                    if valid_entry:
                        entry_time_utc = valid_entry.entry_time_utc
                        entry_price = valid_entry.entry_price

                if entry_price:
                    # Convert entry_price to ticks
                    entry_price = decimal_to_handle(entry_price)

            # ✅ Perform UPSERT
            upsert_signal(session, strategy_name, direction, entry_time_utc, entry_price)


if __name__ == "__main__":
    print("🚀 Starting algo signal sync service...")
    while True:
        sync_signals()
        time.sleep(30)  # run every 30 seconds
