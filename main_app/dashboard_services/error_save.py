## error_save.py
import os
from sqlalchemy.exc import SQLAlchemyError
from main_app.models.database_table_models import *
from main_app.dashboard_services.db_connection import *

#from flask import current_app as app

def error_log_save(current_datetime, error_code, massage):
    from application import app  # Import the Flask app instance
    try:
        with app.app_context():  # Create an application context
            # Check if the record with the same error_code and massage already exists
            existing_error = errorLog.query.filter(
                errorLog.error_code == error_code,
                errorLog.massage == massage
            ).first()

            if existing_error:
                # If record exists, update the current_datetime
                existing_error.current_datetime = current_datetime
            else:
                # If no record exists, insert the new error log
                error_log = errorLog(
                    current_datetime=current_datetime,
                    error_code=error_code,
                    massage=massage
                )
                db.session.add(error_log)
            
            db.session.commit()  # Commit the changes

    except SQLAlchemyError as e:
        
        print(f"{current_datetime} | Error in error log py file: {e}")
        db.session.rollback()  # Rollback the transaction on error


## For historical and ltp error log save funcation

def error_log_save_hist_ltp(current_datetime, error_code, massage , py_file):
    # import data base connection
    engine, Session = get_engine_and_session()
    try:
        session= Session()
        if py_file == "Ltp_error":
            table_name = errorLogLtp
        elif py_file == 'Historical_error':
            table_name = errorLogHistorical
            
        error_log = table_name(
            current_datetime=current_datetime,
            error_code=error_code,
            massage=massage
        )
        session.add(error_log)
        
        session.commit()  # Commit the changes

    except SQLAlchemyError as e:
        print(f"{current_datetime} | Error: {e}")
        session.rollback()  # Rollback the transaction on error