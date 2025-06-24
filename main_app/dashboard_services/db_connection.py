# main_app/dashboard_services/db_connection.py
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker, scoped_session
import os
from dotenv import load_dotenv
from contextlib import contextmanager


load_dotenv()

Base = declarative_base()
engine = None
SessionFactory = None

def get_engine_and_session():
    global engine, SessionFactory
    if engine is None:
        db_ip = os.getenv('db_ip')
        db_username = os.getenv('db_username')
        db_password = os.getenv('db_password')
        db_name = os.getenv('db_name')

        DATABASE_URI = f'postgresql://{db_username}:{db_password}@{db_ip}/{db_name}'
        engine = create_engine(DATABASE_URI)
        SessionFactory = scoped_session(sessionmaker(bind=engine))

    return engine, SessionFactory

@contextmanager
def get_db_session():
    _, SessionFactory = get_engine_and_session()
    session = SessionFactory()
    try:
        yield session
        session.commit()
    except:
        session.rollback()
        raise
    finally:
        session.close()