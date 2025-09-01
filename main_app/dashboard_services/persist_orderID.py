from main_app.models.database_table_models import OrderId, db

def persist_order_id_to_db(client_id: int):
    redis_key = f"order_id:{client_id}"
    current_id = int(redis_client.get(redis_key))
    
    order_entry = OrderId.query.filter_by(client_id=client_id).first()
    if order_entry:
        order_entry.order_id = current_id
    else:
        order_entry = OrderId(client_id=client_id, order_id=current_id)
        db.session.add(order_entry)
    
    db.session.commit()
