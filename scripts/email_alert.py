# scripts\email_alert.py

import os
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import time
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from datetime import datetime, timezone
from main_app.dashboard_services.instruement_price_converter import *
from main_app.dashboard_services.db_connection import *
from main_app.models.database_table_models import *
from dotenv import load_dotenv
import smtplib
from email.message import EmailMessage
import operator

load_dotenv()

# Import database connection
engine, Session = get_engine_and_session()
session = Session()


def send_email_alert(to_email, subject, body):
    try:
        msg = EmailMessage()
        msg['Subject'] = subject
        msg['From'] = 'Alert Ksons Global <Alert@ksonsglobal.com>'
        msg['To'] = ', '.join(to_email)  # Support multiple recipients
        msg.set_content(body)

        # SMTP configuration
        smtp_server = "smtp.gmail.com"
        smtp_port = 587
        smtp_username = "fitrading.alert@gmail.com"
        smtp_password = "orhz eymr cdzj xpog"  # App password

        # Establish secure connection with server and send email
        with smtplib.SMTP(smtp_server, smtp_port) as server:
            server.starttls()  # Secure the connection
            server.login(smtp_username, smtp_password)
            server.send_message(msg)

        print(f'Alert email sent to {to_email}')
    except Exception as e:
        current_datetime = import_dubai_time()
        print(f'{current_datetime} | Error sending email: {e}')


def fetch_price_sent_alert(symbol, price):
    try:
        active_alerts = (
            session.query(OrderAlert)
            .filter_by(status='Active', symbol=symbol)
            .order_by(OrderAlert.id.desc())
            .all()
        )

        if active_alerts:
            print(f'Found {len(active_alerts)} active alerts for symbol: {symbol}')
            for alert in active_alerts:
                alert_price = handle_to_decimal(alert.alert_price)
                condition = alert.condition

                # Determine comparison function based on condition
                if condition == 'cross_up':
                    condition_fn = operator.gt
                    condition_symbol = 'above'
                    # print('Checking cross_up condition: current price > alert price')
                elif condition == 'cross_down':
                    condition_fn = operator.lt
                    condition_symbol = 'below'
                    # print('Checking cross_down condition: current price < alert price')
                else:
                    print(f'Unknown condition "{condition}" in alert ID {alert.id}')
                    continue

                print(f"Evaluating condition: current price = {price}, alert price = {alert_price}")

                if condition_fn(float(price), float(alert_price)):
                    send_email_alert(
                        to_email=['anishmaurya709@gmail.com', 'abhisar@ksonsglobal.com' , 'e.anand@kunvarji.com','anish.maurya@techaxion.com'],
                        subject=f'Alert - {alert.symbol} price crossed {condition_symbol} {decimal_to_handle(alert_price)}.',
                        body=f'Alert - {alert.symbol} price crossed {condition_symbol} {decimal_to_handle(alert_price)}.'
                    )

                    print(f'✅ Email sent | current price: {decimal_to_handle(price)} | alert price: {decimal_to_handle(alert_price)} | condition: {condition}')
                    alert.status = 'Inactive'
                    session.commit()
                else:
                    print(f'⚠️ Alert is active but price condition not met | current price: {decimal_to_handle(price)} | alert price: {decimal_to_handle(alert_price)} | condition: {condition}')
        else:
            print(f'No active alerts found for symbol: {symbol}')

    except Exception as e:
        current_datetime = import_dubai_time()
        print(f'❌ {current_datetime} |  Exception occurred: {e}')
        session.rollback()
    finally:
        session.close()
    return None
