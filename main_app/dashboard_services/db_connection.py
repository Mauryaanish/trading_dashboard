# main_app/dashboard_services/db_connection.py
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker, scoped_session
import os
from dotenv import load_dotenv

load_dotenv()

def get_engine_and_session():
    # Load environment variables
    db_ip = os.getenv('db_ip')
    db_username = os.getenv('db_username')
    db_password = os.getenv('db_password')
    db_name = os.getenv('db_name')

    # Create connection URI
    DATABASE_URI = f'postgresql://{db_username}:{db_password}@{db_ip}/{db_name}'

    # Create engine and session
    engine = create_engine(DATABASE_URI)
    SessionFactory = sessionmaker(bind=engine)
    Session = scoped_session(SessionFactory)

    return engine, Session

# Declare Base outside the function so models can import and use it
Base = declarative_base()
