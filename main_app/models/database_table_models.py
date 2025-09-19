# main_app/models/database_table_models.py
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import inspect
from datetime import datetime
from sqlalchemy import Numeric
from sqlalchemy import Column, String, Integer, DateTime, UniqueConstraint, Boolean, Float
db = SQLAlchemy()
from main_app.dashboard_services.instruement_price_converter import import_dubai_time

# DASHBOARD PART---------------------------------------------------------------------------------------------------------------------

# User Model
class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    password_hash = db.Column(db.String(1000), nullable=False)  # Increased length
    is_approved = db.Column(db.Boolean, default=False)  # Super admin approval
    permissions = db.relationship('Permission', backref='user', lazy=True)
    is_super_admin = db.Column(db.Boolean, default=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)




# MacroController Model
class MacroController(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    instrument = db.Column(db.String(50), nullable=False)
    max_quantity = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(10), default='active')  # Added status field
    timestamp = db.Column(db.String(50), default=import_dubai_time())  # Timestamp when added

    def __init__(self, instrument, min_quantity, max_quantity, status='active'):
        self.instrument = instrument
        self.min_quantity = min_quantity
        self.max_quantity = max_quantity
        self.status = status  # Default to active

# Order Details Model
class OrderPlaceDetails(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, nullable=False)
    symbol = db.Column(db.String(50), nullable=False)
    action = db.Column(db.String(50), nullable=False)
    ordertype = db.Column(db.String(50), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    limitprice = db.Column(db.String(50), nullable=True)
    timeinForce = db.Column(db.String(50), nullable=True, default=None)
    gtddatetime = db.Column(db.String(50), nullable=True, default=None)
    orderref = db.Column(db.String(50), nullable=False)
    order_time = db.Column(db.String(50), default=import_dubai_time())

# Access Log Model
class AccessLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    ip_address = db.Column(db.String(50), nullable=False)
    timestamp = db.Column(db.String(50), default=import_dubai_time())

    def __init__(self, ip_address):
        self.ip_address = ip_address


# Permission Model
class Permission(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    view_only = db.Column(db.Boolean, default=False)  # View-only access
    full_access = db.Column(db.Boolean, default=False)  # Full access

# Restart Log Model
class RestartLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    ip_address = db.Column(db.String(50), nullable=False)
    user_name = db.Column(db.String(100), nullable=False)
    restart_type = db.Column(db.String(100),  nullable=False)
    timestamp = db.Column(db.String(100), nullable=False)



# Error log
class errorLog(db.Model):
    # __tablename__ = 'error_log'
    id = db.Column(db.Integer, primary_key=True)
    current_datetime = db.Column(db.String(50), nullable=False)
    error_code = db.Column(db.String(50), nullable=False)
    massage = db.Column(db.String(500), nullable=False)


# Order id table
class OrderId(db.Model):
   id = db.Column(db.Integer, primary_key=True)
   client_id = db.Column(db.Integer, nullable=False)
   order_id = db.Column(db.Integer, nullable=False)




## Order Draft table 
class SavedOrder(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    action = db.Column(db.String(10) , nullable=True)
    symbolname = db.Column(db.String(10) , nullable=True)
    expirymonth = db.Column(db.String(10) ,nullable=True)
    qty = db.Column(db.Integer , nullable=True)
    order_type = db.Column(db.String(20) , nullable=True)
    enter_price = db.Column(db.String(20) , nullable=True)
    stop_limit_price = db.Column(db.String(20) , nullable=True)
    take_profit = db.Column(db.String(20) , nullable=True)
    stop_loss = db.Column(db.String(20) , nullable=True)
    time_in_force = db.Column(db.String(20) , nullable = True)
    gtd_datetime = db.Column(db.String(40), nullable=True)
    save_order_time = db.Column(db.String(50), nullable = True)
    save_active_order = db.Column(db.Boolean, default=False)
    order_place_delete_time = db.Column(db.String(50), nullable=True)


# order Details table
class orderDetails(db.Model):
    __tablename__ = 'order_placed_details'
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, nullable=False)
    perm_id = db.Column(db.Integer, nullable=True)
    symbol = db.Column(db.String(50), nullable=False)
    action = db.Column(db.String(50), nullable=False)
    ordertype = db.Column(db.String(50), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    limitprice = db.Column(db.String(50), nullable=True)
    timeinForce = db.Column(db.String(50), nullable=True, default=None)
    gtddatetime = db.Column(db.String(50), nullable=True, default=None)
    orderref = db.Column(db.String(50), nullable=False)
    order_time = db.Column(db.String(50), nullable=True)
    ibker_submit_status = db.Column(db.String(50), nullable=True)
    executed_id = db.Column(db.String(50), nullable=True)
    executed_price = db.Column(db.String(50), nullable=True)
    executed_order_time = db.Column(db.String(50), nullable=True)  # This is the column you're inserting into
    executed_order_reference = db.Column(db.String(50), nullable=True)
    executed_order_status = db.Column(db.String(50), nullable=False)
    commission =  db.Column(db.Numeric, nullable=True)



## Client wise position table
class clientWisePosition(db.Model):
    __tablename__ = 'client_wise_position'
    id = db.Column(db.Integer, primary_key=True)
    last_trade_time = db.Column(db.String(50) , nullable = False)
    symbol = db.Column(db.String(50), nullable=False)
    action = db.Column(db.String(50), nullable=False)
    qty = db.Column(db.Integer , nullable = False)
    order_ref = db.Column(db.String(50), nullable=False)
    # __table_args__ = (
    # UniqueConstraint('symbol', 'order_ref', 'last_trade_time', name='uix_symbol_order_time'),)

class ProcessedExecution(db.Model):
    __tablename__ = 'processed_executions'
    id = db.Column(db.Integer, primary_key=True)
    exec_id = db.Column(db.String(100), unique=True)



## Error table for historical and ltp code
class errorLogHistorical(db.Model):
    # __tablename__ = 'error_log'
    id = db.Column(db.Integer, primary_key=True)
    current_datetime = db.Column(db.String(50), nullable=False)
    error_code = db.Column(db.String(50), nullable=False)
    massage = db.Column(db.String(500), nullable=False)

class errorLogLtp(db.Model):
    # __tablename__ = 'error_log'
    id = db.Column(db.Integer, primary_key=True)
    current_datetime = db.Column(db.String(50), nullable=False)
    error_code = db.Column(db.String(50), nullable=False)
    massage = db.Column(db.String(500), nullable=False)


# New Account Controller Model for new user registration
class new_account_controller(db.Model):
    __tablename__ = 'new_account_controller'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    email = db.Column(db.String(100), nullable=False)
    mobile = db.Column(db.String(15), nullable=True)
    trading_account_name = db.Column(db.String(50), nullable=False)
    username = db.Column(db.String(50), nullable=False) 
    password = db.Column(db.String(1000), nullable=False)

    def set_password(self, password):
        """Hash the password before saving it."""
        self.password = generate_password_hash(password)

    def check_password(self, password):
        """Check if the given password matches the stored hashed password."""
        return check_password_hash(self.password, password)


# Contract details table
class ContractDetails(db.Model):
    __tablename__ = 'contract_details'
    id = db.Column(db.Integer, primary_key=True)
    symbol = db.Column(db.String(50), nullable=False)
    sec_type = db.Column(db.String(50), nullable=False)
    exchange = db.Column(db.String(50), nullable=False)
    currency = db.Column(db.String(50), nullable=False)
    notice_day = db.Column(db.String(50), nullable=False)
    next_notice_day = db.Column(db.String(50), nullable=True)  # Optional field for next notice day
    expiry = db.Column(db.String(50), nullable=False)
    expiry_day_historical_ltp = db.Column(db.String(50), nullable=True)  # Optional field for expiry day for historical LTP
    ContractDetails = db.Column(db.String(5000), nullable=True)  # Optional field for additional contract details
    contract_multiplier = db.Column(db.Numeric, nullable=True)


# Gunicorn Log Model
class GunicornLog(db.Model):
    __tablename__ = 'gunicorn_logs'
    id = db.Column(db.Integer, primary_key=True)
    log_time = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    log_level = db.Column(db.Text, nullable=True)
    message = db.Column(db.Text, nullable=True)



# order alert details table
class OrderAlert(db.Model):
    __tablename__ = 'order_alert'
    id = db.Column(db.Integer, primary_key=True)
    user_name = db.Column(db.String(50), nullable=True)
    time = db.Column(db.TIMESTAMP(timezone=True), nullable=True, unique=False)
    symbol = db.Column(db.String(50), nullable=True)
    expiry = db.Column(db.String(50), nullable=True)
    condition = db.Column(db.String(50), nullable=True)
    alert_price = db.Column(db.String(50), nullable=True)
    current_price = db.Column(db.String(50), nullable=True)
    Expiration = db.Column(db.String(50), nullable=True) 
    cancel_alert = db.Column(db.String(50), nullable=True)
    status = db.Column(db.String(50), nullable=True)  
    cancel_alert = db.Column(db.Boolean, default=True)  




# For Volume Distribution chart
class UserSessionVolumeDistribution(db.Model):
    __tablename__ = 'user_session_volume_distribution'
    id = db.Column(db.Integer, primary_key=True)
    user = db.Column(db.String(15), nullable=False)
    date_utc = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    session_country = db.Column(db.String(15))







class LoginLog(db.Model):
    __tablename__ = "user_mgmt_login_log"

    id = db.Column(db.Integer, primary_key=True)
    ip_address = db.Column(db.String(50), nullable=False)
    user_name = db.Column(db.String(100), nullable=False)
    login_type = db.Column(db.String(50), nullable=False, default='User Login')
    timestamp_utc = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)




class PriceModificationLog(db.Model):
    __tablename__ = "price_modification_log"

    id = Column(Integer, primary_key=True)
    user_name = db.Column(db.String(100), nullable=False)
    order_id = db.Column(db.Numeric, nullable=True)
    symbol = Column(String, nullable=False)
    action = Column(String, nullable=False)
    qty = db.Column(db.Numeric, nullable=True)
    order_ref = Column(String, nullable=False)
    last_price = Column(String, nullable=False) 
    modification_time_utc = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    new_update_price = Column(String, nullable=False) 




class OpenPositionDetails(db.Model):
    __tablename__ = "open_position_details"

    id = Column(Integer, primary_key=True)
    symbol = db.Column(db.String(100), nullable=False)
    action = db.Column(db.String(100), nullable=True)
    ordertype = db.Column(db.String(100), nullable=False)
    qty = db.Column(db.Numeric, nullable=True)
    executed_price =db.Column(db.Numeric, nullable=True) 
    order_ref = Column(String, nullable=False)
    executed_order_time = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    commission = db.Column(db.Numeric, nullable=True) 


# PORTFOLIO ANALYTICS TABLES------------------------------------------------------------------------------------
class PortFolio_analytics_pnl(db.Model):
    __tablename__ = 'portfolio_analytics_pnl'
    id = db.Column(db.Integer, primary_key=True)
    date_utc = db.Column(db.Date, nullable=False , unique=True)
    daily_pnl = db.Column(db.Numeric, nullable=False)
    commissions = db.Column(db.Numeric, nullable=True)
    interest_accrued = db.Column(db.Numeric, nullable=True)
    other_fees_data_charge = db.Column(db.Numeric, nullable=True)
    net_pnl = db.Column(db.Numeric, nullable=True)
    starting_cash = db.Column(db.Numeric, nullable=True)
    risk_free_interest = db.Column(db.Numeric, nullable=True)
    


class PortfolioAnalyticsBase(db.Model):
    __abstract__ = True  # tells SQLAlchemy not to create a table for this class

    id = Column(Integer, primary_key=True, autoincrement=True)
    date_utc = db.Column(db.Date, nullable=False , unique=True)
    daily_pnl = db.Column(db.Numeric, nullable=False)
    commissions = db.Column(db.Numeric, nullable=True)
    interest_accrued = db.Column(db.Numeric, nullable=True)
    other_fees_data_charge = db.Column(db.Numeric, nullable=True)
    net_pnl = db.Column(db.Numeric, nullable=True)
    starting_cash = db.Column(db.Numeric, nullable=True)
    risk_free_interest = db.Column(db.Numeric, nullable=True)
   


# Subclasses (only need to specify table name if you want custom names)
class PortfolioAnalyticsZNVolumeSpike(PortfolioAnalyticsBase):
    __tablename__ = 'portfolio_analytics_ZN_Volume_Spike_60'


class PortfolioAnalyticsZNMomentum(PortfolioAnalyticsBase):
    __tablename__ = 'portfolio_analytics_ZN_Momentum_5'


class PortfolioAnalyticsMacro(PortfolioAnalyticsBase):
    __tablename__ = 'portfolio_analytics_macro'


class PortfolioAnalyticsZNTrend60(PortfolioAnalyticsBase):
    __tablename__ = 'portfolio_analytics_ZN_Trend_60'


class PortfolioAnalyticsZNChop30(PortfolioAnalyticsBase):
    __tablename__ = 'portfolio_analytics_ZN_Chop_30'



class AlgoZnChop30EventLog(db.Model):
    __tablename__ = "algo_zn_chop_30_event_log"
    id = Column(Integer, primary_key=True, autoincrement=True)
    log_time = Column(DateTime, default=lambda: datetime.now(datetime.utcnow))
    log_level = Column(String(20), nullable=False)
    message = Column(String(2000), nullable=False)

class AlgoZnMomentum5EventLog(db.Model):
    __tablename__ = "algo_zn_momentum_5_event_log"
    id = Column(Integer, primary_key=True, autoincrement=True)
    log_time = Column(DateTime, default=lambda: datetime.now(datetime.utcnow))
    log_level = Column(String(20), nullable=False)
    message = Column(String(2000), nullable=False)

class AlgoZnVolumeSpike60EventLog(db.Model):
    __tablename__ = "algo_zn_volume_spike_60_event_log"
    id = Column(Integer, primary_key=True, autoincrement=True)
    log_time = Column(DateTime, default=lambda: datetime.now(datetime.utcnow))
    log_level = Column(String(20), nullable=False)
    message = Column(String(2000), nullable=False)

# ----------------------------------------------------------------------

# MARKET DATA TABLES---------------------------------------------------


# 📊 Enhanced Abstract Table for 5s Real-Time Bars
class MarketData5s(db.Model):
    __abstract__ = True
    id = db.Column(db.Integer, primary_key=True)
    time_utc = Column(DateTime(timezone=True), unique=True, nullable=False)
    open_price = db.Column(db.Numeric, nullable=False)
    high_price = db.Column(db.Numeric, nullable=False)
    low_price = db.Column(db.Numeric, nullable=False)
    close_price = db.Column(db.Numeric, nullable=False)
    volume = db.Column(db.Numeric, nullable=False)  # Decimal for futures
    wap = db.Column(db.Numeric, nullable=False)
    count = db.Column(db.Integer, nullable=False)


class MarketDataZB5s(MarketData5s):
    __tablename__ = "market_data_zb_5sec"

class MarketDataZN5s(MarketData5s):
    __tablename__ = "market_data_zn_5sec"

class MarketDataZF5s(MarketData5s):
    __tablename__ = "market_data_zf_5sec"

class MarketDataZT5s(MarketData5s):
    __tablename__ = "market_data_zt_5sec"



# 📊 Abstract Base Table
class MarketData(db.Model):
    __abstract__ = True
    id = db.Column(db.Integer, primary_key=True)
    time_utc = Column(DateTime(timezone=True), unique=True, nullable=False)
    open_price = db.Column(db.Numeric, nullable=False)
    high_price = db.Column(db.Numeric, nullable=False)
    low_price = db.Column(db.Numeric, nullable=False)
    close_price = db.Column(db.Numeric, nullable=False)
    volume = db.Column(db.Integer, nullable=False)

# ZB (30-year bonds)
class MarketDataZB30sec(MarketData):
    __tablename__ = "market_data_zb_30sec"


class MarketDataZB1m(MarketData):
    __tablename__ = "market_data_zb_1min"

class MarketDataZB5m(MarketData):
    __tablename__ = "market_data_zb_5min"

class MarketDataZB15m(MarketData):
    __tablename__ = "market_data_zb_15min"

class MarketDataZB30m(MarketData):
    __tablename__ = "market_data_zb_30min"

class MarketDataZB60m(MarketData):
    __tablename__ = "market_data_zb_60min"

class MarketDataZB1d(MarketData):
    __tablename__ = "market_data_zb_1day"


# ZN (10-year notes)
class MarketDataZN30sec(MarketData):
    __tablename__ = "market_data_zn_30sec"

class MarketDataZN1m(MarketData):
    __tablename__ = "market_data_zn_1min"

class MarketDataZN5m(MarketData):
    __tablename__ = "market_data_zn_5min"

class MarketDataZN15m(MarketData):
    __tablename__ = "market_data_zn_15min"

class MarketDataZN30m(MarketData):
    __tablename__ = "market_data_zn_30min"

class MarketDataZN60m(MarketData):
    __tablename__ = "market_data_zn_60min"

class MarketDataZN1d(MarketData):
    __tablename__ = "market_data_zn_1day"

# ZF (5-year notes)
class MarketDataZF30sec(MarketData):
    __tablename__ = "market_data_zf_30sec"

class MarketDataZF1m(MarketData):
    __tablename__ = "market_data_zf_1min"

class MarketDataZF5m(MarketData):
    __tablename__ = "market_data_zf_5min"

class MarketDataZF15m(MarketData):
    __tablename__ = "market_data_zf_15min"

class MarketDataZF30m(MarketData):
    __tablename__ = "market_data_zf_30min"

class MarketDataZF60m(MarketData):
    __tablename__ = "market_data_zf_60min"

class MarketDataZF1d(MarketData):
    __tablename__ = "market_data_zf_1day"

# ZT (2-year notes)
class MarketDataZT30sec(MarketData):
    __tablename__ = "market_data_zt_30sec"

class MarketDataZT1m(MarketData):
    __tablename__ = "market_data_zt_1min"

class MarketDataZT5m(MarketData):
    __tablename__ = "market_data_zt_5min"

class MarketDataZT15m(MarketData):
    __tablename__ = "market_data_zt_15min"

class MarketDataZT30m(MarketData):
    __tablename__ = "market_data_zt_30min"

class MarketDataZT60m(MarketData):
    __tablename__ = "market_data_zt_60min"

class MarketDataZT1d(MarketData):
    __tablename__ = "market_data_zt_1day"

# For live Ltp data
class LiveMarketData(db.Model):
    __tablename__ = 'live_market_data'
    id = db.Column(db.Integer, primary_key=True)
    symbol = db.Column(db.String(10), nullable=False, unique=True)
    midpoint_price = db.Column(db.Float, nullable=False)  # Using same column name for compatibility



#Save live BID and ASK Price 
class LiveBidAskData(db.Model):
    __tablename__ = 'live_bid_ask_data'
    id = db.Column(db.Integer, primary_key=True)
    symbol = db.Column(db.String(10), nullable=False, unique=True)
    bid_price = db.Column(db.String(10), nullable=False)  
    ask_price = db.Column(db.String(10), nullable=False)
    datetime_utc = db.Column(db.TIMESTAMP(timezone=True), nullable=True, unique=False)
    notice_day = db.Column(db.String(50), nullable=True)


# For market Depth 
class MarketDepthLevel(db.Model):
    __tablename__ = 'market_depth_levels'

    id = db.Column(db.Integer, primary_key=True)
    symbol = db.Column(db.String(10), nullable=False)
    position = db.Column(db.Integer, nullable=False)
    side = db.Column(db.String(5), nullable=False)  # 'Bid' or 'Ask'
    price = db.Column(db.String(15), nullable=False)
    size = db.Column(db.Numeric(precision=12, scale=2), nullable=False)
    timestamp = db.Column(db.TIMESTAMP(timezone=True), nullable=False)

    __table_args__ = (
        db.UniqueConstraint('symbol', 'position', 'side', name='unique_depth_level'),
    )

# ----------------------------------------------------------------------

# ALGO TABLES-----------------------------------------------------------

#Algo Strategy Model
class Strategy(db.Model):
    __tablename__ = 'algo_sessions'
    __table_args__ = {'extend_existing': True}
    id = Column(Integer, primary_key=True)
    strategy_id = Column(Integer, nullable=True)
    strategy_name = Column(String(50), nullable=False)
    instrument = Column(String(50), nullable=False)
    execution_setting = Column(String(50), nullable=False)
    quantity = Column(Integer, nullable=False)  # New Quantity Column
    long_slippage = Column(Integer, nullable=False)
    short_slippage = Column(Integer, nullable=False)
    status = Column(Boolean, default=False)  # This flag marks the strategy as deleted
    start_time_utc = Column(DateTime, nullable=False) 
    user = Column(String(50), nullable=True)
    backend_status = Column(Boolean, default=False)


class StrategyActionLog(db.Model):
    __tablename__ = "algo_action_log"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False)
    username = Column(String, nullable=False)
    strategy_id = Column(Integer, nullable=False)
    strategy_name = Column(String, nullable=False)
    instrument = Column(String(50), nullable=True)
    execution_setting = Column(String(50), nullable=True)
    quantity = Column(Integer, nullable=True)  # New Quantity Column
    long_slippage = Column(Integer, nullable=True)
    short_slippage = Column(Integer, nullable=True)
    action = Column(String, nullable=False)  # 'start' or 'stop'
    timestamp_utc = db.Column(db.DateTime, nullable=True, default=datetime.utcnow)



class AlgoSignalStatus(db.Model):
    __tablename__ = 'algo_signal_status'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    strategy_name = Column(String, nullable=False, unique=True)   # one row per strategy
    direction = Column(String, nullable=False)                   # "BUY" / "SELL"
    entry_time_utc = Column(DateTime(timezone=True), nullable=True, index=True)
    entry_price = Column(String(50), nullable=True)  

    __table_args__ = (
        UniqueConstraint("strategy_name", name="uq_algo_signal_strategy"),
    )


class ZN_Momentum_Algo_Signal_Log(db.Model):
    __tablename__ = 'algo_zn_momentum_5_signal'

    id = Column(Integer, primary_key=True)
    utc_time = Column(DateTime(timezone=True), unique=True, index=True, nullable=False)
    ist_time = Column(DateTime(timezone=True), unique=True, index=True, nullable=False)
    open_price = Column(Float, nullable=False)
    high_price = Column(Float, nullable=False)
    low_price = Column(Float, nullable=False)
    close_price = Column(Float, nullable=False)
    close_prev_5_bar = Column(Float, nullable=False)
    close_lessthan_prev_5_bar = Column(Boolean, nullable=False)
    below_count = Column(Integer, nullable=False)
    prev_high = Column(Float, nullable=False)
    close_greaterthan_prev_high = Column(Boolean, nullable=False)
    signal = Column(String, nullable=False)
    signal_reason = Column(String, nullable=True)
    position_value = Column(Integer, nullable=False, default=0)
    entry_time_utc = Column(DateTime(timezone=True), nullable=True)
    entry_price = Column(Float, nullable=True)
    


class ZN_Chop_30_Algo_Signal_Log(db.Model):
    __tablename__ = 'algo_zn_chop_30_signal'

    id = Column(Integer, primary_key=True)
    utc_time = Column(DateTime(timezone=True), unique=True, index=True, nullable=False)
    ist_time = Column(DateTime(timezone=True), unique=True, index=True, nullable=False)
    open_price = Column(Float, nullable=False)
    high_price = Column(Float, nullable=False)
    low_price = Column(Float, nullable=False)
    close_price = Column(Float, nullable=False)
    h1 = Column(Float, nullable=False)
    l1 = Column(Float, nullable=False)
    difference = Column(Float, nullable=False)
    span = Column(Float, nullable=False)
    ema34 = Column(Float, nullable=False)
    ema34_prev = Column(Float, nullable=False)
    hlc3 = Column(Float, nullable=False)
    emaAngle = Column(Float, nullable=False)
    countR = Column(Float, nullable=False)
    countG = Column(Float, nullable=False)
    bull_breakout = Column(Boolean, nullable=False)
    bear_breakout = Column(Boolean, nullable=False)
    atr = Column(Float, nullable=False)
    atr_profit_target = Column(Float, nullable=False)
    atr_loss_target = Column(Float, nullable=False)
    signal = Column(String, nullable=False)
    signal_reason = Column(String, nullable=True)
    position_value = Column(Integer, nullable=False, default=0)
    entry_time_utc = Column(DateTime(timezone=True), nullable=True)
    entry_price = Column(Float, nullable=True)



class ZN_Volume_Spike_60_Algo_Signal_log(db.Model):
    __tablename__ = "algo_zn_volume_spike_60_signal"

    id = Column(Integer, primary_key=True)
    utc_time = Column(DateTime(timezone=True), unique=True, index=True, nullable=False)
    ist_time = Column(DateTime(timezone=True), unique=True, index=True, nullable=False)


    open_price = Column(Float, nullable=False)
    high_price = Column(Float, nullable=False)
    low_price = Column(Float, nullable=False)
    close_price = Column(Float, nullable=False)
    volume = Column(Integer, nullable=False)

    volume_MA = Column(Float, nullable=False)
    spike = Column(Boolean, nullable=False)

    reversalLong = Column(Boolean, nullable=False)
    reversalShort = Column(Boolean, nullable=False)

    inTime = Column(Boolean, nullable=False)

    atr = Column(Float, nullable=True)
    atr_profit_target = Column(Float, nullable=True)
    atr_loss_target = Column(Float, nullable=True)

    bull_breakout = Column(Boolean, nullable=False)
    bear_breakout = Column(Boolean, nullable=False)

    signal = Column(String, nullable=True)
    signal_reason = Column(String, nullable=True)
    position_value = Column(Integer, nullable=False, default=0)
    entry_time_utc = Column(DateTime(timezone=True), nullable=True)
    entry_price = Column(Float, nullable=True)



class ZN_Trend_60_Algo_Signal_log(db.Model):
    __tablename__ = "algo_zn_trend_60_signal"

    id = Column(Integer, primary_key=True)
    utc_time = Column(DateTime(timezone=True), unique=True, index=True, nullable=False)
    ist_time = Column(DateTime(timezone=True), unique=True, index=True, nullable=False)

    open_price = Column(Float, nullable=False)
    high_price = Column(Float, nullable=False)
    low_price = Column(Float, nullable=False)
    close_price = Column(Float, nullable=False)
    previous_close = Column(Float, nullable=False)

    upCount = Column(Float, nullable=False)
    downCount = Column(Float, nullable=False)
    upProb = Column(Float, nullable=False)
    downProb = Column(Float, nullable=False)

    upScenario = Column(Boolean, nullable=False)
    downScenario = Column(Boolean, nullable=False)
    inTime = Column(Boolean, nullable=False)

    atr = Column(Float, nullable=True)
    atr_profit_target = Column(Float, nullable=True)
    atr_loss_target = Column(Float, nullable=True)

    bull_breakout = Column(Boolean, nullable=False)
    bear_breakout = Column(Boolean, nullable=False)

    signal = Column(String, nullable=True)
    signal_reason = Column(String, nullable=True)


    position_value = Column(Integer, nullable=False, default=0)
    entry_time_utc = Column(DateTime(timezone=True), nullable=True)
    entry_price = Column(Float, nullable=True)


class AlgoLog(db.Model):
    __tablename__ = "algo_ibkr_connection_log"
    id = Column(Integer, primary_key=True, autoincrement=True)
    log_time = Column(DateTime, default=lambda: datetime.now(datetime.utcnow))
    log_level = Column(String(20), nullable=False)
    message = Column(String, nullable=False) 


class LivePnlData(db.Model):
    __tablename__ = "live_pnl_data"
    id = Column(Integer, primary_key=True, autoincrement=True)
    dailyPnL = db.Column(db.Numeric, nullable=True)
    unrealizedPnL= db.Column(db.Numeric, nullable=True)
    realizedPnL = db.Column(db.Numeric, nullable=True)



