import os
from sqlalchemy import create_engine, Column, Integer
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.exc import SQLAlchemyError

# Database credentials
db_ip = '40.172.109.175'
db_username = 'postgres'
db_password = 'FiTrading!123'
db_name = 'paper_fi_trading'

# Set up the database connection string
DATABASE_URL = f'postgresql+psycopg2://{db_username}:{db_password}@{db_ip}/{db_name}'

# Create the SQLAlchemy engine
engine = create_engine(DATABASE_URL)

# Base class for the models
Base = declarative_base()

# Define the OrderId model
class OrderId(Base):
    __tablename__ = 'orderId'
    id = Column(Integer, primary_key=True, autoincrement=True)
    client_id = Column(Integer, nullable=False)
    order_id = Column(Integer, nullable=False)

# Create a session
Session = sessionmaker(bind=engine)
session = Session()

def get_next_order_id(client_id):
    try:
        # Query to find the client's order_id
        order_entry = session.query(OrderId).filter_by(client_id=client_id).first()
        
        if order_entry:
            # Increment the order_id
            new_order_id = order_entry.order_id + 1
            order_entry.order_id = new_order_id  # Update in DB
        else:
            # If no entry exists, create a new one starting from 1
            new_order_id = 1
            order_entry = OrderId(client_id=client_id, order_id=new_order_id)
            session.add(order_entry)

        # Commit the change to the database
        session.commit()

        # Construct the order ID as a concatenated string
        order_id_str = str(client_id) + str(new_order_id)
        new_order_id = int(order_id_str)
        print(f"New Order ID: {new_order_id}")  # Debugging output
        return new_order_id
    except SQLAlchemyError as e:
        print(f'Error: {e}')
        session.rollback()
        return None

# Example usage
if __name__ == "__main__":
    client_id = 123  # Example client_id, replace with your desired value
    new_order_id = get_next_order_id(client_id)
    print(f"Generated Order ID: {new_order_id}")
