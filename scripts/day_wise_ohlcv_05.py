from ibapi.client import EClient
from ibapi.wrapper import EWrapper
from ibapi.contract import Contract
from ibapi.common import *
from threading import Thread
import time

class IBApp(EClient, EWrapper):
    def __init__(self, symbol, expiry, req_id):
        EClient.__init__(self, self)
        self.symbol = symbol
        self.expiry = expiry
        self.req_id = req_id

    def historicalData(self, reqId: int, bar: BarData):
        print(f"[{self.symbol}] Date: {bar.date}, O: {bar.open}, H: {bar.high}, L: {bar.low}, C: {bar.close}, V: {bar.volume}")

    def historicalDataEnd(self, reqId: int, start: str, end: str):
        print(f"[{self.symbol}] Historical data fetch completed.")
        self.disconnect()

    def run_fetch(self):
        self.connect("127.0.0.1", 7497, clientId=self.req_id)
        Thread(target=self.run, daemon=True).start()
        time.sleep(1)

        contract = Contract()
        contract.symbol = self.symbol
        contract.secType = "FUT"
        contract.exchange = "CBOT"
        contract.currency = "USD"
        contract.lastTradeDateOrContractMonth = self.expiry

        self.reqHistoricalData(
            reqId=self.req_id,
            contract=contract,
            endDateTime="",
            durationStr="1 D",
            barSizeSetting="1 day",
            whatToShow="TRADES",
            useRTH=1,
            formatDate=1,
            keepUpToDate=False,
            chartOptions=[]
        )

        # wait long enough for data to be returned
        time.sleep(5)

def start_fetch_thread(symbol, expiry, req_id):
    app = IBApp(symbol, expiry, req_id)
    fetch_thread = Thread(target=app.run_fetch)
    fetch_thread.start()
    return fetch_thread

# ✅ Start each symbol in its own independent thread
symbols = ["ZB", "ZN", "ZF", "ZT"]
expiry = "202509"

threads = []
for i, sym in enumerate(symbols, start=1):
    t = start_fetch_thread(sym, expiry, req_id=i)
    threads.append(t)

# Optional: Wait for all threads to finish
for t in threads:
    t.join()
