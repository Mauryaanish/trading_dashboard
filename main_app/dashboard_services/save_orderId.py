# /home/eanand/ean/fi_trading/fi_trading_dashboard/main_app/dashboard_services/save_orderId.py
import os
import time
from main_app.dashboard_services.redis_client import redis_client

def get_next_order_id() -> int:
    """
    Fetch the next order ID for the client using Redis atomic increment.
    Client ID is read from environment variable.
    Measures and prints total time taken.
    """
    start_time = time.time()  # Start timer

    client_id = int(os.getenv("client_id", 15))  # default to 15 if not set
    redis_key = f"order_id:{client_id}"

    # Atomic increment in Redis (safe for multiple concurrent algos)
    next_id = redis_client.incr(redis_key)

    # Combine with client ID if needed
    order_id_str = f"{client_id}{next_id}"

    end_time = time.time()  # End timer
    total_time_ms = (end_time - start_time) * 1000  # convert to milliseconds

    # Debug print
    print(f"client_id: {client_id}, next_id: {next_id}, order_id: {order_id_str}")
    print(f"get_next_order_id completed in {total_time_ms:.3f} ms")

    return int(order_id_str)
