# /home/eanand/ean/fi_trading/fi_trading_dashboard/main_app/dashboard_services/save_orderId.py

import os
import time
import threading
from main_app.dashboard_services.redis_client import redis_client
from main_app.models.database_table_models import OrderId, db


def persist_order_id_to_db(order_id: int):
    """
    Persists the order ID to the database for client_id=1.
    If a record exists for client_id=1, update it; else create a new one.
    """
    client_id = 1  # always client 1
    try:
        order_entry = OrderId.query.filter_by(client_id=client_id).first()
        if order_entry:
            order_entry.order_id = order_id
        else:
            order_entry = OrderId(client_id=client_id, order_id=order_id)
            db.session.add(order_entry)
        db.session.commit()
    except Exception as e:
        print(f"[ERROR] Failed to persist order_id {order_id} for client_id {client_id}: {e}")

def get_next_order_id_redis() -> int:
    """
    Redis-based global order ID with background DB persistence.
    """
    start_time = time.time()
    redis_key = "order_id:global"
    order_id = redis_client.incr(redis_key)
    end_time = time.time()

    total_time_ms = (end_time - start_time) * 1000
    print(f"order_id: {order_id}")
    print(f"get_next_order_id (redis) completed in {total_time_ms:.3f} ms")

    # Persist asynchronously to DB
    threading.Thread(target=persist_order_id_to_db, args=(order_id,)).start()

    return order_id

def get_next_order_id_db() -> int:
    """
    DB-only method for Windows with Flask app context.
    Uses client_id from environment variable.
    """
    from sqlalchemy.exc import SQLAlchemyError

    client_id = int(os.getenv('client_id', 1))
    new_order_id = None
    start_time = time.perf_counter()

    try:
        with app.app_context():
            order_entry = OrderId.query.filter_by(client_id=client_id).first()
            if order_entry:
                new_order_id = order_entry.order_id + 1
                order_entry.order_id = new_order_id
            else:
                new_order_id = 1
                order_entry = OrderId(client_id=client_id, order_id=new_order_id)
                db.session.add(order_entry)

            db.session.commit()

            order_id_str = str(new_order_id)
            new_order_id = int(order_id_str)

    except SQLAlchemyError as e:
        print(f"[ERROR] Failed to get next order id: {e}")
        db.session.rollback()

    end_time = time.perf_counter()
    elapsed_microsec = (end_time - start_time) * 1_000_000
    print(f"get_next_order_id (db) execution time: {elapsed_microsec:.2f} µs")

    return new_order_id

def get_next_order_id() -> int:
    """
    Wrapper function to call the appropriate get_next_order_id
    based on OS_TYPE environment variable.
    """
    if os.getenv("OS_TYPE", "ubuntu").lower() == "windows":
        return get_next_order_id_db()
    else:
        return get_next_order_id_redis()
