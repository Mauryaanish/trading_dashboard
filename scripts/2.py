from ibapi.client import EClient
from ibapi.wrapper import EWrapper
from ibapi.contract import Contract
from ibapi.common import *
from datetime import datetime, timezone
from decimal import Decimal
import pytz
import threading
import time
import os
import sys
# Add the root directory to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from main_app.dashboard_services.db_connection import *
from main_app.models.database_table_models import (
    MarketDataZT5s, MarketDataZN5s, MarketDataZB5s, MarketDataZF5s
)

# Session factory (thread-safe)
engine, Session = get_engine_and_session()

# Request ID to Symbol map
ID_SYMBOL_MAP = {
    3001: "ZT",
    3002: "ZN",
    3003: "ZB",
    3004: "ZF"
}

# Symbol to SQLAlchemy model map
SYMBOL_MODEL_MAP = {
    "ZT": MarketDataZT5s,
    "ZN": MarketDataZN5s,
    "ZB": MarketDataZB5s,
    "ZF": MarketDataZF5s
}


class TradeApp(EWrapper, EClient):
    def __init__(self):
        EClient.__init__(self, self)

    def realtimeBar(self, reqId: TickerId, time_: int, open_: float, high: float,
                    low: float, close: float, volume: Decimal, wap: Decimal, count: int):
        try:
            utc_dt = datetime.fromtimestamp(time_, tz=timezone.utc)
            symbol = ID_SYMBOL_MAP.get(reqId, f"ID{reqId}")
            model_class = SYMBOL_MODEL_MAP.get(symbol)

            if not model_class:
                print(f"❌ No DB model mapped for symbol {symbol}")
                return

            record = model_class(
                time_utc=utc_dt,
                open_price=open_,
                high_price=high,
                low_price=low,
                close_price=close,
                volume=Decimal(volume),
                wap=Decimal(wap),
                count=count
            )

            session = Session()
            session.add(record)
            session.commit()
            session.close()

            print(f"[{symbol}] ✅ Saved @ {utc_dt.isoformat()} | O:{open_} H:{high} L:{low} C:{close} V:{volume} Cnt:{count}")

        except Exception as e:
            print(f"❌ Error saving data for reqId {reqId}: {e}")


def create_futures_contract(symbol, expiry="202509"):
    contract = Contract()
    contract.symbol = symbol
    contract.secType = "FUT"
    contract.currency = "USD"
    contract.exchange = "CBOT"
    contract.lastTradeDateOrContractMonth = expiry
    return contract


def run_app(app):
    app.run()


def main():
    app = TradeApp()
    app.connect("40.172.109.175", 4002, clientId=59)

    # Start the TWS client event loop in a background thread
    client_thread = threading.Thread(target=run_app, args=(app,))
    client_thread.start()

    time.sleep(1)  # Let connection settle

    contracts = {
        3001: create_futures_contract("ZT"),
        3002: create_futures_contract("ZN"),
        3003: create_futures_contract("ZB"),
        3004: create_futures_contract("ZF"),
    }

    for reqId, contract in contracts.items():
        print(f"📡 Subscribing: reqId={reqId} | symbol={contract.symbol}")
        app.reqRealTimeBars(reqId, contract, 5, "TRADES", False, [])

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n🛑 KeyboardInterrupt: Cancelling subscriptions...")
        for reqId in contracts:
            app.cancelRealTimeBars(reqId)
        time.sleep(1)
        app.disconnect()
        print("🔌 Disconnected from IB")


if __name__ == "__main__":
    main()
