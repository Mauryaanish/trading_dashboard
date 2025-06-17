import os
import time
import psycopg2
import re
from datetime import datetime
from dotenv import load_dotenv

# Load environment variables from .env
load_dotenv()

DB_NAME = os.getenv("db_name")
DB_USER = os.getenv("db_username")
DB_PASSWORD = os.getenv("db_password")
DB_HOST = os.getenv("db_ip", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")

# Regex pattern to extract: [2024-06-17 10:10:10,123 +0530] [INFO] Some log message
LOG_PATTERN = re.compile(r"\[(.*?)\]\s*\[(.*?)\]\s*(.*)")

# Establish DB connection
conn = psycopg2.connect(
    dbname=DB_NAME,
    user=DB_USER,
    password=DB_PASSWORD,
    host=DB_HOST,
    port=DB_PORT
)
cursor = conn.cursor()

def save_to_db(timestamp, level, message):
    try:
        cursor.execute(
            "INSERT INTO gunicorn_logs (log_time, log_level, message) VALUES (%s, %s, %s)",
            (timestamp, level, message)
        )
        conn.commit()
    except Exception as e:
        print(f"❌ Failed to insert log: {e}")
        conn.rollback()

def tail_log_file(file_path):
    print(f"📜 Tailing log file: {file_path}")
    with open(file_path, "r") as f:
        f.seek(0, 2)  # Move to EOF
        while True:
            line = f.readline()
            if not line:
                time.sleep(1)
                continue
            match = LOG_PATTERN.search(line)
            if match:
                timestamp_str, level, message = match.groups()
                try:
                    timestamp = datetime.strptime(timestamp_str.strip(), "%Y-%m-%d %H:%M:%S,%f %z")
                except ValueError:
                    try:
                        timestamp = datetime.strptime(timestamp_str.strip(), "%Y-%m-%d %H:%M:%S,%f")
                    except ValueError:
                        timestamp = datetime.now()
                save_to_db(timestamp, level.strip(), message.strip())

if __name__ == "__main__":
    try:
        log_file_path = "/home/ubuntu/fi_trading/fi_trading_dashboard/gunicorn.log"
        tail_log_file(log_file_path)
    except KeyboardInterrupt:
        print("\n🛑 Stopping log tailer...")
    finally:
        cursor.close()
        conn.close()
