# /home/eanand/ean/fi_trading/fi_trading_dashboard/application.py

"""IMPORTING NECESSARY PACKAGES"""

# Standard Libraries
import sys
import os
import time
import subprocess
import logging
import threading
from datetime import datetime, timezone, timedelta
from copy import deepcopy

# Third-Party Libraries
from flask import Flask, render_template, request, jsonify, send_from_directory, redirect, url_for, Response, stream_with_context, flash
import calendar
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from dotenv import load_dotenv
from flask_login import UserMixin, LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from pytz import timezone, utc
import requests
import re
from pathlib import Path
# Local Imports
from ibapi.client import EClient
from ibapi.wrapper import EWrapper
from ibapi.contract import Contract
from ibapi.order import *
from ibapi.ticktype import TickTypeEnum
from ibapi.execution import Execution
from main_app.dashboard_services.fi_trading_requests import *

# from fi_trading_requests import *
from main_app.dashboard_services.instruement_price_converter import *
from main_app.dashboard_services.ZF_market_depth import *
from main_app.dashboard_services.error_save import *
from main_app.algo_services.strategy_config import STRATEGY_MAPPING
from main_app.algo_services.algo_manager import AlgoManager
from main_app.models.database_table_models import *
from sqlalchemy import inspect
from main_app.dashboard_services.candlestick_chart_code import create_dash_app
from flask import render_template
from copy import deepcopy
from main_app.dashboard_services.volume_distribution_chart import *
from main_app.dashboard_services.portfolio_analytics_get_data import *



# """System path to current folder"""
# sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))
# sys.path.append(os.path.abspath(os.path.dirname(__file__)))
# # sys.path.append('/home/eanand/ean/fi_trading/fi_trading_anish')


"""Load environment variables from the .env file"""
def load_env():
    load_dotenv()
    # ip = os.getenv('ip')
    db_ip = os.getenv('db_ip')
    db_username = os.getenv('db_username')
    db_password = os.getenv('db_password')
    db_name = os.getenv('db_name')
    port = int(os.getenv('port'))
    client_id = int(os.getenv('client_id'))
    environment = os.getenv('current_environment')
    # Use the components to build the URI
    # print(port, type(port))

    # print(client_id, type(client_id))
    return db_ip,db_username,db_password,db_name,port,client_id, environment


# Flask app setup
# app = Flask(__name__, static_folder='main_app/static', template_folder='main_app/templates')
app = Flask(__name__,
            static_folder='main_app/static',
            static_url_path='/static',
            template_folder='main_app/templates')
app.config['SECRET_KEY'] = 'mysecretkey'  # Change this to a secret key
app.secret_key = 'your_secret_key'


app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=24)
print("✅ App type:", type(app))


@app.after_request
def add_cache_control(response):
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


def startup():
    print("🌍 Running in Production Environment")
    start_background_process()


db_ip,db_username,db_password,db_name,port,client_id, environment= load_env()
app.config['SQLALCHEMY_DATABASE_URI'] = f'postgresql://{db_username}:{db_password}@{db_ip}/{db_name}'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False




# def activate_background_threads():
#     print("🚀 Flask is starting... activating background threads.")
#     start_background_process()




# ✅ Properly initialize SQLAlchemy with the Flask app
db.init_app(app)  # <-- IMPORTANT!

migrate = Migrate(app, db)

# Set log level to WARNING to reduce logs
app.logger.setLevel(logging.WARNING)

# Alternatively, suppress all request logs
log = logging.getLogger('werkzeug')
log.setLevel(logging.ERROR)  # Suppress all INFO and DEBUG logs

# Folder where your PDFs are stored (outside static folder)
PDF_FOLDER = 'pdf_data'
app.config['PDF_FOLDER'] = PDF_FOLDER

# Ensure the folder exists
os.makedirs(PDF_FOLDER, exist_ok=True)

# Initialize the IBApp instance
ib_app = IBApp()


# Initialize Flask-Login
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'  # Route for login page




@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))



# Flask routes
# Route to show the upload page
@app.route('/upload', methods=['GET'])
def upload_page():
    return render_template('p&l_upload.html')


# Route to handle file upload
@app.route('/upload', methods=['POST'])

def upload_file():
    if 'file' not in request.files:
        return jsonify({"error": "No file part"}), 400
    
    file = request.files['file']
    
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400

    file_path = os.path.join(app.config['PDF_FOLDER'], file.filename)
    file.save(file_path)

    return jsonify({"message": f"File {file.filename} uploaded successfully!", "path": file_path}), 200


# 1. User Management Module
# 1. Redirect to login page if user is not logged in
@app.route('/')
def main():
    logout_user()
    flash('Redirecting to Login Page')
    return redirect(url_for('login'))

# 1. User Management Module
# 2. User Registration
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']

        # Check if username or email already exists
        if User.query.filter_by(username=username).first():
            flash('Username already exists!', 'error')
            return redirect(url_for('register'))
        if User.query.filter_by(email=email).first():
            flash('Email already exists!', 'error')
            return redirect(url_for('register'))

        # Create new user
        new_user = User(username=username, email=email)
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()

        flash(f'Hi {username}, your registration is done and will be activated soon.', 'success')
        return redirect(url_for('login'))

    return render_template('register.html')

# 1. User Management Module
# 3. User Login
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        login_input = request.form['username']  # The input can be either username or email
        password = request.form['password']
        
        # Check if the input is an email or username
        user = None
        if '@' in login_input:  # Check if it's an email
            user = User.query.filter_by(email=login_input).first()
        else:  # Else assume it's a username
            user = User.query.filter_by(username=login_input).first()

        # Debugging Prints
        # if user:
            # print(f"Stored Hash: {user.password_hash}")
            # print(f"Entered Password: {password}")
            # print(f"Password Check: {user.check_password(password)}")  # Should return True if correct


        if user and user.check_password(password):
            if user.is_approved:
                login_user(user)
                # Make session permanent (24h timeout)
                session.permanent = True
                print("User Logged In successfully")
                flash('Logged in successfully!', 'success')


                # --- Helper function to log the login ---
                def log_user_login(user_obj):
                    try:
                        # Get client IP
                        ip_address = request.headers.getlist("X-Forwarded-For")[0] if request.headers.getlist("X-Forwarded-For") else request.remote_addr

                        # Create log entry
                        login_log = LoginLog(
                            ip_address=ip_address,
                            user_name=user_obj.username,
                            login_type='User Login'
                        )

                        db.session.add(login_log)
                        db.session.commit()
                        print(f"Login logged for user {user_obj.username}")
                    except Exception as e:
                        db.session.rollback()
                        print(f"Error logging login: {str(e)}")
                # --- Call the helper function ---
                log_user_login(user)



                # Check if the logged-in user is a super admin
                if user.is_super_admin:
                    # Redirect super admin to the approval page
                    return redirect(url_for('approve_users'))
                else:
                    # Redirect regular user to the main page
                    print("User is not logged in")
                    return redirect(url_for('index'))
            else:
                print("Redirecting to Main page")
                flash('Your account will be activated Soon by our Team', 'warning')
        else:
            print("Completely going out")
            flash('Invalid username/email or password.', 'error')

    return render_template('login.html')

# 1. User Management Module
# 4. User Logout
@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Logged out successfully!', 'success')
    return redirect(url_for('login'))


# 2. Admin Module
# 1. Approve Users
@app.route('/admin/approve_users', methods=['GET', 'POST'])
def approve_users():
    if not current_user.is_super_admin:
        flash('You do not have permission to access this page.', 'danger')
        return redirect(url_for('index'))

    users = User.query.all()  # Get all users for the super admin to approve/assign permissions
    if request.method == 'POST':
        user_id = request.form['user_id']
        action = request.form['action']  # 'approve', 'view_only', 'full_access'

        user = User.query.get(user_id)

        if action == 'approve':
            user.is_approved = True
            db.session.commit()
            flash(f'User {user.username} has been approved.', 'success')
        
        elif action == 'view_only':
            # Assign 'view_only' permission
            permission = Permission.query.filter_by(user_id=user.id).first()
            if not permission:
                permission = Permission(user_id=user.id)
                db.session.add(permission)
            permission.view_only = True
            permission.full_access = False
            db.session.commit()
            flash(f'User {user.username} has been assigned view-only access.', 'success')

        elif action == 'full_access':
            # Assign 'full_access' permission
            permission = Permission.query.filter_by(user_id=user.id).first()
            if not permission:
                permission = Permission(user_id=user.id)
                db.session.add(permission)
            permission.full_access = True
            permission.view_only = False
            db.session.commit()
            flash(f'User {user.username} has been assigned full access.', 'success')

        return redirect(url_for('approve_users'))

    return render_template('approve_users.html', users=users)

# 3. Dashboard Module
# 1. Dashboard Main Page
@app.route('/main')
@login_required
def index():
    # Only allow access to error log for specific users
    allowed_users = ['Anish', 'abhisar', 'eanand']
    full_button_access = current_user.username in allowed_users
    return render_template('dashboard_main.html', full_button_access=full_button_access)


# 4. Order Management Module
# 1. Get Max Quantity for Instruments from MacroController
@app.route('/get_max_quantity', methods=['GET'])
def get_max_quantity():
    symbol_qty_list = []
    symbol_name = ['ZB' , 'ZN' , 'ZF' , 'ZT']
    for symbol in symbol_name:
    #symbol = request.args.get('symbol')  # Get the symbol from the query parameter
        macro_record = MacroController.query.filter_by(instrument=symbol).first()
        if macro_record:
            max_quantity = int(macro_record.max_quantity)
        else:
            max_quantity = 1  # Default value if no record found
        symbol_qty_data = {
            'symbol' : symbol,
            'max_qty' : max_quantity
            }
        symbol_qty_list.append(symbol_qty_data)
    return jsonify(max_quantity=symbol_qty_list)


# 4. Order Management Module
# 1. Order Place
@app.route('/orderplace', methods=['GET', 'POST'])
@login_required
def order_place():
    # Check if the user's account is approved
    if not current_user.is_approved:
        flash('Your account is not yet approved.', 'warning')
        return redirect(url_for('index'))

    # Fetch the user's permission
    permission = Permission.query.filter_by(user_id=current_user.id).first()

    # Determine the user's role (view-only or full-access)
    if permission and permission.view_only:
        user_role = 'view-only'
    else:
        user_role = 'full-access'

    # Handle POST request to place an order (only if user has full-access)
    if request.method == 'POST':
        if user_role == 'view-only':
            flash('You do not have permission to modify data.', 'error')
            return redirect(url_for('order_place'))

        try:
            # Handle the order placement form submission
            action = request.form.get('action')
            symbol = request.form.get('symbolname')
            expiry = request.form.get('expirymonth')
            qty = request.form.get('qty')
            order_type = request.form.get('orderType')
            time_in_force = request.form.get('time_in_force')

            if not action or not symbol or not expiry or not qty or not order_type:
                raise ValueError("All fields are required to place an order.")

            # Log received data
            app.logger.info(f"Received order: action={action}, symbol={symbol}, expiry={expiry}, qty={qty}, "
                            f"order_type={order_type}, time_in_force={time_in_force}")

            # Place the order logic (you can adjust this part as needed to interact with your order system)
            new_order = Order(
                action=action,
                symbol=symbol,
                expiry=expiry,
                qty=int(qty),  # Store the quantity as integer
                order_type=order_type,
                time_in_force=time_in_force,
            )

            try:
                db.session.add(new_order)
                db.session.commit()
                flash(f"Order for {symbol} placed successfully.", 'success')
            except Exception as e:
                db.session.rollback()
                app.logger.error(f"Error saving order: {e}")
                flash('Failed to place order. Please try again later.', 'error')

            app.logger.info(f"Order for {symbol} placed successfully.")

        except ValueError as ve:
            app.logger.warning(f"Validation error: {ve}")
            flash(str(ve), 'error')
        except Exception as e:
            app.logger.error(f"Error placing order: {e}")
            flash('Failed to place order. Please try again later.', 'error')

    #Fetch the available orders and other related data (you may adjust this as per your requirements)
    try:
        
        orders = Order.query.filter_by(deleted=False).all()
    except Exception as e:
        app.logger.error(f"Error fetching orders: {e}")
        orders = []

    # Pass the orders and user role to the template
    return render_template('orderplace.html', orders=orders, user_role=user_role)



@app.route('/place_order', methods=['POST'])
@login_required
def place_order():
    form = request.form
    submit_action = form.get('submit_action')
    
    # Extract basic order data
    action = form['action']
    symbol = form['symbolname']
    expiry = form['expirymonth']
    order_type = form['orderType']
    qty = int(form['qty'])

    # Optional prices
    limit_price = handle_to_decimal(form.get('enter-price')) if form.get('enter-price') else None
    stop_limit_price = handle_to_decimal(form.get('stop-limit-price')) if form.get('stop-limit-price') else None
    profit_price = handle_to_decimal(form.get('takeProfitPrice')) if form.get('takeProfitPrice') else None
    stop_loss_price = handle_to_decimal(form.get('stopLossPrice')) if form.get('stopLossPrice') else None

    # ✅ Added for OCO support
    if order_type == 'OCO-ORDER':
        profit_price = handle_to_decimal(form.get('ocoTakeProfit')) if form.get('ocoTakeProfit') else None
        stop_loss_price = handle_to_decimal(form.get('ocoStopLoss')) if form.get('ocoStopLoss') else None

        print(f'order type is {order_type} | Target : {profit_price} | Stop loss : {stop_loss_price}')
    # Time in force and GTD
    time_in_force = form.get('time_in_force')
    time_in_force = time_in_force.upper() if time_in_force else None
    gtd_datetime = form.get('gtd_datetime')

    # Print out form values for debugging
    current_datetime = import_dubai_time()
    print(f'Current Date Time : {current_datetime} | Symbol: {symbol} | Action: {action} | Order Type: {order_type} | Quantity: {qty} | Limit Price: {limit_price} | Stop limit : {stop_limit_price} | expiry : {expiry} | time in force : {time_in_force} | gtd_datetime : {gtd_datetime} | Target price : {profit_price} | stop loss : {stop_loss_price}')
    
    # Adjust quantity based on macro controller
    macro_record = MacroController.query.filter_by(instrument=symbol).first()
    if macro_record:
        max_qty = int(macro_record.max_quantity)
        qty = min(qty, max_qty)

    # Save order
    if submit_action == 'save':
        if (order_type == 'MKT'):
            try:
                saved_order = SavedOrder(
                    action=action,
                    symbolname=symbol,
                    expirymonth=expiry,
                    qty=qty,
                    order_type=order_type,
                    enter_price=limit_price,
                    stop_limit_price=stop_limit_price,
                    take_profit=profit_price,
                    stop_loss=stop_loss_price,
                    time_in_force=time_in_force,
                    gtd_datetime=gtd_datetime,
                    save_order_time=import_dubai_time(),
                    save_active_order=True,
                    order_place_delete_time=''
                )
                db.session.add(saved_order)
                db.session.commit()
                flash('Order saved successfully!', 'success')
            except Exception as e:
                db.session.rollback()
                flash(f"Error saving order: {e}", 'danger')

            return redirect('/orderplace')
        else:
            if not limit_price:
                flash('Limit Price is required. Please enter a value.')
                return render_template('orderplace.html')
            try:
                saved_order = SavedOrder(
                    action=action,
                    symbolname=symbol,
                    expirymonth=expiry,
                    qty=qty,
                    order_type=order_type,
                    enter_price=limit_price,
                    stop_limit_price=stop_limit_price,
                    take_profit=profit_price,
                    stop_loss=stop_loss_price,
                    time_in_force=time_in_force,
                    gtd_datetime=gtd_datetime,
                    save_order_time=import_dubai_time(),
                    save_active_order=True,
                    order_place_delete_time=''
                )
                db.session.add(saved_order)
                db.session.commit()
                flash('Order saved successfully!', 'success')
            except Exception as e:
                db.session.rollback()
                flash(f"Error saving order: {e}", 'danger')

            return redirect('/orderplace')

    # Place order
    if order_type == 'BRACKETORDER':
        if not limit_price:
            flash('Limit Price is required. Please enter a value.')
            return render_template('orderplace.html')

        order_id = ib_app.place_bracket_order(
            symbol=symbol, action=action, qty=qty, price=limit_price,
            expiry=expiry, time_in_force=time_in_force, gtd_datetime=gtd_datetime,
            profit_price=profit_price, stop_loss_price=stop_loss_price, session=session
        )

    elif order_type == 'MKT':
        order_id = ib_app.place_order(
            symbol=symbol, action=action, ordertype=order_type, qty=qty, price=limit_price,
            expiry=expiry, time_in_force=time_in_force, gtd_datetime=gtd_datetime,
            stop_limit_price=stop_limit_price, session=session
        )

    # for OCO Order place
    elif order_type == 'OCO-ORDER':
        if not profit_price and stop_loss_price:
            flash('Target And Stop Price is required. Please enter a value.')
            return render_template('orderplace.html')
        
        order_id = ib_app.place_oco_exit_orders( symbol=symbol, action=action, qty=qty, expiry=expiry, time_in_force=time_in_force, gtd_datetime= gtd_datetime,
                            profit_price=profit_price, stop_loss_price = stop_loss_price, session=session)
        
    else:  # Limit/Stop orders
        if not limit_price:
            flash('Limit Price is required. Please enter a value.')
            return render_template('orderplace.html')

        order_id = ib_app.place_order(
            symbol=symbol, action=action, ordertype=order_type, qty=qty, price=limit_price,
            expiry=expiry, time_in_force=time_in_force, gtd_datetime=gtd_datetime,
            stop_limit_price=stop_limit_price, session=session
        )

    # Check order status
    time.sleep(3)
    latest_record = session.query(orderDetails).filter_by(order_id=order_id).first()
    status = latest_record.executed_order_status if latest_record else 'Unknown'

    if status == 'Order Reject Duplicate id':
        flash('Order Rejected: Duplicate ID', 'danger')
    else: 
        flash('Order Placed Successfully', 'success')

    return render_template('orderplace.html')


# 4. Order Management Module
# 2. Fetch Saved Orders
@app.route('/save_orders')
@login_required
def save_order():
    orders = SavedOrder.query.filter_by(save_active_order=True).all()
    orders_data = [
            {
                "id": order.id,
                "symbol": order.symbolname,
                "action": order.action,
                "quantity": order.qty,
                "ordertype": order.order_type,
                'limitprice': decimal_to_handle(float(order.enter_price)) if order.enter_price is not None else None,
                'expiry' : order.expirymonth 
            }
            for order in orders
        ]
    return jsonify(orders_data)


# 4. Order Management Module
# 3. Save Order Place
@app.route('/save_order_place', methods=['POST'])
@login_required
def save_order_place():
    data = request.get_json()
    order_id = data.get('id')
    # print('save order place order id', order_id) debugging 

    try:
        order = SavedOrder.query.filter_by(id=order_id).first()

        if not order:
            flash('Order Not Found!', 'danger')
            return render_template('orderplace.html')

        symbol = order.symbolname
        action = order.action
        order_type = order.order_type
        qty = order.qty
        limit_price = order.enter_price

        if limit_price:
            limit_price = float(limit_price)

        expiry = order.expirymonth
        time_in_force = order.time_in_force
        gtd_datetime = order.gtd_datetime
        stop_limit_price = order.stop_limit_price
        profit_price = order.take_profit
        stop_loss_price = order.stop_loss

        # Place the order
        
        if order_type == 'BRACKETORDER': 
            ib_app.place_bracket_order(symbol=symbol, 
                                       action=action,
                                        qty=qty, 
                                        price=limit_price,
                                        expiry = expiry,
                                        time_in_force = time_in_force,
                                        gtd_datetime = gtd_datetime,
                                        profit_price = handle_to_decimal(price = profit_price),
                                        stop_loss_price = handle_to_decimal(price = stop_loss_price),
                                        session = session)
            
        else:
            ib_app.place_order(
                symbol=symbol,
                action=action,
                ordertype=order_type,
                qty=qty,
                price=limit_price,
                expiry=expiry,
                time_in_force=time_in_force,
                gtd_datetime=gtd_datetime,
                stop_limit_price=stop_limit_price,
                session=session
            )

        # Update flags
        order.save_active_order = False
        order.order_place_delete_time = import_dubai_time()

        # Commit changes
        db.session.commit()
        flash('Order placed and updated successfully' , 'success')
        return render_template('orderplace.html')

    except SQLAlchemyError as e:
        db.session.rollback()
        flash("Error placing order:" , 'danger')
        return render_template('orderplace.html')

#4. Order Management Module
# 4. Save Order Delete
@app.route('/save_order_delete', methods=['POST'])
@login_required
def save_order_delete():
    data = request.get_json()
    order_id = int(data.get('id'))
    # print('save order delete order id ' , order_id)  debugging
    try:
        order = SavedOrder.query.filter_by(id=order_id).first()

        if not order:
            flash('Order not found' , 'danger')
            return redirect('/orderplace')

        # Update flags
        order.save_active_order = False
        order.order_place_delete_time = import_dubai_time()

        # Commit changes
        db.session.commit()
        flash('Order Delete successfully' , 'success')
        return redirect('/orderplace')

    except SQLAlchemyError as e:
        db.session.rollback()
        flash("Error order delete:" ,'danger' )
        return redirect('/orderplace')
    

# 5. Accounts Management Module
# 1. Account P&L from IBKR
# portfolio page route
@app.route('/p&l')
@login_required
def next_page():
    return render_template('p&l.html')

# 5. Accounts Management Module
# 2. PDF from IBKR
@app.route('/pdf/<filename>')
def serve_pdf(filename):
    # Serve the PDF file from the pdf_data folder
    return send_from_directory(PDF_FOLDER, filename)

# 5. Dashboard Module
# 2. Live PnL from IBKR
# @app.route('/live_pnl', methods=['GET', 'HEAD'])
# def live_pnl():
#     try:
#         # Fetch latest PnL row
#         pnl_record = LivePnlData.query.order_by(LivePnlData.id.desc()).first()

#         if pnl_record:
#             result = [{
#                 "dailyPnL": float(pnl_record.dailyPnL or 0),
#                 "realizedPnL": float(pnl_record.realizedPnL or 0),
#                 "unrealizedPnL": float(pnl_record.unrealizedPnL or 0)
#             }]
#         else:
#             # If no data exists, return empty
#             result = []

#         return jsonify(result)

#     except Exception as e:
#         print(f"Error in /live_pnl route: {e}")
#         return jsonify([]), 500


@app.route('/live_pnl', methods=['GET', 'HEAD'])
def live_pnl():
    current_datetime = import_dubai_time()
    if not ib_app.live_pnl_data:
        pass
        print("No live PnL data available. due to not ib_app.live_pnl_data",current_datetime)
    else:
        pass
        #print(f"Current Date Time: {current_datetime} | Live PnL data: {ib_app.live_pnl_data}")
    return jsonify(ib_app.live_pnl_data)



@app.route('/live_positions', methods=['GET', 'HEAD'])
def live_positions():
    #print('live position ---------' , ib_app.live_position_data)
    
    return jsonify(ib_app.live_position_data)

@app.route('/account_value')
def account_value():
    account_data = ib_app.account_values
    return render_template('account_value.html', account_values=account_data)



@app.route('/market_data', methods=['GET', 'HEAD'])
def market_data():
    # data = {}
    # records = (LiveBidAskData).query.all()
    # for row in records:
    #     dubai_time = row.datetime_utc.replace(tzinfo=utc).astimezone(timezone("Asia/Dubai")) if row.datetime_utc else None
    #     data[row.symbol] = {
    #         'bid': row.bid_price,
    #         'ask': row.ask_price,
    #         'Expiry': row.notice_day,
    #         'datetime': dubai_time.strftime('%H:%M:%S') if dubai_time else None
    #     }
   
    return  jsonify(ib_app.market_data)





# For client wise position
@app.route('/client_wise/data', methods=['GET', 'HEAD'])
def client_wise_position():
        # Always fetch all records to return
        all_records = (clientWisePosition).query.all()
        if all_records:
            df = pd.DataFrame([
                {
                    'id': r.id,
                    'symbol': r.symbol,
                    'action': r.action,
                    'qty': r.qty,
                    'order_ref': r.order_ref
                } for r in all_records
            ])
        else:
            print("No records found in clientWisePosition table")
            df = pd.DataFrame()
        return jsonify(df.to_dict(orient="records"))



## For Open Order Position
@app.route('/activity')
@login_required
def openorder():
    """Serve the open order page."""
    return render_template('activity.html')


@app.route('/activity_orders')
def activity_orders():
    session = Session()
    try:
        orders = session.query(orderDetails).order_by(orderDetails.id.desc()).all()
        orders_data = [
           
            {
                "order_id": order.order_id,
                "symbol": order.symbol,
                "action": order.action,
                "ordertype": order.ordertype,
                'limitprice' : order.limitprice,
                "quantity": order.quantity,
                'order_ref' : order.orderref,
                'order_time' : utc_to_dubai_datetime(order.order_time),
                'order_executed_price' : order.executed_price,
                'order_executed_time': (
                                utc_to_dubai_datetime(order.executed_order_time)
                                if order.executed_order_time and str(order.executed_order_time).strip() not in ['None', '']
                                else None
                            ),

                "executed_order_status": order.executed_order_status
            }
            for order in orders
        ]
        # #Print the data in the terminal
        # print("Fetched Orders:")
        # for order in orders_data:
        #     print(order)  # Print each order diction
        return jsonify(orders_data)
    except Exception as e:
        session.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        session.close()


@app.route('/update_limit_price', methods=['POST'])
def update_limit_price():
    data = request.get_json()
    order_id = data.get('orderId')
    new_limit_price = data.get('newLimitPrice')
    symbol = data.get('symbol')
    qty = data.get('qty')
    order_ref = data.get('orderRef')
    action = data.get('action')
    print(f"Received data: order_id={order_id}, new_limit_price={new_limit_price}, symbol={symbol}, qty={qty}, order_ref={order_ref}, action={action}")

    if order_ref != "Macro_Order":
        db_session = Session()
        order = db_session.query(orderDetails).filter_by(order_id=order_id).first()


        modify_order_url = f"http://localhost:6000/modify_order"

        payload = {
            "orderId": order_id,
            "newLimitPrice": new_limit_price,
            "symbol": symbol,
            "qty": qty,
            "orderRef": order_ref,
            "action": action
        }

        try:
            response = requests.post(modify_order_url, json=payload)

            if response.status_code == 200:
                print(f"Order modification sent successfully: {response.json()}")
                if order:
                    order.limitprice = new_limit_price
                    db_session.commit()
                return jsonify({'success': True})
            else:
                print(f"Failed to modify order. Response: {response.status_code} - {response.text}")
                return jsonify({'success': False, 'message': 'Failed to modify order'})

        except requests.exceptions.RequestException as e:
            print(f"Error while sending request: {e}")
            return jsonify({'success': False, 'message': 'Error while sending request'})

    
    else:
        # Handle Macro Orders
        try:
            user_name = current_user.username
            ib_app.order_modify(
                order_id=order_id,
                symbol=symbol,
                action=action,
                qty=qty,
                new_price=new_limit_price,
                orderref=order_ref,
                session=session,
                user_name=user_name
            )
            print("Order ref is from Macro now proceeding to Macro")
            return jsonify({'success': True})
        except Exception as e:
            print(f"Error updating limit price: {e}")
            return jsonify({'success': False})



#  or Alert Funcation
@app.route('/set_alert_form', methods=['GET', 'POST'])
def set_alert_form():
    with engine.connect() as conn:
        result = conn.execute(text("""
            SELECT symbol, midpoint_price
            FROM live_market_data
            WHERE symbol IN ('ZB', 'ZN', 'ZF', 'ZT')
        """)).fetchall()


    # Convert to dict with bond-style prices
    default_prices = {row.symbol: decimal_to_handle(float(row.midpoint_price))
                      for row in result}

    if request.method == 'POST':
        try:
            price = request.form.get('price')
            symbol = request.form.get('symbol' , 'ZN')
            price_condition = request.form.get('price_condition')

            user_name = current_user.username  

            new_alert = OrderAlert(
                user_name=user_name,
                time=None,
                symbol=symbol,
                expiry='202512',
                condition=price_condition,
                alert_price=price,
                current_price=None,
                Expiration=None,
                cancel_alert=True,
                status='Active'
            )

            db.session.add(new_alert)
            db.session.commit()
            flash("Alert set successfully", "success")
        except Exception as e:
            db.session.rollback()
            flash("Failed to set alert", "error")
            print(str(e))
        finally:
            db.session.close()

        return redirect(url_for('set_alert_form'))

    # 🛠️ GET request
    symbol = request.args.get('symbol', 'ZN')
    price = request.args.get('price', '')

    alerts = OrderAlert.query.filter_by(status='Active').order_by(OrderAlert.id.desc()).all()
    return render_template(
        'email_alert.html',
        alerts=alerts,
        symbol=symbol,
        price=price,
        default_prices=default_prices   # ✅ send ZB, ZN, ZF, ZT prices
    )



@app.route('/deactivate_alert', methods=['POST'])
def deactivate_alert():
    alert_id = request.form.get('alert_id')

    try:
        alert = OrderAlert.query.get(alert_id)
        # print('alert details' , alert)
        # print('alert.username' , alert.user_name)
        # print('current user name ', current_user.username)
        if alert and alert.user_name == current_user.username:
            alert.status = 'Inactive'
            db.session.commit()
            flash("Alert deactivated successfully", "success")
        else:
            flash("Invalid alert or permission denied", "error")
    except Exception as e:
        db.session.rollback()
        flash("Failed to deactivate alert", "error")
        print(str(e))
    finally:
        db.session.close()

    return redirect(url_for('set_alert_form'))

 
def run_ib_api():
    load_dotenv()
    current_datetime = import_dubai_time()
    ip = os.getenv('ip')
    """Start IB API in a separate thread for live data"""
    print(f"Current Date Time: {current_datetime} | Starting IB API...inside run_ib_api")
    # loadenv()
    ib_app.connect(ip, port, client_id)
   
    #ib_app.connect('127.0.0.1', 4002, 2)
    #ib_app.connect(ip, port, client_id)
    #ib_app.connect('192.168.52.139' , 5002 , 15)
    time.sleep(10)
    threading.Thread(target=ib_app.run).start()
    print(f"Current Date Time:{current_datetime} | Starting IB API... Ip : {ip} | Port: {port} | Client ID: {client_id}")

    print(f"Current Date Time : {current_datetime} | IB API Thread started. proceeding for continuous requests")
    time.sleep(1)  # Allow time for connection

    ib_app.continuous_requests()  # Request market data
    
# Cancel order request
@app.route('/cancel_order', methods=['POST'])
def cancel_order_endpoint():
    data = request.get_json()
    order_id = int(data.get('orderId'))
    order_ref = data.get('order_ref')
    print('orderref : ------------------', order_ref)

    if not order_id:
        return jsonify({'success': False, 'message': 'Invalid order ID'})

    db_session = Session()
    completed_data_id = db_session.query(orderDetails).filter_by(order_id=order_id).first()

    # If strategy is in mapping → send cancel request to respective service
    if order_ref != "Macro_Order":

        cancel_order_url = f"http://localhost:6000/cancel_order"
        payload = {"orderId": order_id}

        try:
            response = requests.post(cancel_order_url, json=payload)

            if response.status_code == 200:
                print(f"Order cancellation sent successfully: {response.json()}")
                time.sleep(6)  # give service time to update
                if completed_data_id:
                    completed_data_id.executed_order_status = 'Cancelled Order'
                    db_session.commit()
                    print("updated in db")
                return "Cancel Order Complete"
            else:
                print(f"Failed to cancel order. Response: {response.status_code} - {response.text}")
                return jsonify({'success': False, 'message': 'Failed to cancel order'})

        except requests.exceptions.RequestException as e:
            print(f"Error while sending request: {e}")
            return jsonify({'success': False, 'message': 'Error while sending request'})

    else:
        # Handle Macro/Other orders → directly cancel via IB API
        try:
            print(f"Cancel order request for order id: {order_id}")
            ib_app.cancelOrder(order_id)
            if completed_data_id:
                completed_data_id.executed_order_status = 'Cancelled Order'
                db_session.commit()
            return "Cancel Order Complete"
        except Exception as e:
            print(f"Error cancelling order via IB: {e}")
            return jsonify({'success': False, 'message': 'Error cancelling order'})




## Check id connect and not connect
@app.route('/get_id_connect', methods=['GET', 'HEAD'])
def get_id_connect():
    error_data = "Live Price Is Not Coming"  # Default message
    
    try:
        dubai_tz = pytz.timezone('Asia/Dubai')
        # Get the current time in Dubai timezone and convert it to a datetime object (time part only)
        current_time_in_dubai = datetime.now(dubai_tz).time()

        all_greater_than_five = True  # Assume all times are greater than 5 minutes

        # Iterate over the market_data['datetime'] entries
        for instrument, data in ib_app.market_data.items():
            market_time_str = data['datetime']
            # Convert the string from ib_app.market_data to a time object
            market_time_obj = datetime.strptime(market_time_str, '%H:%M:%S').time()

            # Combine current time and market time with today's date to get the full datetime
            current_datetime_combined = datetime.combine(datetime.today(), current_time_in_dubai)
            market_datetime_combined = datetime.combine(datetime.today(), market_time_obj)

            # Calculate the time difference in seconds
            time_difference = (current_datetime_combined - market_datetime_combined).total_seconds()

            # If time difference is less than or equal to 5 minutes (300 seconds), live data is coming
            if time_difference <= 300:
                all_greater_than_five = False
                break  # No need to check further if one time is within 5 minutes

        # If any time was within the 5-minute window, set the error_data to "Live Price Come"
        if not all_greater_than_five:
            error_data = "Live Price Come"  # At least one price is within the 5-minute window

    except Exception as e:
        error_data = f"An error occurred: {str(e)}"  # Handle exception and assign error data

    # Check connection status and set the appropriate response message
    if error_data == "Live Price Come" and ib_app.isConnected():
        data_live = 'Live'
    else:
        data_live = 'Delayed'

    # Return the result as JSON using jsonify
    return jsonify(idConnect=data_live)
    
    
    #return jsonify(idConnect=ib_app.isConnected())
    
@app.route('/get_market_depth')
def get_market_depth():
    # Format the data to match the frontend's expected structure
    market_depth_data = []
    try:
        zf_live_data = ib_app.market_data
        for symbol, data in ib_app.symbols_data.items():
            for bid, ask in zip(data['bid_levels'], data['ask_levels']):
                bid_price, bid_qty, bid_time = bid[1], bid[2], bid[3]
                ask_price, ask_qty, ask_time = ask[1], ask[2], ask[3]

                # Create a data entry to match the structure required by the frontend
                entry = {
                    'symbol': symbol,
                    'bid_price': bid_price,
                    'bid_qty': bid_qty,
                    'ask_price': ask_price,
                    'ask_qty': ask_qty,
                    'timestamp': bid_time  #Timestamp can be the bid or ask time (same for simplicity)
                }
                market_depth_data.append(entry)
        if  zf_live_data:      
            zf_bid = zf_live_data['ZF']['bid']
            zf_ask = zf_live_data['ZF']['ask']

            ## Call the fucation for create market depth of ZF
            try:
                data_list = generate_bid_ask_prices(bid = zf_bid , ask = zf_ask )


                market_depth_data.extend(data_list)
            except Exception as e:
                print(e)
    except Exception as e:
        print(e)
    #print('market depth data-----------------' , market_depth_data)
    return jsonify(market_depth_data)  # Return the data as JSON

@app.route('/livedatetime', methods=['GET', 'HEAD'])
def get_live_datetime():
    # Get the Dubai timezone
    dubai_tz = pytz.timezone('Asia/Dubai')

    # Get the current time in UTC and convert to Dubai time
    current_datetime = datetime.now(dubai_tz).strftime('%H:%M:%S')

    # Return the time as a JSON response
    return jsonify({'local_time': current_datetime})


@app.route('/errorlog')
@login_required
def error_log():
    session = Session()
    source = request.args.get('source', 'default')
    try:
        if source == 'ltp':
            errors = errorLogLtp.query.order_by(errorLogLtp.current_datetime.desc()).limit(200).all()
        elif source == 'historical':
            errors = errorLogHistorical.query.order_by(errorLogHistorical.current_datetime.desc()).limit(200).all()
        elif source == 'default':
            errors = session.query(errorLog).order_by(errorLog.current_datetime.desc()).limit(200).all()
        elif source == 'algo_ibkr_connection_log':
            errors = session.query(AlgoLog).order_by(AlgoLog.log_time.desc()).limit(200).all()
        
        
        # Build error data based on source
        if source in [ 'algo_ibkr_connection_log']:
            error_data = [
                {
                    "current_datetime": (
                        error.log_time.strftime('%Y-%m-%d %H:%M:%S')
                        if isinstance(error.log_time, datetime)
                        else error.log_time
                    ),
                    "error_code": error.log_level,
                    "massage": error.message,
                }
                for error in errors
            ]

        else:
            error_data = [
                {
                    "current_datetime": (
                        error.current_datetime.strftime('%Y-%m-%d %H:%M:%S')
                        if isinstance(error.current_datetime, datetime)
                        else error.current_datetime
                    ),
                    "error_code": error.error_code,
                    "massage": error.massage,
                }
                for error in errors
            ]

        # Return JSON if this is an AJAX request
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify(error_data)

    except Exception as e:
        session.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        session.close()
    return render_template('errorlog.html', today_errors=error_data)





@app.route('/account-values')
@login_required
def account_values_page():
    return render_template('account-values.html')

################################################################################

# for portfolio analytics

# calendar.setfirstweekday(calendar.MONDAY)
# @app.route('/HeatMapPlot', methods=['GET', 'POST'])
# @login_required
# def index_new():
#     # year = None
#     # month = None
#     selected_filter = request.args.get("algo_filter", "All")
   
#     year = request.args.get('year', type=int)
#     month = request.args.get('month', type=int)
#     today = datetime.today()
#     # print(f'year : {year} | month : {month} | today : {today}')


#     if not year or not month:
#         year = today.year
#         month = today.month
#         # print(f'after if condition : year | month ; {year}| {month}')
#     current_date = datetime(year, month, 1)
#     # print('current date' , current_date)
#     # Prepare calendar matrix
#     month_matrix = calendar.monthcalendar(year, month)
#     calendar_matrix = []
#     for week in month_matrix:
#         week_dates = []
#         for day in week:
#             if day == 0:
#                 week_dates.append(None)
#             else:
#                 week_dates.append(datetime(year, month, day))
#         calendar_matrix.append(week_dates)

#     summary,percent_summary = fetch_summary_from_db(selected_filter = selected_filter)
    

#     # Previous and next month
#     prev_month_date = current_date - timedelta(days=1)
#     next_month_date = current_date + timedelta(days=32)
#     prev_month = prev_month_date.month
#     prev_year = prev_month_date.year
#     next_month = next_month_date.month
#     next_year = next_month_date.year

#     # Filter only the days in the current month
#      # Filter and build cumulative PnL list
#     labels = []
#     cumulative_data = []
#     cumulative_sum = 0

#     for dt, pnl in sorted(summary.items()):
#         try:
#             parsed_dt = datetime.strptime(dt, '%Y-%m-%d')
#             if parsed_dt.year == year and parsed_dt.month == month:
#                 labels.append(parsed_dt.strftime('%d-%b'))
#                 cumulative_sum += pnl
#                 cumulative_data.append(round(cumulative_sum, 2))
#         except Exception as e:
#             print(f"Skipping invalid date {dt}: {e}")


#     ## fetch the metrix
#     row = fetch_monthly_data(year = year, month = month , selected_filter = selected_filter)

    
#     metric = calculate_pnl_metrics(row)
#     ## for filter algo name 
#     algo_list_name = [v['strategy_name'] for v in STRATEGY_MAPPING.values()]
#     return render_template(
#         'portfolio_analytics.html',
#         algo_list=algo_list_name,
#         selected_filter=selected_filter,
#         summary=summary,
#         percent_summary=percent_summary,
#         calendar_matrix=calendar_matrix,
#         current_date=current_date,
#         prev_month=prev_month,
#         prev_year=prev_year,
#         next_month=next_month,
#         next_year=next_year,
#         chart_labels=labels,
#         cumulative_data=cumulative_data,
#         total_net_pnl=float(metric.get("Total_net_pnl", 0)),
#         total_pnl=float(metric.get("Total PnL", 0)),
#         win_rate= float(metric.get("Win Rate (%)", 0)),
#         highest_profit= float(metric.get("Highest Profit", 0)),
#         highest_loss= float(metric.get("Highest Loss", 0)),
#         sharpe = float(metric.get("Sharpe Ratio", 0)),
#         sortino =  float(metric.get("Sortino Ratio", 0))
#     )
calendar.setfirstweekday(calendar.MONDAY)

@app.route('/HeatMapPlot', methods=['GET', 'POST'])
@login_required
def index_new():
    print("\n===== /HeatMapPlot called =====")

    selected_filter = request.args.get("algo_filter", "All")
    selected_filter = request.args.get("algo_filter", "All")
    year = request.args.get('year', type=int)
    month = request.args.get('month', type=int)
    today = datetime.today()

    print(f"Incoming params -> year: {year}, month: {month}, algo_filter: {selected_filter}")
    print("\n=== [HeatMapPlot DEBUG START] ===")
    print(f"INPUT -> Selected Filter : {selected_filter}")
    print(f"INPUT -> Request Args -> year: {year}, month: {month}")
    print(f"INPUT -> Today's Date   : {today}")

    if not year or not month:
        year = today.year
        month = today.month
        print(f"Defaulting to current -> year: {year}, month: {month}")

        print(f"-> Defaulted to current year/month: {year}-{month}")

    current_date = datetime(year, month, 1)

    print(f"Derived Current Date   : {current_date}")

    # Prepare calendar matrix
    month_matrix = calendar.monthcalendar(year, month)
    print(f"Derived Month Matrix (raw) : {month_matrix}")

    calendar_matrix = []
    for week in month_matrix:
        week_dates = []
        for day in week:
            if day == 0:
                week_dates.append(None)
            else:
                week_dates.append(datetime(year, month, day))
        calendar_matrix.append(week_dates)

    print("Derived Calendar Matrix (datetime objects):")
    for w in calendar_matrix:
        print([d.strftime("%Y-%m-%d") if d else None for d in w])

    # Fetch summary from DB
    summary, percent_summary = fetch_summary_from_db(selected_filter=selected_filter ,month = month , year = year)
    print(f"DB OUTPUT -> Summary (PnL by date): {summary}")
    print(f"DB OUTPUT -> Percent Summary       : {percent_summary}")
    print("Derived Calendar Matrix (datetime objects):")
    for w in calendar_matrix:
        print([d.strftime("%Y-%m-%d") if d else None for d in w])

    # Fetch summary from DB
    summary, percent_summary = fetch_summary_from_db(selected_filter=selected_filter)
    print(f"DB OUTPUT -> Summary (PnL by date): {summary}")
    print(f"DB OUTPUT -> Percent Summary       : {percent_summary}")

    # Previous and next month
    prev_month_date = current_date - timedelta(days=1)
    next_month_date = current_date + timedelta(days=32)
    prev_month, prev_year = prev_month_date.month, prev_month_date.year
    next_month, next_year = next_month_date.month, next_month_date.year
    print(f"Derived Prev Month-Year : {prev_month}-{prev_year}")
    print(f"Derived Next Month-Year : {next_month}-{next_year}")

    today = datetime.today().date()  # strip time part
    yesterday = today - timedelta(days=1)   # take 1 day before today
    start_date = datetime(year, month, 1).date()

    if month == 12:
        last_day = datetime(year + 1, 1, 1).date() - timedelta(days=1)
    else:
        last_day = datetime(year, month + 1, 1).date() - timedelta(days=1)

    # stop at today if current month, otherwise last_day
    end_date = min(yesterday, last_day)


    labels = []
    cumulative_data = []
    cumulative_sum = 0
    started = False  # Track if we have encountered first record

    loop_date = start_date  # use separate variable for looping
    while loop_date <= end_date:
        date_str = loop_date.strftime('%Y-%m-%d')
        labels.append(loop_date.strftime('%d-%b'))

        if date_str in summary:
            cumulative_sum += summary[date_str]
            started = True
        
        cumulative_data.append(round(cumulative_sum if started else 0, 2))

        loop_date += timedelta(days=1)

    print(f"Derived Labels: {labels}")
    print(f"Derived Cumulative Data: {cumulative_data}")
    started = False

    loop_date = start_date
    while loop_date <= end_date:
        date_str = loop_date.strftime('%Y-%m-%d')
        labels.append(loop_date.strftime('%d-%b'))

        if date_str in summary:
            print(f"Loop -> Adding {summary[date_str]} for {date_str}")
            cumulative_sum += summary[date_str]
            started = True
        else:
            print(f"Loop -> No PnL for {date_str}, cumulative stays {cumulative_sum}")

        cumulative_data.append(round(cumulative_sum if started else 0, 2))
        loop_date += timedelta(days=1)

    print(f"Derived Labels: {labels}")
    print(f"Derived Cumulative Data: {cumulative_data}")

    # Fetch metrics for the month
    row = fetch_monthly_data(year=year, month=month, selected_filter=selected_filter)
    # Fetch monthly row data
    row = fetch_monthly_data(year=year, month=month, selected_filter=selected_filter)
    print(f"DB OUTPUT -> Monthly Row Data: {row}")

    # Calculate metrics
    metric = calculate_pnl_metrics(row)

    print("Summary size:", len(summary))
    print("Labels:", labels)
    print("Cumulative data:", cumulative_data)
    print("Metrics calculated:", metric, "\n")

    # Strategy names
    algo_list_name = [v['strategy_name'] for v in STRATEGY_MAPPING.values()]

    return render_template(
        'portfolio_analytics.html',
        algo_list=algo_list_name,
        selected_filter=selected_filter,
        summary=summary,
        percent_summary=percent_summary,
        calendar_matrix=calendar_matrix,
        current_date=current_date,
        prev_month=prev_month,
        prev_year=prev_year,
        next_month=next_month,
        next_year=next_year,
        chart_labels=labels,
        cumulative_data=cumulative_data,
        total_net_pnl=float(metric.get("Total_net_pnl", 0)),
        total_pnl=float(metric.get("Total PnL", 0)),
        win_rate=float(metric.get("Win Rate (%)", 0)),
        highest_profit=float(metric.get("Highest Profit", 0)),
        highest_loss=float(metric.get("Highest Loss", 0)),
        sharpe=float(metric.get("Sharpe Ratio", 0)),
        sortino=float(metric.get("Sortino Ratio", 0)),
    )


    print(f"Derived Algo List Names: {algo_list_name}")

    # Final payload — keep datetime objects for Jinja!
    final_payload = {
        "algo_list": algo_list_name,
        "selected_filter": selected_filter,
        "summary": summary,
        "percent_summary": percent_summary,
        "calendar_matrix": calendar_matrix,  # keep datetime
        "current_date": current_date,        # keep datetime
        "prev_month": prev_month,
        "prev_year": prev_year,
        "next_month": next_month,
        "next_year": next_year,
        "chart_labels": labels,
        "cumulative_data": cumulative_data,
        "total_net_pnl": float(metric.get("Total_net_pnl", 0)),
        "total_pnl": float(metric.get("Total PnL", 0)),
        "win_rate": float(metric.get("Win Rate (%)", 0)),
        "highest_profit": float(metric.get("Highest Profit", 0)),
        "highest_loss": float(metric.get("Highest Loss", 0)),
        "sharpe": float(metric.get("Sharpe Ratio", 0)),
        "sortino": float(metric.get("Sortino Ratio", 0)),
    }

    # Print final payload safely
    print("=== FINAL PAYLOAD to template ===")
    for k, v in final_payload.items():
        if isinstance(v, datetime):
            print(f"{k}: {v.strftime('%Y-%m-%d')}")
        elif isinstance(v, list) and v and isinstance(v[0], list):
            print(f"{k}: [[{', '.join(d.strftime('%Y-%m-%d') if d else 'None' for d in w)}] for w in ...]")
        else:
            print(f"{k}: {v}")
    print("=== [HeatMapPlot DEBUG END] ===\n")

    return render_template('portfolio_analytics.html', **final_payload)




@app.route('/set_frequency', methods=['POST'])
@login_required
def set_frequency():
    print("\n=== [set_frequency DEBUG START] ===")

    # Input payload
    data = request.get_json()
    print("\n===== /set_frequency called =====")
    print("Raw incoming data:", data)
    print(f"INPUT Payload: {data}")

    frequency = data.get("frequency")
    start_date = data.get("start_date")
    end_date = data.get("end_date")
    quarter = data.get("quarter")
    selected_filter = data.get("algo_filter", "All")
    print(f"Resolved params -> frequency: {frequency}, start_date: {start_date}, "
          f"end_date: {end_date}, quarter: {quarter}, algo_filter: {selected_filter}")

    print('selected filter' , selected_filter)
    # ✅ Return for other frequencies (Monthly, Quarterly, Yearly)
    rows_data =fetch_data_frequency_wise(frequency = frequency, start_date=start_date, end_date=end_date , quarter = quarter ,selected_filter = selected_filter )
    metric = calculate_pnl_metrics(rows_data)
    print("Calculated metrics:", metric)
    return jsonify({
            "total_net_pnl" : float(metric.get("Total_net_pnl", 0)),
            "total_pnl": float(metric.get("Total PnL", 0)),
            "win_rate": float(metric.get("Win Rate (%)", 0)),
            "highest_profit": float(metric.get("Highest Profit", 0)),
            "highest_loss": float(metric.get("Highest Loss", 0)),
            "sharpe": float(metric.get("Sharpe Ratio", 0)),
            "sortino": float(metric.get("Sortino Ratio", 0)),
            "lables" : metric.get('lables'),
            "cumulative_data" : metric.get('cumulative_data')
        })

    # Final JSON payload
    final_payload = {
        "total_net_pnl": float(metric.get("Total_net_pnl", 0)),
        "total_pnl": float(metric.get("Total PnL", 0)),
        "win_rate": float(metric.get("Win Rate (%)", 0)),
        "highest_profit": float(metric.get("Highest Profit", 0)),
        "highest_loss": float(metric.get("Highest Loss", 0)),
        "sharpe": float(metric.get("Sharpe Ratio", 0)),
        "sortino": float(metric.get("Sortino Ratio", 0)),
        "lables": metric.get("lables"),  # spelling preserved from your code
        "cumulative_data": metric.get("cumulative_data")
    }

    print("=== FINAL PAYLOAD to return (JSON) ===")
    for k, v in final_payload.items():
        print(f"{k}: {v}")
    print("=== [set_frequency DEBUG END] ===\n")

    return jsonify(final_payload)






"""STRATEGY MAPPING FOR CONTROLLER PART """


@app.route('/get-strategy-mapping', methods=['GET'])
def get_strategy_mapping():

    strategy_mapping = deepcopy(STRATEGY_MAPPING)

    # Fetch only active strategies from the database
    active_strategies = Strategy.query.filter_by(status=True).all()  # Fetch all active strategies
    # Fetch Detail of strategy
    print("\n--- Active Strategies Raw ---")
    for s in active_strategies:
        print(s.__dict__)

    instrument_lookup = {str(s.strategy_id): str(s.instrument) for s in active_strategies}
    execution_order_loopup = {str(s.strategy_id): str(s.execution_setting) for s in active_strategies}
    quantity_lookup = {str(s.strategy_id): int(s.quantity) for s in active_strategies}
    long_slippage_lookup = {str(s.strategy_id): int(s.long_slippage) for s in active_strategies}
    short_slippage_lookup = { str(s.strategy_id): int(s.short_slippage) for s in active_strategies}
    backend_status_lookup = { str(s.strategy_id): str(s.backend_status) for s in active_strategies}
    # quantity_lookup = {str(s.strategy_id): s.quantity for s in active_strategies}
    # slippage_lookup ={str(s.strategy_id): s.slippage for s in active_strategies}
    print("quantity_lookup",quantity_lookup)
    print("long slippage lookup",long_slippage_lookup )
    print("short slippage lookup", short_slippage_lookup)
    # Merge active strategy info with hardcoded definitions
    for sid in strategy_mapping:
        if sid in quantity_lookup:
            strategy_mapping[sid]['status'] = "Active"
            strategy_mapping[sid]['instrument_lookup'] = instrument_lookup[sid]
            strategy_mapping[sid]['execution_order_loopup'] = execution_order_loopup[sid]
            strategy_mapping[sid]['quantity'] = quantity_lookup[sid]
            strategy_mapping[sid]['long_slippage'] = long_slippage_lookup[sid]
            strategy_mapping[sid]['short_slippage'] = short_slippage_lookup[sid]
            strategy_mapping[sid]['backend_status_lookup'] = backend_status_lookup[sid]
        else:
            strategy_mapping[sid]['status'] = "Inactive"
            strategy_mapping[sid]['quantity'] = 0
            strategy_mapping[sid]['slippage'] = 0


        print(f"Processing strategy ID {sid}:")
        print(f"Name: {strategy_mapping[sid]['strategy_name']}, "
              f"Status: {strategy_mapping[sid]['status']}, "
              f"Quantity: {strategy_mapping[sid]['quantity']}")

    return jsonify(strategy_mapping)




# STRATEGY FORM HANDLER


from sqlalchemy import inspect
from datetime import datetime
import threading

def handle_strategy_form(form_data):
    """Handles adding a new strategy"""
    print(f"Received form data: {form_data}")  # Debugging 
    try:
        strategy_id = form_data.get('strategy')
        quantity = form_data.get('quantity')  # Fetch quantity from form
        long_slippage = form_data.get('long_slippage')
        short_slippage = form_data.get('short_slippage')
        
        quantity = int(quantity)  # Convert to integer
        long_slippage = int(long_slippage)
        short_slippage = int(short_slippage)
        strategy_info = STRATEGY_MAPPING.get(str(strategy_id))


        if not strategy_info:
            raise ValueError(f"Invalid strategy ID: {strategy_id}")

        strategy_name = strategy_info['strategy_name']
        instrument = strategy_info['instrument']
        execution_setting = strategy_info['execution_order']

        
        if not strategy_id or not instrument or not execution_setting or not quantity:
            raise ValueError("All fields are required for the strategy.")

        strategy_id = int(strategy_id)  # Convert to integer
        quantity = int(quantity)  # Convert to integer
        # strategy_name = STRATEGY_MAPPING.get(str(strategy_name))  # Ensure key is string

        if strategy_name is None:
            raise ValueError("Invalid strategy ID provided.")

        # ✅ Check if this strategy is already running
        existing_running_strategy = Strategy.query.filter_by(strategy_id=strategy_id, status=True).first()

        if existing_running_strategy:
            flash(f"❌ Strategy '{strategy_name}' is already running. Cannot start another instance.", 'error')
            return  # 🚨 Stop execution if already running
        print("This is sent inside    $$$$$$$$$$$$$$$",strategy_id, strategy_name, instrument, execution_setting, quantity, )
        # ✅ Start algo asynchronously and store PID
        algo_started = AlgoManager.start_algo(strategy_id, strategy_name, instrument, execution_setting, quantity, long_slippage, short_slippage)

        flash(f"Strategy '{strategy_name}' added successfully.", 'success')
    
    except ValueError as ve:
        db.session.rollback()
        print(f"❌ Validation Error: {ve}")  # Debugging
        flash(f"Validation error: {ve}", 'error')

    except Exception as e:
        db.session.rollback()
        print(f"❌ Unexpected Error: {e}")  # Debugging
        flash('Failed to save strategy. Please try again later.', 'error')
        app.logger.error(f"Error processing strategy: {e}")



def handle_macro_order_form(form_data, valid_instruments):
    """Handles adding a new macro order"""
    instrument = form_data.get('instrument')
    max_quantity = form_data.get('max_quantity')

    if not instrument or not max_quantity:
        raise ValueError("All fields are required for the macro order.")

    if instrument not in valid_instruments:
        flash(f"{instrument} is not a valid instrument for Macro_Order.", 'error')
        return

    app.logger.info(f"Adding Macro Order: Instrument={instrument}, Max Quantity={max_quantity}")

    new_macro_order = MacroController(instrument=instrument, max_quantity=int(max_quantity))

    try:
        db.session.add(new_macro_order)
        db.session.commit()
        flash(f"Macro Order for {instrument} added successfully.", 'success')
    except Exception as e:
        db.session.rollback()
        app.logger.error(f"Error saving macro order: {e}")
        flash('Failed to save macro order. Please try again later.', 'error')


def update_macro_order(form_data):
    """Handles updating an existing macro order"""
    macro_id = form_data.get('macro_id')
    max_quantity = form_data.get('update_max_quantity')

    if not macro_id or not max_quantity:
        raise ValueError("All fields are required for the update.")

    app.logger.info(f"Updating Macro Order ID {macro_id} to Max Quantity={max_quantity}")

    macro_order = MacroController.query.get(macro_id)
    if macro_order:
        macro_order.max_quantity = int(max_quantity)
        try:
            db.session.commit()
            flash('Macro Order updated successfully!', 'success')
        except Exception as e:
            db.session.rollback()
            app.logger.error(f"Error updating macro order: {e}")
            flash('Failed to update macro order. Please try again later.', 'error')
    else:
        flash('Macro Order not found.', 'error')


def fetch_active_data(valid_instruments):
    """Fetches active strategies and Macro_Order"""
    try:
        # Fetch all strategies that are active (status=True)
        strategies = Strategy.query.filter_by(status=True).all()
        print(f"Fetched strategies: {strategies}")  # Debugging: Print the fetched strategies
        
        # If there are strategies, we proceed
        if strategies:
            active_strategy_ids = [s.strategy_id for s in strategies]  # Extracting strategy IDs
            print(f"Active Strategy IDs fetched: {active_strategy_ids}")  # Debugging: Print active strategy IDs
        else:
            print("No active strategies found.")
            active_strategy_ids = []  # Empty list if no active strategies
        
        # Fetch all Macro_Order
        macro_orders = MacroController.query.all()
        # Optional: Sort Macro_Order based on valid_instruments order
        macro_orders.sort(key=lambda x: valid_instruments.index(x.instrument))
        
        print(f"Fetched Macro_Order: {macro_orders}")  # Debugging: Print the fetched Macro_Order

    except Exception as e:
        app.logger.error(f"Error fetching data: {e}")
        active_strategy_ids = []
        macro_orders = []

    return active_strategy_ids, macro_orders





# Macro and Strategy Controller
@app.route('/controller', methods=['GET', 'POST'])
@login_required
def controller():
    valid_instruments = ['ZB', 'ZN', 'ZF', 'ZT']

    # Fetch user permission
    permission = Permission.query.filter_by(user_id=current_user.id).first()
    user_role = 'view-only' if permission and permission.view_only else 'full-access'
    print(f"Keys in request.form: {list(request.form.keys())}")  
    print(f"'strategy' in request.form: {'strategy' in request.form}")
    if request.method == 'POST':

        print("\n=== Incoming POST Request ===")
        print("Raw Request Data:", request.data)
        print("Form Data:", request.form)
        print("JSON Data:", request.get_json())
        print("============================\n")


        print(f"Keys in request.form: {list(request.form.keys())}")  
        print(f"'strategy' in request.form: {'strategy' in request.form}")
        print(f"Request JSON Data: {request.get_json()}")  # Log the incoming JSON data

    
        app.logger.info(f"Raw Request Data: {request.data}")
        app.logger.info(f"Form Data: {request.form}")
        app.logger.info(f"JSON Data: {request.get_json()}")
        if user_role == 'view-only':
            flash('You do not have permission to modify data.', 'error')
            return redirect(url_for('controller'))

        try:

            data = request.get_json()
            print("Data is ",data)
                        
            if data and 'strategy' in data:  # Ensure the 'strategy' exists in the JSON payload
                handle_strategy_form(data)  # Pass the JSON data directly
                print("Received data:", data)
                app.logger.info("Strategy key found in request JSON. Calling handle_strategy_form()")

            elif 'stop_strategy' in request.form:
                strategy_id = request.form.get('stop_strategy')
                print("Stopping Algo with strategy_id",strategy_id)
                AlgoManager.stop_algo(strategy_id)
                # flash(f"Strategy '{strategy_id}' stopped.", 'success')

            elif 'max_quantity' in request.form:
                handle_macro_order_form(request.form, valid_instruments)
            
            elif 'update_max_quantity' in request.form:
                update_macro_order(request.form)

        except ValueError as ve:
            app.logger.warning(f"Validation error: {ve}")
            flash(str(ve), 'error')
        except Exception as e:
            app.logger.error(f"Error processing request: {e}")
            flash('Failed to save data. Please try again later.', 'error')

    # Fetch data after handling form submission
    
    strategies, macro_orders = fetch_active_data(valid_instruments)
    for s in strategies:
        print("strategy details are",s)
        # print(f"Strategy: DB ID={s.id}, strategy_id={s.strategy_id}, name={s.strategy_name}, status={s.status}")

    return render_template('controller.html', strategies=strategies, macro_orders=macro_orders, valid_instruments=valid_instruments, user_role=user_role, strategy_mapping = STRATEGY_MAPPING)




# This is the route where strategy ID is passed as part of the URL
@app.route('/stop_strategy/<int:strategy_id>', methods=['POST'])
@login_required
def stop_strategy_by_id(strategy_id):
    permission = Permission.query.filter_by(user_id=current_user.id).first()
    user_role = 'view-only' if permission and permission.view_only else 'full-access'
    if user_role == 'view-only':
        return jsonify({'message': 'You do not have permission to stop strategies.'}), 403

    try:
        print(f"🔴 Stopping Strategy with ID: {strategy_id}")  # Debugging
        # flash(f"Strategy '{strategy_id}' stopped.", 'success')
        AlgoManager.stop_algo(strategy_id)
        return jsonify({'message': f"Strategy '{strategy_id}' stopped successfully."})
    except Exception as e:
        app.logger.error(f"Error stopping strategy: {e}")
        return jsonify({'message': 'Error stopping strategy.'}), 500







@app.route('/contract_details', methods=['GET', 'POST'])
@login_required  # Ensures the user is logged in
def contract_details():
    if request.method == 'POST':
        # Get form data
        symbol = request.form['symbol']
        sec_type = request.form['sec_type']
        exchange = request.form['exchange']
        currency = request.form['currency']
        notice_day = request.form['notice_day']
        next_notice_day = request.form.get('next_notice_day')
        expiry = request.form['expiry']
        expiry_day_historical_ltp = request.form.get('expiry_day_historical_ltp')
        contract_details = request.form.get('ContractDetails')
        contract_multiplier = request.form['ContractMultiplier']


        # Validate form data (add any other necessary checks)
        if not symbol or not sec_type or not exchange or not currency or not notice_day or not expiry:
            flash('All required fields must be filled out!', 'danger')
            return redirect(url_for('contract_details'))

        # Create a new contract details entry
        new_contract = ContractDetails(
            symbol=symbol,
            sec_type=sec_type,
            exchange=exchange,
            currency=currency,
            notice_day=notice_day,
            next_notice_day=next_notice_day,
            expiry=expiry,
            expiry_day_historical_ltp=expiry_day_historical_ltp,
            ContractDetails=contract_details,
            contract_multiplier = contract_multiplier
        )

        # Add to the database
        db.session.add(new_contract)
        db.session.commit()

        flash('Contract details added successfully!', 'success')
        return redirect(url_for('contract_details'))  # Redirect back to the same page after success

    # Query all contract details from the database to display on the page
    contracts = ContractDetails.query.all()
    return render_template('contract_details.html', contracts=contracts)

# ALGO STATUS PAGE

def get_strategy_logs(strategy_name):
    # Navigate from fi_trading_dashboard → fi_trading
    base_dir = Path(__file__).resolve().parents[1]

    # Define both possible paths
    logs_dir_testing = base_dir / 'fi_trading_algo' / strategy_name / 'logs'
    logs_dir_live = base_dir / strategy_name / 'logs_live'

    # Check which one exists
    if logs_dir_testing.exists():
        logs_dir = logs_dir_testing
        print(f"📂 Logs found in TESTING path: {logs_dir}")
    elif logs_dir_live.exists():
        logs_dir = logs_dir_live
        print(f"📂 Logs found in LIVE path: {logs_dir}")
    else:
        print(f"❌ Logs directory not found for strategy: {strategy_name}")
        return []

    # Return sorted log file names
    return sorted([f.name for f in logs_dir.glob('log_*.log')], reverse=True)


@app.route('/algo_status')
@login_required
def algo_status():
    print("🔍 Accessed /algo_status route")
    
    strategy_mapping = deepcopy(STRATEGY_MAPPING)
    print(f"📋 Strategy Mapping Loaded: {strategy_mapping.keys()}")  # print strategy IDs

    strategy_data = []

    for key, meta in strategy_mapping.items():
        print(f"\n➡️ Processing strategy ID: {key}, Name: {meta['strategy_name']}")

        logs = get_strategy_logs(meta['strategy_name'])
        print(f"📝 Logs fetched for {meta['strategy_name']} (Last {len(logs)} lines):")
        for line in logs[-10:]:  # Print last 3 lines only to keep console clean
            print(f"   {line.strip()}")

        strategy_data.append({
            'id': key,
            'strategy_name': meta['strategy_name'],
            'logs': logs
        })

    print("✅ Finished collecting all strategy data.")
    return render_template('algo_status.html', strategies=strategy_data)


def generate(log_path, mode="deep"):
    with open(log_path, 'r') as f:
        if mode == "live":
            # Seek to last 10 lines
            lines = f.readlines()
            for line in lines[-10:]:
                yield f"data: {line}\n\n"
        else:
            # Full file
            for line in f:
                yield f"data: {line}\n\n"

        # Then stream new lines
        while True:
            line = f.readline()
            if line:
                yield f"data: {line}\n\n"
            else:
                time.sleep(0.5)


from flask import send_file, abort
from pathlib import Path

from flask import Response, stream_with_context
BASE_LOG_DIR = Path('/home/ubuntu/fi_trading/fi_trading_algo')

@app.route('/stream_log/<strategy>/<filename>')
def stream_log(strategy, filename):
    log_path = BASE_LOG_DIR / strategy / 'logs' / filename
    print(f"📁 Looking for log file at: {log_path}")
    if log_path.exists():
        return send_file(log_path, as_attachment=True)
    else:
        return abort(404, description=f"Log file not found: {log_path}")
    
        








@app.route('/update_macro_order/<int:macro_id>', methods=['POST'])
def update_macro_order(macro_id):
    try:
        macro = MacroController.query.get_or_404(macro_id)

        # Get new quantities from the form
        # min_quantity = request.form.get('min_quantity')
        max_quantity = request.form.get('max_quantity')

        # Update quantities
        # macro.min_quantity = min_quantity
        macro.max_quantity = max_quantity
        macro.timestamp = import_dubai_time()  # Update timestamp when quantities change
        
        db.session.commit()
        flash('Macro Order updated successfully!', 'success')
    except Exception as e:
        app.logger.error(f"Error updating macro order: {e}")
        flash('Failed to update Macro Order. Please try again later.', 'error')

    return redirect(url_for('controller'))



def is_instrument_allowed(instrument):
    existing_order = MacroController.query.filter_by(instrument=instrument, status='active').first()
    if existing_order:
        flash('New addition is not allowed in Macro Controller.', 'error')
        return False  # Return False if new addition is not allowed
    return True  # Allow addition if no active order exists





## DashBoard soft Restart 
@app.route('/restart')
def restart_dashboard():
    user_permission_list = ['Anish', 'abhisar', 'eanand']
    try:
        user_name = current_user.username
        if user_name not in user_permission_list:
            return 'You do not have permission to restart the Dashboard', 403

        ip_address = request.remote_addr
        if request.headers.getlist("X-Forwarded-For"):
            ip_address = request.headers.getlist("X-Forwarded-For")[0]

        restart_log = RestartLog(ip_address=ip_address, user_name=user_name, restart_type='Restart Dashboard', timestamp=import_dubai_time())
        db.session.add(restart_log)
        try:
            db.session.commit()
        except Exception:
            db.session.rollback()

        # Dynamically get the current working directory
        project_dir = os.path.dirname(os.path.abspath(__file__))
        log_dir = os.path.join(project_dir, 'logs')

        # Ensure logs directory exists
        if not os.path.exists(log_dir):
            os.makedirs(log_dir)

        log_file = os.path.join(log_dir, 'restart.log')
        error_log_file = os.path.join(log_dir, 'restart_error.log')

        # Immediately return response to client
        def run_restart_script():
            try:
                with open(log_file, "a", buffering=1) as log:
                    log.write("Restart script started...\n")
                    subprocess.call(["/bin/bash", "/home/ubuntu/fi_start.sh"], stdout=log, stderr=log)
                    log.write("Restart script finished.\n")
            except Exception as e:
                with open(error_log_file, "a") as err_log:
                    err_log.write(f"Error during restart: {str(e)}\n")

        threading.Thread(target=run_restart_script).start()

        return '', 200

    except Exception as e:
        print(f"Unexpected error: {str(e)}")
        return f"An error occurred: {str(e)}", 500




## Hard Restart PC
@app.route('/restart_pc')
def restart_dashboard_pc():
    user_permission_list = ['Anish', 'abhisar', 'eanand']
    
    try:
        # Get the current username
        user_name = current_user.username
        
        # Check if the user has permission to restart the PC
        if user_name not in user_permission_list:
            return 'You do not have permission to restart the PC', 403  # Return 403 Forbidden if the user is unauthorized
        
        ip_address = request.remote_addr  # Get the client's IP address
        if request.headers.getlist("X-Forwarded-For"):
            ip_address = request.headers.getlist("X-Forwarded-For")[0]

        # Log the restart type
        restart_type = 'Hard Restart'

        # Log information into the database
        restart_log = RestartLog(
            ip_address=ip_address,
            user_name=user_name,
            restart_type=restart_type,
            timestamp=import_dubai_time()
        )
        db.session.add(restart_log)

        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()  # Rollback in case of error
            return f"Error while committing the log to the database: {str(e)}", 500

        # Dynamically get the current working directory
        project_dir = os.path.dirname(os.path.abspath(__file__))
        log_dir = os.path.join(project_dir, 'logs')

        # Ensure logs directory exists
        if not os.path.exists(log_dir):
            os.makedirs(log_dir)

        # Define log file paths
        log_file = os.path.join(log_dir, 'hard_restart_pc.log')
        error_log_file = os.path.join(log_dir, 'hard_restart_pc_error.log')

        # Immediately return response to the client
        def run_restart_script():
            try:
                with open(log_file, "a", buffering=1) as log:
                    log.write(f"Restart script started by user {user_name} from IP {ip_address}...\n")
                    log.write(f"Attempting to restart the PC...\n")
                    
                    # Path to the restart script
                    restart_script_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config', 'restart_ubuntu.sh')

                    # Ensure the script is executable
                    os.chmod(restart_script_path, 0o755)

                    # Run the restart script and capture output
                    subprocess.call([restart_script_path], stdout=log, stderr=log)

                    log.write("Restart script finished.\n")
            except Exception as e:
                with open(error_log_file, "a") as err_log:
                    err_log.write(f"Error during restart process: {str(e)}\n")

        # Run the restart script in a separate thread
        threading.Thread(target=run_restart_script).start()

        return '', 200  # Return success immediately

    except Exception as e:
        print(f"Unexpected error: {str(e)}")
        return f"An unexpected error occurred: {str(e)}", 500



# Log IP address before each request
@app.before_request
def log_ip():
    ip_address = request.remote_addr  # Get the client's IP address
    
    # In case your app is behind a proxy (e.g., Nginx, Heroku), use the X-Forwarded-For header
    if request.headers.getlist("X-Forwarded-For"):
        ip_address = request.headers.getlist("X-Forwarded-For")[0]

    # Check if the IP address already exists in the AccessLog table
    existing_log = AccessLog.query.filter_by(ip_address=ip_address).first()

    if existing_log:
        # If the IP address exists, just update the timestamp
        existing_log.timestamp = import_dubai_time()  # Update timestamp
    else:
        # If the IP doesn't exist, create a new AccessLog entry
        access_log = AccessLog(ip_address=ip_address)
        db.session.add(access_log)

    try:
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        app.logger.error(f"Error logging IP: {e}")













# Table Creation
with app.app_context():
    # db.drop_all()
    db.create_all() # This will create all tables if they do not exist.
    


# For live candlestick chart 
@app.route('/candlestick')
@login_required
def candlestick():
    # return render_template('embed_dash.html')
    return render_template('orderplace.html')


# Run another program of # historical data save and real time ltp in another thread
def run_subprocess_in_thread(script_name):
    def target():
        try:
            print(f"🚀 Starting subprocess: {script_name}")
            script_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), script_name)
            process = subprocess.Popen(
                ['python3', script_path],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )

            # Read stdout and stderr concurrently
            def stream_output(stream, prefix):
                for line in iter(stream.readline, ''):
                    if line:
                        print(f"[{script_name} {prefix}] {line.strip()}")

            threading.Thread(target=stream_output, args=(process.stdout, 'stdout'), daemon=True).start()
            threading.Thread(target=stream_output, args=(process.stderr, 'stderr'), daemon=True).start()

            process.wait()
            print(f"✅ Subprocess {script_name} exited with code {process.returncode}")
        except Exception as e:
            print(f"❌ Failed to run {script_name}: {e}")

    thread = threading.Thread(target=target, daemon=True)
    thread.start()


# Account Controller
@app.route('/create_account', methods=['GET', 'POST'])
def create_account():
    if request.method == 'POST':
        # Get form data
        name = request.form['name']
        email = request.form['email']
        mobile = request.form.get('mobile')  # Mobile is optional
        trading_account_name = request.form['trading_account_name']
        username = request.form['username']
        password = request.form['password']
        
        # Check if all required fields are filled
        if not name or not email or not trading_account_name or not username or not password:
            flash('All fields are required!', 'danger')
            return redirect(url_for('create_account'))
        
        # Check if username or email already exists in the database
        existing_user = new_account_controller.query.filter(
            (new_account_controller.email == email) | (new_account_controller.username == username)
        ).first()
        
        if existing_user:
            flash('Username or Email already taken!', 'danger')
            return redirect(url_for('create_account'))
        
        # Create new account object
        new_user = new_account_controller(
            name=name,
            email=email,
            mobile=mobile,
            trading_account_name=trading_account_name,
            username=username,
            password=password
        )
        
        # Hash password before saving
        new_user.set_password(password)
        
        # Save to the database
        db.session.add(new_user)
        db.session.commit()
        
        flash('Account successfully created!', 'success')
        return redirect(url_for('login'))  # You can change this to redirect to login page after registration
    
    return render_template('create_new_account.html')  # Render the form page


# for price volume distibution

@app.route('/get_last_user_session')
def get_last_user_session():
    try:
        user_name = current_user.username
        # print(f'user name ---------- : {user_name}')
        existing_record = UserSessionVolumeDistribution.query.filter_by(user=user_name).first()
        
        
        if existing_record:
            # print('Fetched record:', existing_record)
            time.sleep(2)
            session_val = existing_record.session_country
            # print(f"session_country raw value: '{session_val}'")
            return jsonify({"session": session_val})
        else:
            print('No record found for user:', user_name)
            return jsonify({"session": None})
    except Exception as e:
        print("Error fetching last session:", e)
        return jsonify({"session": None})





@app.route('/get_charts', methods=['POST'])
def get_charts():
    try:
        data = request.get_json()
        session_selected = data.get("session")
        custom_start = data.get("custom_start")
        custom_end = data.get("custom_end")
        user_name = current_user.username

        # 🟡 UPDATE existing or create one session record per user
        existing = UserSessionVolumeDistribution.query.filter_by(user=user_name).first()
        if existing:
            existing.session_country = session_selected
        else:
            existing = UserSessionVolumeDistribution(
                user=user_name,
                session_country=session_selected
            )
            db.session.add(existing)
        db.session.commit()

        engine = create_db_engine()
        if session_selected == 'custom' and custom_start and custom_end:
            charts = generate_all_charts_for_session(engine, session_selected, custom_start, custom_end)
        elif session_selected in ['asia', 'london', 'us']:
            charts = generate_all_charts_for_session(engine, session_selected)
        else:
            charts = {}

        return jsonify(charts)
    except Exception as e:
        print("Error generating charts:", e)
        return jsonify({}), 500


@app.route('/pull_code', methods=['GET'])
@login_required
def pull_code():
    if current_user.username not in ['eanand', 'abhisar']:
        return '❌ Unauthorized access', 403

    repo_dir = '/home/ubuntu/fi_trading/fi_trading_dashboard'
    log_file = os.path.join(repo_dir, 'logs', 'manual_git_pull.log')
    os.makedirs(os.path.dirname(log_file), exist_ok=True)

    try:
        with open(log_file, "a", buffering=1) as f:
            f.write(f"\n\n[{datetime.now()}] 🧑 {current_user.username} ▶️ Manual git pull triggered.\n")
            subprocess.call(['git', 'stash'], cwd=repo_dir, stdout=f, stderr=f)
            subprocess.call(['git', 'pull', 'origin', 'main'], cwd=repo_dir, stdout=f, stderr=f)
            f.write(f"[{datetime.now()}] ✅ Pull complete.\n")

        return f"<h3>✅ Git pull executed successfully by {current_user.username}.</h3><pre>Check log: {log_file}</pre>", 200

    except Exception as e:
        return f"<h3>❌ Error during git pull:</h3><pre>{str(e)}</pre>", 500


@app.route('/pull_code_algo', methods=['GET'])
@login_required
def pull_code_algo():
    if current_user.username not in ['eanand', 'abhisar']:
        return '❌ Unauthorized access', 403

    repo_dir = '/home/ubuntu/fi_trading/fi_trading_algo'
    log_file = os.path.join(repo_dir, 'logs', 'manual_git_pull.log')
    os.makedirs(os.path.dirname(log_file), exist_ok=True)

    try:
        with open(log_file, "a", buffering=1) as f:
            f.write(f"\n\n[{datetime.now()}] 🧑 {current_user.username} ▶️ Manual git pull triggered (ALGO repo).\n")
            subprocess.call(['git', 'stash'], cwd=repo_dir, stdout=f, stderr=f)
            subprocess.call(['git', 'pull', 'origin', 'main'], cwd=repo_dir, stdout=f, stderr=f)
            f.write(f"[{datetime.now()}] ✅ Pull complete for ALGO repo.\n")

        return f"<h3>✅ Git pull executed successfully by {current_user.username} (ALGO repo).</h3><pre>Check log: {log_file}</pre>", 200

    except Exception as e:
        return f"<h3>❌ Error during git pull (ALGO repo):</h3><pre>{str(e)}</pre>", 500



@app.route("/get-algo-signal-status")
def get_algo_signal_status():
    # Fetch all strategies from the table
    records = AlgoSignalStatus.query.order_by(AlgoSignalStatus.id.desc()).all()

    algo_status_list = []
    for idx, record in enumerate(records, 1):
        # Convert UTC to IST
        if record.entry_time_utc:
            ist_time = record.entry_time_utc.astimezone(timezone(timedelta(hours=5, minutes=30)))
            entry_time_str = ist_time.strftime("%Y-%m-%d %H:%M:%S")
        else:
            entry_time_str = ""

        direction = record.direction if record.direction else "Flat"
        algo_status_list.append({
            "sno": idx,
            "strategy": record.strategy_name,
            "direction": direction,
            "entry_time": entry_time_str,
            "entry_price": record.entry_price if record.entry_price else ""
        })

    return jsonify(algo_status_list)


# code_run()
# load_env()
# create_dash_app(app)           # for live
def start_background_process():
    current_datetime = import_dubai_time()
    print(f"Current Date Time : {current_datetime} | 🧵 Starting background threads...")
    threading.Thread(target=run_ib_api, daemon=True).start()



def initialize_flask():
    current_datetime = import_dubai_time()
    print(f"Current Date Time : {current_datetime} 🌍 Initializing Flask app and background processes")
    # Set env, create dash apps, IB login, etc.
    load_env()
    create_dash_app(app)
    start_background_process()
    return app

if __name__ == '__main__':
    #initialize_flask()        # for local 
    start_background_process()
    app.run(host='0.0.0.0', port=5000, debug=True, use_reloader=False)
    
    
    