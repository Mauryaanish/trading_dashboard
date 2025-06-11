from sqlalchemy import create_engine, func
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, UniqueConstraint
from sqlalchemy.orm import sessionmaker, scoped_session
from sqlalchemy import or_
from sqlalchemy import case
from sqlalchemy.orm import declarative_base
import os
from dotenv import load_dotenv

from sqlalchemy import create_engine, func, case
from sqlalchemy import Column, Integer, String
from sqlalchemy.orm import sessionmaker, scoped_session
from sqlalchemy.orm import declarative_base
import os
from dotenv import load_dotenv

# Retrieve the environment variables
def load_env():
    load_dotenv()
    ip = os.getenv('ip')
    db_username = os.getenv('db_username')
    db_password = os.getenv('db_password')
    db_name = os.getenv('db_name')
    port = int(os.getenv('port'))
    client_id = int(os.getenv('client_id'))

    # Use the components to build the URI
    print(port, type(port))
    print(client_id, type(client_id))
    return ip, db_username, db_password, db_name, port, client_id

ip, db_username, db_password, db_name, port, client_id = load_env()
DATABASE_URI = f'postgresql://{db_username}:{db_password}@{ip}/{db_name}'

# Create the database engine
engine = create_engine(DATABASE_URI)

# Create a base class for declarative models
Base = declarative_base()

# Create a sessionmaker to interact with the database
Session = scoped_session(sessionmaker(bind=engine))

# Create a session
session = Session()

# Define the orderDetails class for your model (similar to your existing code)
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

Base.metadata.create_all(engine)

# Step 1: Get all distinct executed_order_reference values
distinct_references = session.query(orderDetails.executed_order_reference).distinct().all()

# Convert the result from list of tuples to a simple list
order_references = [ref[0] for ref in distinct_references]
print('order_references:', order_references)

# Step 2: Query to group by executed_order_reference, symbol, and action (BUY/SELL) with the additional filter for 'Completed Order'
grouped_positions = session.query(
    orderDetails.executed_order_reference,
    orderDetails.symbol,  # Include symbol in the grouping
    # Group BUY and BOT together, and SELL and SLD together using SQLAlchemy's case
    case(
        (orderDetails.action.in_(['BUY', 'BOT']), 'BUY'),
        (orderDetails.action.in_(['SELL', 'SLD']), 'SELL'),
        else_=orderDetails.action
    ).label('action_grouped'),
    func.sum(orderDetails.quantity).label('total_quantity')
).filter(
    orderDetails.executed_order_reference.in_(order_references),
    orderDetails.executed_order_status == 'Completed Order'  # Added filter for completed orders
).group_by(
    orderDetails.executed_order_reference, orderDetails.symbol, 'action_grouped'
).all()

# Debugging: Check if the query is working correctly
for group in grouped_positions:
    print(f"Group Data: Order Ref: {group.executed_order_reference}, Symbol: {group.symbol}, Action: {group.action_grouped}, Total Quantity: {group.total_quantity}")

# Calculate net position (buy - sell) and determine the available positions
order_positions = {}

for group in grouped_positions:
    order_ref = group.executed_order_reference
    symbol = group.symbol
    action = group.action_grouped
    total_quantity = group.total_quantity

    # Initialize the order reference and symbol in the dictionary if it's not already present
    if order_ref not in order_positions:
        order_positions[order_ref] = {}
    
    if symbol not in order_positions[order_ref]:
        order_positions[order_ref][symbol] = {'BUY': 0, 'SELL': 0}

    # Add quantity based on the action
    if action == 'BUY':
        order_positions[order_ref][symbol]['BUY'] += total_quantity
    elif action == 'SELL':
        order_positions[order_ref][symbol]['SELL'] += total_quantity

# Calculate the available positions by subtracting buy and sell quantities
for order_ref, symbols in order_positions.items():
    for symbol, positions in symbols.items():
        available_position = positions['BUY'] - positions['SELL']
        print(f"Executed Order Reference: {order_ref}, Symbol: {symbol}, Available Position: {available_position} (BUY: {positions['BUY']}, SELL: {positions['SELL']})")
