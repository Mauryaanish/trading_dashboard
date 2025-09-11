# fi_trading_requests.py
from ibapi.client import EClient
from ibapi.wrapper import EWrapper
from ibapi.contract import Contract
from ibapi.order import Order
# from ibapi.order_cancel import OrderCancel
from ibapi.order_state import OrderState
from ibapi.execution import Execution, ExecutionFilter  # Import Execution and ExecutionFilter
import threading
import time
import pytz
from decimal import Decimal
from datetime import datetime
from ibapi.ticktype import TickTypeEnum
from ibapi.common import TickerId
from main_app.dashboard_services.save_orderId import get_next_order_id
from scripts.email_alert import *
from main_app.dashboard_services.instruement_price_converter import *
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime,UniqueConstraint
from sqlalchemy.orm import sessionmaker,scoped_session
from sqlalchemy.exc import SQLAlchemyError 
from sqlalchemy import or_
from sqlalchemy.orm import declarative_base
import os
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from dotenv import load_dotenv
from main_app.dashboard_services.error_save import *
from dateutil.relativedelta import relativedelta
from sqlalchemy.dialects.postgresql import insert



# Retrieve the environment variables
def load_env():
    load_dotenv()
    db_ip = os.getenv('db_ip')
    db_username = os.getenv('db_username')
    db_password = os.getenv('db_password')
    db_name = os.getenv('db_name')
    port = int(os.getenv('port'))
    client_id = int(os.getenv('client_id'))

    # Use the components to build the URI
    # print(port, type(port)) #debugging

    # print(client_id, type(client_id)) #debugging
    return db_ip,db_username,db_password,db_name,port,client_id

db_ip, db_username, db_password, db_name, port, client_id = load_env()
DATABASE_URI =f'postgresql://{db_username}:{db_password}@{db_ip}/{db_name}'

# Create the database engine
engine = create_engine(DATABASE_URI)

# Create a base class for declarative models
Base = declarative_base()

# Create a sessionmaker to interact with the database
Session = scoped_session(sessionmaker(bind=engine))

# Create a session
session = Session()



class orderDetails(Base):
    __tablename__ = 'orderDetails'
    id = Column(Integer, primary_key=True)
    order_id = Column(Integer, nullable=False)
    symbol = Column(String(50), nullable=False)
    action = Column(String(50), nullable=False)
    ordertype = Column(String(50), nullable=False)
    quantity = Column(Integer, nullable=False)
    limitprice = Column(String(50), nullable=True)
    timeinForce = Column(String(50), nullable=True, default=None)
    gtddatetime = Column(String(50), nullable=True, default=None)
    orderref = Column(String(50), nullable=False)
    order_time = Column(String(50), nullable=True)
    ibker_submit_status = Column(String(50), nullable=True)
    executed_id = Column(String(50), nullable=True)
    executed_price = Column(String(50), nullable=True)
    executed_order_time = Column(String(50), nullable=True)  # This is the column you're inserting into
    executed_order_reference = Column(String(50), nullable=True)
    executed_order_status = Column(String(50), nullable=False)
    commission = Column(Numeric, nullable=True)
    

Base.metadata.create_all(engine)



# Define IBApp (Order Placement and Live Data Collection) class
class IBApp(EWrapper, EClient):
    def __init__(self):
        EClient.__init__(self, self)

        ## Set the notice day
        self.notice_day = os.getenv('notice_day')
        self.session = session

        # Initialize live data holders
        
        self.live_pnl_data = []
        self.live_position_data = []
        self.account_values = {}
        self.order_status = None
        self.market_data = {}
        self.open_orders = []
        self.executions = []
        self.id_connectValue = False
        self.latest_error = []
        self.symbols_data = {
            'ZB': {'bid_levels': [], 'ask_levels': []},
            'ZN': {'bid_levels': [], 'ask_levels': []},
            'ZF': {'bid_levels': [], 'ask_levels': []},
            'ZT': {'bid_levels': [], 'ask_levels': []},
        }

        ## For Account Summary
        self.update_received = threading.Event()  # Event to signal when update is received
        # List of required keys
        self.required_keys = [
            "AccountCode", "AccountOrGroup", "AccruedCash", "AccruedCash-C", "AccruedCash-S",
            "Billable", "Billable-C", "Billable-S", "BuyingPower", "CashBalance", 
            "CorporateBondValue", "Currency", "FullAvailableFunds", "FullAvailableFunds-C", 
            "FullAvailableFunds-S", "FuturesPNL", "TBondValue", "TBillValue"
        ]


    #def place_order(self):
    def place_order(self, symbol='', action='', ordertype='', qty=0, price=0 ,expiry = '' , time_in_force = '' ,gtd_datetime = '', stop_limit_price = '' , session = session ):
        """Place an order for the specified contract and action."""
        # print('Entering place_order...')


        contract = Contract()
        contract.symbol = symbol
        contract.secType = 'FUT'
        contract.exchange = 'CBOT'
        contract.currency = 'USD'
        contract.lastTradeDateOrContractMonth = '2025' + expiry  # March 2024 contract (format YYYYMM)

        order = Order()
        order.action = action
        order.totalQuantity = qty

        if ordertype == 'STOP-LIMIT':
            ordertype = 'STOP_LIMIT'
            order.auxPrice =stop_limit_price
        order.orderType = ordertype

        ## Convert Value in decimals 
        if ordertype == 'LIMIT' or ordertype == 'STOP_LIMIT':
            if time_in_force == 'GTD':
                
                order.tif = time_in_force
                original_datetime = datetime.strptime(gtd_datetime, '%Y-%m-%dT%H:%M')

                # Convert the datetime object to the desired string format
                formatted_datetime_str = original_datetime.strftime('%Y%m%d %H:%M:%S')
                formatted_datetime_str = f'{formatted_datetime_str} US/Central'
                #gtd_datetime = gtd_datetime.strftime('%Y%m%d-%H:%M:%S') + ' US/Eastern'
                order.goodTillDate = formatted_datetime_str 

            elif (time_in_force == 'GTC') :
                order.tif = time_in_force

            elif (time_in_force == 'RTH'):
                order.useRTH = True

            elif (ordertype == 'STOP_LIMIT') and (time_in_force == None):
                order.outsideRth = True  # Allow trading outside regular hours defulat
                time_in_force = 'OutSideRTH'

            order.lmtPrice = price

           
        
   
        
        order.eTradeOnly = False
        order.smartRouting = False
        order.firmQuoteOnly = False
        order.orderRef ='Macro_Order'
        

        order_id = int(get_next_order_id())
     

        #print('order id in order place - -- '  , type(self.order_id))
        #order_id= 1000
        #print('order data---------' ,order)

        self.placeOrder(order_id  , contract, order)

        # dubai_tz = pytz.timezone("Asia/Dubai")
        # dubai_time = datetime.now(dubai_tz)
        # dubai_datetime = dubai_time.strftime("%Y-%m-%d %H:%M:%S")

        
        try:
            session = Session()
            order_data = orderDetails(
                order_id=order_id,
                symbol=symbol,
                action=action,
                ordertype=ordertype,
                quantity=qty,
                limitprice=decimal_to_handle(price),
                timeinForce=time_in_force,
                gtddatetime=gtd_datetime,
                orderref=order.orderRef,
                order_time=import_utc_time(),
                ibker_submit_status=None,
                executed_id=None,
                executed_price=None,
                executed_order_time=None,  # This corresponds to the new column
                executed_order_reference=None,
                executed_order_status= 'Submitted Order',
                commission = 0
            )
        
            session.add(order_data)
            session.commit()
            # print(f"Order placed: {order.action} {order.totalQuantity} shares of {contract.symbol} at {'market price' if self.ordertype == 'MKT' else self.price}")

        except Exception  as e:
            session.rollback()
        finally:
            session.close()

        return order_id

    def place_bracket_order(self  ,symbol='', action='', qty=0, price=0 ,expiry = '' , time_in_force = '' ,gtd_datetime = '',profit_price = 0 , stop_loss_price = 0, session = session  ):
        """ Method to place a bracket order """

        ## Set Expiry 
        expiry_day = '2025' + expiry
        if action == 'BUY':
            take_profit_action = 'SELL'
            take_stop_loss_action = 'SELL'
        elif action == 'SELL':
            take_profit_action = 'BUY'
            take_stop_loss_action = 'BUY'


        

    
        # Define the contract 
        contract = Contract()
        contract.symbol = symbol 
        contract.secType = 'FUT'
        contract.exchange = 'CBOT'
        contract.currency = 'USD'
        contract.lastTradeDateOrContractMonth = expiry_day
        # Create the primary order (Limit Buy order)
        primary_order = Order()
        primary_order.action = action
        primary_order.orderType = 'LMT'
        primary_order.lmtPrice = price
        primary_order.totalQuantity = int(qty)
        primary_order.eTradeOnly = False
        primary_order.smartRouting = False  # Disable Smart Routing if it is causing issues
        primary_order.orderRef = 'Macro_Order'
        primary_order.firmQuoteOnly = False  # Explicitly disable the 'FirmQuoteOnly' attribute
        

        # Create the Take Profit order (Limit Sell order)
        take_profit_order = Order()

        if time_in_force == 'GTD':

            # primary_order.tif = time_in_force
            # original_datetime = datetime.strptime(self.gtd_datetime, '%Y-%m-%dT%H:%M')
            # # Convert the datetime object to the desired string format
            # formatted_datetime_str = original_datetime.strftime('%Y%m%d %H:%M:%S')
            # formatted_datetime_str = f'{formatted_datetime_str} US/Central'
            # #gtd_datetime = gtd_datetime.strftime('%Y%m%d-%H:%M:%S') + ' US/Eastern'
            # primary_order.goodTillDate = formatted_datetime_str
            pass

        elif (time_in_force == 'GTC') :
            primary_order.tif = time_in_force

        elif (time_in_force == 'RTH'):
            primary_order.useRTH = True

        else:
            primary_order.outsideRth = True
            time_in_force = 'OutSideRTH'

        take_profit_order.action = take_profit_action
        take_profit_order.orderType = 'LMT'
        take_profit_order.totalQuantity = int(qty)
        take_profit_order.eTradeOnly = False
        take_profit_order.smartRouting = False  # Disable Smart Routing if it is causing issues
        take_profit_order.firmQuoteOnly = False  # Explicitly disable the 'FirmQuoteOnly' attribute
        take_profit_order.orderRef = 'Macro_Order'
        take_profit_order.lmtPrice = profit_price  # Take profit price

        # Create the Stop Loss order (Stop Sell order)
        stop_loss_order = Order()
        stop_loss_order.action = take_stop_loss_action
        stop_loss_order.orderType = 'STP'
        stop_loss_order.totalQuantity = int(qty)
        stop_loss_order.eTradeOnly = False
        stop_loss_order.smartRouting = False  # Disable Smart Routing if it is causing issues
        stop_loss_order.firmQuoteOnly = False  # Explicitly disable the 'FirmQuoteOnly' attribute
        stop_loss_order.orderRef = 'Macro_Order'
        stop_loss_order.auxPrice = stop_loss_price  # Stop price for stop loss

        # Link the Take Profit and Stop Loss orders to the primary order
        self.order_id= int(get_next_order_id())
        
        take_profit_order.parentId = self.order_id
        stop_loss_order.parentId = self.order_id

        # Place the orders
        # print("Placing Primary Order")
        self.placeOrder(self.order_id, contract, primary_order)
        # print("Placing Take Profit Order")
        order_id_profit = int(get_next_order_id())
        
        self.placeOrder(order_id_profit, contract, take_profit_order)
        # print("Placing Stop Loss Order")
        order_id_stop_loss = int(get_next_order_id())
       
        self.placeOrder(order_id_stop_loss, contract, stop_loss_order)

        try:
            session = Session()
             # Primary Order Data
            primary_order_data = orderDetails(
                order_id=self.order_id,
                symbol=symbol,
                action=action,
                ordertype='(Bracket Order)' + primary_order.orderType,
                quantity=int(qty),
                limitprice=decimal_to_handle(price),
                timeinForce=time_in_force,
                gtddatetime=gtd_datetime,
                orderref='Macro_Order',
                order_time=import_utc_time(),
                ibker_submit_status=None,
                executed_id=None,
                executed_price=None,
                executed_order_time=None,
                executed_order_reference=None,
                executed_order_status= 'Submitted Order',
                commission = 0
            )
            session.add(primary_order_data)

            # Take Profit Order Data
            take_profit_order_data = orderDetails(
                order_id=order_id_profit,
                symbol=symbol,
                action=take_profit_action,
                ordertype='(Bracket order)' + take_profit_order.orderType,
                quantity=int(qty),
                limitprice=decimal_to_handle(profit_price),
                timeinForce=time_in_force,
                gtddatetime=gtd_datetime,
                orderref='Macro_Order',
                order_time=import_utc_time(),
                ibker_submit_status=None,
                executed_id=None,
                executed_price=None,
                executed_order_time=None,
                executed_order_reference=None,
                executed_order_status= 'Submitted Order',
                commission = 0
                
            )
            session.add(take_profit_order_data)

            # Stop Loss Order Data
            stop_loss_order_data = orderDetails(
                order_id=order_id_stop_loss,
                symbol=symbol,
                action=take_stop_loss_action,
                ordertype='(Bracket order)' + stop_loss_order.orderType,
                quantity=int(qty),
                limitprice=decimal_to_handle(stop_loss_price),
                timeinForce=time_in_force,
                gtddatetime=gtd_datetime,
                orderref='Macro_Order',
                order_time=import_utc_time(),
                ibker_submit_status=None,
                executed_id=None,
                executed_price=None,
                executed_order_time=None,
                executed_order_reference=None,
                executed_order_status= 'Submitted Order',
                commission = 0
                
            )
            session.add(stop_loss_order_data)

            session.commit()
           

        except Exception  as e:
            session.rollback()
        finally:
            session.close()

        return self.order_id
    

   
    # for OCO order place
    def place_oco_exit_orders(self, symbol='', action='', qty=0, expiry='', time_in_force='', gtd_datetime='',
                            profit_price=0, stop_loss_price=0, session=session):
        
        if time_in_force == 'RTH':
            time_in_force = 'OutSideRTH'
        
        expiry_day = '2025' + expiry  # format: 'YYYYMM'
        
        # Define the contract
        contract = Contract()
        contract.symbol = symbol
        contract.secType = 'FUT'
        contract.exchange = 'CBOT'
        contract.currency = 'USD'
        contract.lastTradeDateOrContractMonth = expiry_day

        # Unique OCO group
        oca_group = f"OCO_{int(time.time() * 1000)}"
        print(f"🔗 Creating OCO group: {oca_group}")

        # 🎯 PROFIT Order
        profit_order = Order()
        
        profit_order.action = action
        profit_order.orderType = "LMT"
        profit_order.totalQuantity = int(qty)
        profit_order.lmtPrice = profit_price
        profit_order.ocaGroup = oca_group
        profit_order.ocaType = 1
        profit_order.transmit = False
        profit_order.orderRef = 'Macro_Order'
        profit_order.eTradeOnly = False
        profit_order.smartRouting = False
        profit_order.firmQuoteOnly = False
        # profit_order.outsideRth = True
        
        # 🛑 STOP LOSS Order
        stop_order = Order()
        stop_order.action = action
        stop_order.orderType = "STP"
        stop_order.totalQuantity = qty
        stop_order.auxPrice = stop_loss_price
        stop_order.ocaGroup = oca_group
        stop_order.ocaType = 1
        stop_order.transmit = True
        stop_order.orderRef = 'Macro_Order'
        stop_order.eTradeOnly = False
        stop_order.smartRouting = False
        stop_order.firmQuoteOnly = False
        stop_order.outsideRth = True
        
        # Apply GTD Date if needed
        if time_in_force == 'GTD' and gtd_datetime:
            formatted_datetime = datetime.strptime(gtd_datetime, '%Y-%m-%dT%H:%M').strftime('%Y%m%d %H:%M:%S')
            formatted_datetime += ' US/Central'
            profit_order.goodTillDate = formatted_datetime
            stop_order.goodTillDate = formatted_datetime
        elif time_in_force == 'GTC':
            stop_order.tif = time_in_force
            profit_order.tif = time_in_force

      
            
            

        print("📥 Placing OCO EXIT orders...")
        order_id_profit = int(get_next_order_id())
        order_id_stop_loss = order_id_profit +1
        print(f'oco order id : {order_id_profit}' )
        self.placeOrder(order_id_profit, contract, profit_order)

        order_id_stop_loss = int(get_next_order_id())

        print(f'stop loss order id : {order_id_stop_loss}')
        self.placeOrder(order_id_stop_loss, contract, stop_order)

        # ✅ Save to database
        try:
            session = Session()

            # take_profit_order_data = orderDetails(
            #     order_id=order_id_profit,
            #     symbol=symbol,
            #     action=action,
            #     ordertype='(OCO order) LMT',
            #     quantity=int(qty),
            #     limitprice=decimal_to_handle(profit_price),
            #     timeinForce=time_in_force,
            #     gtddatetime=gtd_datetime,
            #     orderref='Macro_Order',
            #     order_time=import_dubai_time(),
            #     executed_order_status='Submitted Order'
            # )
            # session.add(take_profit_order_data)

            stop_loss_order_data = orderDetails(
                order_id=order_id_stop_loss,
                symbol=symbol,
                action=action,
                ordertype='(OCO order) STP',
                quantity=int(qty),
                limitprice=decimal_to_handle(stop_loss_price),
                timeinForce=time_in_force,
                gtddatetime=gtd_datetime,
                orderref='Macro_Order',
                order_time=import_utc_time(),
                executed_order_status='Submitted Order',
                commission = 0
            )
            session.add(stop_loss_order_data)

            session.commit()

        except Exception as e:
            print(f"❌ DB Error: {e}")
            session.rollback()
        finally:
            session.close()

        return order_id_stop_loss

    def order_modify(self  ,order_id = '' ,symbol='', action ='',qty = 0, new_price = 0, orderref = '' ,session = session ,user_name ='' ):

        expiry_day = os.getenv('expiry_day')
        price = handle_to_decimal(price = new_price)
        contract = Contract()
        contract.symbol = symbol 
        contract.secType = 'FUT'
        contract.exchange = 'CBOT'
        contract.currency = 'USD'
        contract.lastTradeDateOrContractMonth = expiry_day
        # Create the primary order (Limit Buy order)
        order = Order()
        order.action = action
        order.orderType = 'LMT'
        order.lmtPrice = price
        order.totalQuantity = int(qty)
        order.eTradeOnly = False
        order.smartRouting = False  # Disable Smart Routing if it is causing issues
        order.firmQuoteOnly = False  # Explicitly disable the 'FirmQuoteOnly' attribute
        order.orderRef = orderref

        self.placeOrder(int(order_id)  , contract, order)

        try:
            order = session.query(orderDetails).filter_by(order_id=order_id).first()
            last_price = order.limitprice
            if order:
                order.limitprice = new_price
        
            record_dump = PriceModificationLog(
                            user_name= user_name,
                            order_id =int(order_id),
                            symbol = symbol,
                            action = action,
                            qty = int(qty),
                            order_ref = orderref,
                            last_price = last_price,
                            new_update_price = new_price


            )

            session.add(record_dump)
        # session.flush()
            session.commit()
        except Exception  as e:
            print('error in modife code -------' , e)
            session.rollback()
        finally:
            session.close()

    def orderStatus(self, orderId: int, status: str, filled: int, remaining: int, avgFillPrice: float,
                    permId: int, parentId: int, lastFillPrice: float, clientId: int, whyHeld: str,
                    mktCapPrice: float):
        """ Called when the order status is updated """
        # print(f"Order Status: {orderId}, Status: {status}, Filled: {filled}, Remaining: {remaining}, "
        #       f"Avg Fill Price: {avgFillPrice}, Last Fill Price: {lastFillPrice}, Market Cap Price: {mktCapPrice} , "
        #       f"Order ID: {permId}, WhyHeld: {whyHeld}, ParentID: {parentId}, ClientID: {clientId}")
        self.order_status = status
    
    def error(self, reqId, errorCode, errorString , advancedOrderRejectJson = ''):
        """Handle error messages from the API."""
        current_datetime = import_dubai_time()
        error_message = f"Datetime : {current_datetime} : Error (ReqId: {reqId}): {errorCode} - {errorString}"
        print(f"Error: {error_message}")
        error_log_save(current_datetime = current_datetime, error_code = str(errorCode) , massage = errorString )
        # List of error codes to handle
        errorCode_list = [103, 109, 110, 10147]

        # Clear and store specific errors
        if errorCode in errorCode_list:
            self.latest_error.clear()
            error_data = {
                'error_code': errorCode,
                'massage': errorString  # Fixed typo: 'massage' -> 'message'
            }
            self.latest_error.append(error_data)

        # Log the error
        #logger.error(error_message)

        # Update order status in the database for specific error codes
        if errorCode in [103,110, 202 , 399]:
            session = None
            try:
                session = Session()
                completed_data_id = session.query(orderDetails).filter_by(order_id=reqId).first()

                if completed_data_id:
                    if errorCode == 103:
                        completed_data_id.executed_order_status = 'Order Reject Duplicate id'

                    elif errorCode == 110:
                        completed_data_id.executed_order_status = 'The price does not conform to the minimum price variation for this contract.'

                    elif errorCode == 202:
                        completed_data_id.executed_order_status = 'Cancelled Order'
                        
                    elif errorCode == 110:   
                        completed_data_id.executed_order_status = 'Rejected Order'
                session.flush()
                session.commit()  # Commit changes to the database
            except Exception as e:
                if session:
                    session.rollback()  # Rollback in case of an error
                #logger.error(f"Database error: {e}")  # Log the database error
            finally:
                if session:
                    session.close()  # Always close the session
                
    def pnl(self, reqId, dailyPnL, unrealizedPnL, realizedPnL):
        """Called when PnL data is returned"""
        try:
            print(
                f"PnL -> reqId: {reqId}, "
                f"Daily PnL: {dailyPnL}, "
                f"Unrealized PnL: {unrealizedPnL}, "
                f"Realized PnL: {realizedPnL}"
            )

            # Round values safely
            daily = round(dailyPnL or 0, 2)
            unrealized = round(unrealizedPnL or 0, 2)
            realized = round(realizedPnL or 0, 2)

            # --- Update or Insert into DB ---
            pnl_record = session.query(LivePnlData).filter_by().first()   # only 1 row needed
            
            if pnl_record:
                # update existing row
                pnl_record.dailyPnL = daily
                pnl_record.unrealizedPnL = unrealized
                pnl_record.realizedPnL = realized
            else:
                # insert first row
                pnl_record = LivePnlData(
                    dailyPnL=daily,
                    unrealizedPnL=unrealized,
                    realizedPnL=realized
                )
                session.add(pnl_record)

            session.commit()

        except Exception as e:
            current_datetime = import_dubai_time()
            print(f'{current_datetime} | error in pnl code: {e}')
            session.rollback()


    def position(self, account: str, contract: Contract, position: float, avgCost: float):
        # if position == 0:
        #     return   
        """Called when position data is returned"""
        try:
            Position = 'Short' if position < 0 else 'Long'
            Qty = abs(position)
            expiry_date = contract.lastTradeDateOrContractMonth if contract.lastTradeDateOrContractMonth else "N/A"
            multiplier = contract.multiplier if contract.multiplier else "?"
            print(f"Account: {account}, Symbol: {contract.symbol}, Position: {Position}, Qty: {Qty}, Avg Cost: {avgCost} , expiry : {expiry_date} | Multiplier : {multiplier}")
            ## IF position carry in current month then position flag red other wise green 
            expiry_date_obj = datetime.strptime(expiry_date, "%Y%m%d")
            expiry_month = expiry_date_obj.month 
            current_date_str = import_dubai_time()
            current_date_obj = datetime.strptime(current_date_str, "%Y-%m-%d %H:%M:%S")
            current_month_obj = current_date_obj.month
            if current_month_obj == expiry_month:
                position_flag = 'red'
            else:
                position_flag = 'green'

            # # Define contract multipliers
            # multipliers = {
            #     "ZB": 1000,
            #     "ZN": 1000,
            #     "ZF": 1000,
            #     "ZT": 2000,
            #     "SOFR1": 4187
            # }


            # # Determine the correct multiplier
            # multiplier = multipliers.get(contract.symbol, 1)
            
            avg_price = round(avgCost / int(contract.multiplier), 5)  # Convert avgCost to avgPrice
            avg_price = convert_price_to_handle(avg_price ,contract.symbol ,position )

            # Check if the symbol is already in the list, if so update it, else add a new entry
            existing_position = next((item for item in self.live_position_data if item['Symbol'] == contract.symbol and item['Expiry'] == contract.lastTradeDateOrContractMonth),None)
            if existing_position:
                # Update the existing position
                existing_position['Position'] = Position
                existing_position['Qty'] = position
                existing_position['Avg_Cost'] = avg_price
            else:
                # Append new data if no existing position found
                self.live_position_data.append({
                    'Symbol': contract.symbol,
                    'Expiry': expiry_date,
                    'Position': Position,
                    'Qty': position,
                    'Avg_Cost': avg_price,
                    'position_flag' : position_flag
                })
        except Exception as e:
            print(f'{current_date_obj} | error in position part: {e}')


    def updateAccountValue(self, key: str, val: str, currency: str, accountName: str):
        """Handle account value updates"""
        try:
            if key in self.required_keys:
                self.account_values[key] = {
                    'value': val,
                    'currency': currency,
                    'account': accountName
                }
        except Exception as e:
            current_datetime = import_dubai_time()
            print(f'{current_datetime} | error in updateAccountValue : {e}')

    def accountDownloadEnd(self, accountName: str):
        """Called when account download ends"""
        # print("Account download complete.")
        # Optionally trigger the Flask API to send live data at this point
    def request_pnL(self):
        """Request PnL data for the current account with a unique ticker_id"""
        try:
            load_dotenv()
            account = os.getenv('account')
            self.reqPnL(102 , account, '')  # Replace with your account number

        except Exception as e:
            current_datetime = import_dubai_time()
            print(f'{current_datetime} | error in request_pnL: {e}')
        
    def request_positions(self):
        """Request positions from Interactive Brokers with a unique ticker_id"""
        self.reqPositions()
        

    def tickPrice(self, reqId, tickType, price, attrib):

        if tickType == TickTypeEnum.BID:
            self.update_market_data(reqId, 'bid', price)
        elif tickType == TickTypeEnum.ASK:
            self.update_market_data(reqId, 'ask', price )
        
    def update_market_data(self, reqId, price_type, price):
        symbol = self.reqId_to_symbol(reqId)
        if symbol not in self.market_data:
            self.market_data[symbol] = {'bid': None, 'ask': None}

        # Convert float to formatted price string
        big_handle = int(price)
        small_handle = (price - big_handle) / 0.03125
        price_str = f"{big_handle}-{small_handle}"

        if symbol == 'ZB':
            price_str = price_str[0:-2]
        elif symbol == 'ZN':
            price_str = price_str[0:8]
        elif symbol == 'ZF':
            price_str = price_str.ljust(9, '0')[:9]
        elif symbol == 'ZT':
            price_str = price_str.ljust(10, '0')[:10]

        self.market_data[symbol][price_type] = price_str
        self.market_data[symbol]['Expiry'] = self.notice_day

        dubai_time_str = import_dubai_time()
        dubai_time_obj = datetime.strptime(dubai_time_str, "%Y-%m-%d %H:%M:%S")
        self.market_data[symbol]['datetime'] = dubai_time_obj.strftime('%H:%M:%S')

        # # Parse datetime from your custom import
        # utc_time_str = import_utc_time()
        # utc_time_obj = datetime.strptime(utc_time_str, "%Y-%m-%d %H:%M:%S")
        # self.market_data[symbol]['datetime'] = utc_time_obj.strftime('%H:%M:%S')

        # # ✅ Save to database
        # try:
            
        #     existing_entry = session.query(LiveBidAskData).filter_by(symbol=symbol).first()
        #     if not existing_entry:
        #         # Insert new
        #         new_entry = LiveBidAskData(
        #             symbol=symbol,
        #             bid_price=price_str if price_type == 'bid' else '0-00',
        #             ask_price=price_str if price_type == 'ask' else '0-00',
        #             datetime_utc=utc_time_obj,
        #             notice_day=self.notice_day
        #         )
        #         session.add(new_entry)
        #     else:
        #         # Update existing
        #         if price_type == 'bid':
        #             existing_entry.bid_price = price_str
        #         elif price_type == 'ask':
        #             existing_entry.ask_price = price_str

        #         existing_entry.datetime_utc = utc_time_obj
        #         existing_entry.notice_day = self.notice_day

        #     session.commit()
        # except Exception  as e:
        #     print(f'Error in live Bid and Ask funcation: {e}')
        #     session.rollback()
        # finally:
        #     session.close()

        # print(self.market_data) #debugging
    def reqId_to_symbol(self, reqId):
        if reqId == 0:
            return 'ZB'
        elif reqId == 1:
            return 'ZN'
        elif reqId == 2:
            return 'ZF'
        elif reqId == 3:
            return 'ZT'
        else:
            return 'Unknown'
        
    def request_live_market_data(self):
        # expiry_date = auto_shift_expiry()
        expiry_date = os.getenv('expiry_day')

        #print('in live price expiry day*********************************' , expiry_date)
        #print('expiry- ------------------------' , expiry_date)
        self.reqMarketDataType(1)
        # Create contracts for ZB, ZN, ZT, ZF futures
        contracts = [
            {'symbol': 'ZB', 'secType': 'FUT', 'exchange': 'CBOT', 'lastTradeDateOrContractMonth': expiry_date, 'currency': 'USD'},
            {'symbol': 'ZN', 'secType': 'FUT', 'exchange': 'CBOT', 'lastTradeDateOrContractMonth': expiry_date, 'currency': 'USD'},
            {'symbol': 'ZF', 'secType': 'FUT', 'exchange': 'CBOT', 'lastTradeDateOrContractMonth': expiry_date, 'currency': 'USD'},
            {'symbol': 'ZT', 'secType': 'FUT', 'exchange': 'CBOT', 'lastTradeDateOrContractMonth': expiry_date, 'currency': 'USD'}
        ]
        
        # # Request market data for all contracts
        for i, contract_info in enumerate(contracts, start=0):
            contract = Contract()
            contract.symbol = contract_info['symbol']
            contract.secType = contract_info['secType']
            contract.exchange = contract_info['exchange']
            contract.lastTradeDateOrContractMonth = contract_info['lastTradeDateOrContractMonth']
            contract.currency = contract_info['currency']
            self.reqMktData(i, contract, '', False, False, [])
           
            
## Check open order position
    def openOrder(self, orderId: int, contract: Contract, order: Order, orderState: OrderState):
        if not order.orderRef or not order.orderRef.strip():
            order.orderRef = "TWS_Order"

        if orderId == 0:
            orderId = order.permId
        """ This function is called for each open order. """
        #print(f"Open Order: OrderId: {orderId}, Symbol: {contract.symbol}, Action: {order.action}, Quantity: {order.totalQuantity}, Price: {order.lmtPrice}, Status: {orderState.status}")
        self.open_orders.append({
            "orderId": orderId,
            "symbol": contract.symbol,
            "action": order.action,
            "quantity": order.totalQuantity,
            "price": order.lmtPrice,
            "status": orderState.status,
            "OrderRef" : order.orderRef
        })
        try:
            dubai_tz = pytz.timezone('Asia/Dubai')
            current_time = datetime.now(dubai_tz)
            session = Session()
            open_order_id = session.query(orderDetails).filter_by(order_id=orderId).first()
            if open_order_id:
               
                open_order_id.executed_order_status = 'Open Order'
            
            elif not open_order_id:
                # Now crzate the object
                open_order_data = orderDetails(  
                    order_id=orderId,
                    symbol=contract.symbol,
                    action=order.action,
                    ordertype=order.orderType,
                    quantity=order.totalQuantity,
                    limitprice=decimal_to_handle(order.lmtPrice),
                    timeinForce='-',
                    gtddatetime='-',
                    orderref=order.orderRef,
                    order_time=import_utc_time(),
                    ibker_submit_status='-',
                    executed_id='-',
                    executed_price='-',
                    executed_order_time='-',
                    executed_order_reference = order.orderRef,
                    executed_order_status='Open Order',
                    commission = 0
                )
                session.add(open_order_data)
            # elif current_time.hour == 1 and current_time.minute == 30:
            #     # Perform the update on the matching rows
            #     session.query(orderDetails).filter(
            #         orderDetails.executed_order_status == 'Open Order',
            #         or_(
            #             orderDetails.timeinForce == None,  # NULL check
            #             orderDetails.timeinForce == ""     # Empty string check
            #         )
            #     ).update(
            #         {orderDetails.executed_order_status: 'Cancelled Order'}
            #     )
            # session.flush()
            session.commit()
        except Exception  as e:
            session.rollback()
        finally:
            session.close()


    def cancelOrder(self, orderId):
        
        print(f"Cancelling order_id: {orderId}")
        from ibapi.order_cancel import OrderCancel
        cancel_obj = OrderCancel()  # create a blank cancel object
        EClient.cancelOrder(self, orderId, cancel_obj)

        #super().cancelOrder(orderId)  # For ubantu and for later version 

    def execDetails(self, reqId: int, contract: Contract, execution: Execution):
        """Called when a trade (execution) occurs."""
        if not execution.orderRef or not execution.orderRef.strip():
            execution.orderRef = "Macro_Order"

        if execution.orderId == 0:
            execution.orderId = execution.permId
        print(f"Execution details: {execution.orderId}, Symbol: {contract.symbol}, Action: {execution.side}, Quantity: {execution.shares}, Price: {execution.price}, Time: {execution.time} , orderRef : {execution.orderRef}")
        self.executions.append({
            "execId": execution.execId,
            'order_id' : execution.orderId,
            "symbol": contract.symbol,
            "action": execution.side,
            "quantity": execution.shares,
            "price": execution.price,
            "time": execution.time,
            'orderRef' : execution.orderRef,
            "order_status" : 'Completed order'
            
        })
         # === 1. Update or Insert orderDetails ===
        try:
            session = Session()
            completed_data_id = session.query(orderDetails).filter_by(order_id= execution.orderId).first()
            # print('part  A is Start ----------------')
            if completed_data_id:
                if not completed_data_id.executed_order_time:
                    completed_data_id.executed_order_time = import_utc_time()  # Set time only once
                completed_data_id.executed_order_status = 'Completed Order'
                completed_data_id.executed_id = execution.execId
                completed_data_id.executed_order_time = datetime.strptime(execution.time , "%Y%m%d-%H:%M:%S").strftime("%Y-%m-%d %H:%M:%S")
                completed_data_id.executed_price= decimal_to_handle(execution.price)
                completed_data_id.executed_order_reference = execution.orderRef

            elif not completed_data_id:
               
                executed_order_data = orderDetails(
                order_id=execution.orderId,
                symbol=contract.symbol,
                action=execution.side,
                #ordertype=self.ordertype,
                ordertype='LIMIT',
                quantity=execution.shares,
                limitprice=None,
                timeinForce=None,
                gtddatetime=None,
                orderref=execution.orderRef,
                order_time = import_utc_time(),
                ibker_submit_status=None,
                executed_id=execution.execId,
                executed_price= decimal_to_handle(execution.price),
                executed_order_time= datetime.strptime(execution.time , "%Y%m%d-%H:%M:%S").strftime("%Y-%m-%d %H:%M:%S"),  # This corresponds to the new column
                executed_order_reference=execution.orderRef,
                executed_order_status='Completed Order',
                commission = 0
              
                )
                
                session.add(executed_order_data)
            session.commit()
        except Exception  as e:
            print('error in code ' , e)
            session.rollback()
        finally:
            session.close()

         # === 2. Update clientWisePosition ===
        try:
            session = Session() 
            # Determine execution direction
            execution_qty = int(execution.shares)
            action = 'BUY' if execution.side == "BOT" else 'SELL'
            if action == 'SELL':
                execution_qty = -execution_qty

            # ✅ Check if this execution has already been processed
            #print(f"Execution details: {execution.execId}, Symbol: {contract.symbol}, Action: {execution.side}, Quantity: {execution.shares}, Price: {execution.price}, Time: {execution.time} , orderRef : {execution.orderRef}")
            already_done = session.query(ProcessedExecution).filter_by(exec_id=execution.execId).first()
            #print('already_done excu id ' ,already_done )
            if already_done:
                #print(f"Execution {execution.execId} already processed. Skipping.")
                return  # or continue if in a loop

            ## complete order Email Alert part
            if execution.orderRef != "Macro_Order" :

                # print('inside the alert part ')
                symbol = contract.symbol
                side = execution.side
                qty = execution.shares
                price = decimal_to_handle(execution.price)
                order_ref = execution.orderRef

                subject = f"[ALERT] {symbol} | {side.upper()} {qty} @ {price} | Ref: {order_ref}"
                print('subject is ' , subject)
                body = (
                    f"📌 Trade Execution Alert\n\n"
                    f"🔹 Symbol     : {symbol}\n"
                    f"🔹 Action     : {side.upper()}\n"
                    f"🔹 Quantity   : {qty}\n"
                    f"🔹 Price      : {price}\n"
                    f"🔹 Order Ref  : {order_ref}\n\n"
                    f"⏰ Please review this trade for confirmation or investigation."
                )
                current_environment = os.getenv('current_environment')
                if current_environment != 'local':
                    to_email = [
                        'anishmaurya709@gmail.com',
                        'abhisar@ksonsglobal.com',
                        'e.anand@kunvarji.com',
                        'anish.maurya@techaxion.com'
                    ]
                send_email_alert(
                    to_email=to_email,
                    subject=subject,
                    body=body
                )

            # ✅ Proceed with position update only if not already done
            if execution.orderRef and contract.symbol and execution.time:
                record = session.query(clientWisePosition).filter_by(
                    symbol=contract.symbol,
                    order_ref=execution.orderRef
                ).first()

                # print('after the filter')
                print(record)

                if record:
                    # print('record found - updating quantity')
                    new_qty = record.qty + execution_qty
                    record.qty = new_qty
                    record.last_trade_time = execution.time
                    record.action = 'SELL' if new_qty < 0 else 'BUY'
                else:
                    # print('new position - inserting record')
                    new_entry = clientWisePosition(
                        last_trade_time=execution.time,
                        symbol=contract.symbol,
                        action=action,
                        qty=execution_qty,
                        order_ref=execution.orderRef
                    )
                    session.add(new_entry)

                # ✅ Log the processed execution ID
                session.add(ProcessedExecution(exec_id=execution.execId))

                session.commit()

        except Exception as e:
            session.rollback()
        finally:
            session.close()

    def commissionReport(self, commissionReport):
        # print(f"Commission Report -> ExecId: {commissionReport.execId}, "
        #       f"Commission: {commissionReport.commission}, "
        #       f"Currency: {commissionReport.currency}, "
        #       f"RealizedPnL: {commissionReport.realizedPNL}")
        try:
            completed_data_id = session.query(orderDetails).filter_by(executed_id= commissionReport.execId).first()
            if completed_data_id:
               if not completed_data_id.commission:  # only update if empty
                completed_data_id.commission =  float(commissionReport.commission)
                session.commit()

        except Exception as e:
            session.rollback()
        finally:
            session.close()


    def updateMktDepth(self, reqId: TickerId, position: int, operation: int, side: int, price: float, size: Decimal):
        operation_str = {0: 'Insert', 1: 'Update', 2: 'Delete'}.get(operation, 'Unknown')
        side_str = {0: 'Ask', 1: 'Bid'}.get(side, 'Unknown')
        current_datetime = datetime.utcnow()

        symbol = self.get_symbol_from_req_id(reqId)
        if not symbol or side_str == 'Unknown':
            return
        # print(f'symbol name : {symbol} | price : {price}')
        # Convert float price to handle format
        big_handle = int(price)
        small_handle = (price - big_handle) / 0.03125
        price_str = f"{big_handle}-{small_handle}"

        if symbol == 'ZT' and len(price_str) < 10:
            price_str = price_str.ljust(10, '0')

        # Update in-memory structure
        level_data = (position, price_str, size, current_datetime)

        if side == 0:
            if len(self.symbols_data[symbol]['ask_levels']) < 10:
                self.symbols_data[symbol]['ask_levels'].append(level_data)
            else:
                self.symbols_data[symbol]['ask_levels'][position] = level_data
        elif side == 1:
            if len(self.symbols_data[symbol]['bid_levels']) < 10:
                self.symbols_data[symbol]['bid_levels'].append(level_data)
            else:
                self.symbols_data[symbol]['bid_levels'][position] = level_data

        # Save to DB with try-except-finally
        # print('market depth data --------------',self.symbols_data)
        try:
            stmt = insert(MarketDepthLevel).values(
                symbol=symbol,
                position=position,
                side=side_str,
                price=price_str,
                size=size,
                timestamp=current_datetime
            ).on_conflict_do_update(
                index_elements=['symbol', 'position', 'side'],
                set_={
                    'price': price_str,
                    'size': size,
                    'timestamp': current_datetime
                }
            )

            session.execute(stmt)
            session.commit()
        except SQLAlchemyError as e:
            session.rollback()
            print(f"[DB ERROR] Failed to save market depth: {e}")
        finally:
            session.close()


        

    def updateMktDepthL2(self, reqId: TickerId, position: int, marketMaker: str, operation: int, side: int, price: float, size: Decimal, isSmartDepth: bool):
        operation_str = {0: 'Insert', 1: 'Update', 2: 'Delete'}.get(operation, 'Unknown')
        side_str = {0: 'Ask', 1: 'Bid'}.get(side, 'Unknown')
        symbol = self.get_symbol_from_req_id(reqId)
        
        if symbol:
            print(f"UpdateMarketDepthL2 for {symbol}. ReqId: {reqId}, Position: {position}, MarketMaker: {marketMaker}, "
                  f"Operation: {operation_str}, Side: {side_str}, Price: {price}, Size: {size}, "
                  f"IsSmartDepth: {isSmartDepth}")

    def get_symbol_from_req_id(self, reqId: TickerId):
        if reqId == 2001:
            return 'ZB'
        elif reqId == 2002:
            return 'ZN'
        elif reqId == 2003:
            return 'ZT'
        return None

    def request_marketDepth(self):
        # expiry_date = auto_shift_expiry()
        expiry_date = os.getenv('expiry_day')
        contracts = [
            {'symbol': 'ZB', 'lastTradeDateOrContractMonth': expiry_date},
            {'symbol': 'ZN', 'lastTradeDateOrContractMonth': expiry_date},
            {'symbol': 'ZT', 'lastTradeDateOrContractMonth': expiry_date},
        ]

        req_ids = [2001, 2002, 2003]
        for i, contract_info in enumerate(contracts):
            contract = Contract()
            contract.symbol = contract_info['symbol']
            contract.secType = "FUT"
            contract.currency = "USD"
            contract.exchange = "CBOT"
            contract.lastTradeDateOrContractMonth = contract_info['lastTradeDateOrContractMonth']
            
            self.reqMktDepth(req_ids[i], contract, 10, False, [])

    def continuous_requests(self):
        print("Running inside continuous requests")
        """Keep requesting PnL and positions at regular intervals"""
        self.request_marketDepth()
        self.request_live_market_data()  # Live Price Fetching
        self.request_pnL() # Request Pnl
        self.request_positions()

        load_dotenv()
        account = os.getenv('account')
        self.reqAccountUpdates(True, account) # Request Account details
        while True:
            # self.live_position_data.clear()
            self.reqAllOpenOrders() # Request for all position
            print('--------------------' , self.open_orders)
            # print("Running while True requests") #debugging
            # self.live_position_data.clear()
            self.reqAllOpenOrders() # Request for all position
            # print('--------------------' , self.open_orders)  #debugging

            self.open_orders.clear()
            self.reqExecutions(1, ExecutionFilter())  # Request execution details
            self.executions.clear()
            time.sleep(10)


