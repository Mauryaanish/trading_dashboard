import os
from sqlalchemy.exc import SQLAlchemyError
from main_app.models.database_table_models import *
from main_app.dashboard_services.instruement_price_converter import *
import time
def get_next_order_id():
    from application import app
    client_id = int(os.getenv('client_id'))  # Fetch client_id from env variable
    try:
        with app.app_context():  # Create an application context
            # Query to find the client's order_id
            order_entry = OrderId.query.filter_by(client_id=client_id).first()
            if order_entry:
                # Increment the order_id
                new_order_id = order_entry.order_id + 1
                order_entry.order_id = new_order_id  # Update in DB
            else:
                # If no entry exists, create a new one starting from 1
                new_order_id = 1
                order_entry = OrderId(client_id=client_id, order_id=new_order_id)
                db.session.add(order_entry)

            # Commit the change to the database
            db.session.commit()
            order_id_str =  str(client_id) + str(new_order_id) 
            new_order_id = int(order_id_str)
    except SQLAlchemyError as e:
        current_datetime = import_dubai_time()
        print(f'{current_datetime} | Error get next order id : {e}')
        db.session.rollback()
    return new_order_id
