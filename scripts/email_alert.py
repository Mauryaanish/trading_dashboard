import os
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import time

from sqlalchemy.exc import OperationalError, SQLAlchemyError
from datetime import datetime, timezone
import os
from main_app.dashboard_services.instruement_price_converter import *
from main_app.dashboard_services.db_connection import *
from main_app.models.database_table_models import *
from dotenv import load_dotenv
import smtplib
from email.message import EmailMessage
load_dotenv()


# import data base connection
engine, Session = get_engine_and_session()
session=Session()



def send_email_alert(to_email, subject, body):
    try:
        msg = EmailMessage()
        msg['Subject'] = subject
        msg['From'] = 'Alert Ksons Global <Alert@ksonsglobal.com>'
        msg['To'] = to_email
        msg.set_content(body)

        # SMTP configuration
        smtp_server = 'smtp.office365.com'
        smtp_port = 587  # For STARTTLS
        smtp_username = 'Alert@ksonsglobal.com'
        smtp_password = 'M.915559793386ab@'

        # Establish secure connection with server and send email
        with smtplib.SMTP(smtp_server, smtp_port) as server:
            server.starttls()  # Secure the connection
            server.login(smtp_username, smtp_password)
            server.send_message(msg)

        print(f'Alert email sent to {to_email}')
    except Exception as e:
        print(f'Error sending email: {e}')


def fetch_price_sent_alert(symbol , price):
    try:
        active_alerts = (
            session.query(OrderAlert)
            .filter_by(status='Active', symbol=symbol)
            .order_by(OrderAlert.id.desc())
            .all()
        )
        if active_alerts:
            for alert in active_alerts:
                current_utc_time = datetime.now(timezone.utc)
                alert_active_time = alert.time
                print(f'current datetime : {current_utc_time} | alert_active_time : {alert_active_time}')
                if current_utc_time >= alert_active_time:
                    print('current time is greater then alert time ')
                    alert_price = handle_to_decimal(alert.alert_price)
                    if float(price) >= float(alert_price):  # example trigger logic

                        send_email_alert(
                            to_email='anishmaurya709@gmail.com',  # change to actual recipient
                            subject=f'Price Alert Triggered for {alert.symbol}',
                            body=f'The current price {price} has triggered the alert for {alert.symbol} at {alert_price}.'
                        )

                        print(f'email send on you email id ******** | current price : {price} | alert Price : {alert_price}')
                        alert.status = 'Inactive'
                        session.commit()
                    else:
                        print('time are active but price not trigger alert *********')

                else:
                    print('Alert are active but wait till active time *************')
    except Exception as e:
        print(e)
        session.rollback()
    finally:
        session.close()
    return None





import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
# SMTP configuration
smtp_server = "smtp.office365.com"
port = 587  # For STARTTLS
username = "Alert@ksonsglobal.com"
password = "M.915559793386ab@"
# Email content
sender_email = "Alert@ksonsglobal.com"
receiver_email = "e.anand@kunvarji.com, "  # Replace with actual recipient
subject = "Test Email from Python"
body = "This is a test email sent from Python using Office365 SMTP."
# Create the email
message = MIMEMultipart()
message["From"] = "Alert Ksons Global <Alert@ksonsglobal.com>"
message["To"] = receiver_email
message["Subject"] = subject
message.attach(MIMEText(body, "plain"))
# Send the email
try:
    with smtplib.SMTP(smtp_server, port) as server:
        server.ehlo()
        server.starttls()  # Secure the connection
        server.login(username, password)
        server.sendmail(sender_email, receiver_email, message.as_string())
        print("Email sent successfully.")
except Exception as e:
    print(f"Failed to send email: {e}")