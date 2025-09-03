# /home/eanand/ean/fi_trading/fi_trading_anish/order_place_ib_dashboad/algo_manager.py
import os
import signal
import subprocess
import multiprocessing
from datetime import datetime
from flask import current_app as app
from main_app.models.database_table_models import *
from flask_login import current_user
from main_app.dashboard_services.instruement_price_converter import *
from flask import flash
import time
from pathlib import Path
from main_app.algo_services.strategy_config import STRATEGY_MAPPING






class AlgoManager:
    processes = {}
    service_ports = {
        "ZN_Momentum_5": 5055,
        "ZN_Chop_30": 5056,
        "ZN_Trend_60": 5057,
        "ZN_Volume_Spike_60": 5058
    }
    @staticmethod
    def start_algo(strategy_id, strategy_name, instrument, execution_setting, quantity, long_slippage, short_slippage, from_restart = False):

        # ✅ Ensure a user is logged in
        if not from_restart:
            if not current_user.is_authenticated:
                app.logger.error("❌ Unauthorized access: No user is logged in. Cannot start algo.")
                flash("You must be logged in to start an algorithm.", "error")
                return
            
            user_id = current_user.id  
            username = current_user.username

            # ✅ Check if a strategy with this ID is already running
            existing_strategy = db.session.query(Strategy).filter_by(strategy_id=strategy_id, status=True).first()
            if existing_strategy:
                app.logger.info(f"Algo {strategy_id} is already running. Cannot start another instance.")
                return
        
        else:
            username = "System"  # ✅ Set username as "System" for restarted strategies

        # ✅ Start the subprocess and get the PID
        pid = AlgoManager.run_algo(strategy_id, quantity, long_slippage, short_slippage)
        if not pid:
            app.logger.error(f"Failed to start Algo {strategy_id}")
            return  # 🚨 Exit without creating a new strategy entry
        
        print("PID:", pid)  # Debugging


    # ✅ If restarting, update the existing strategy
        if from_restart:
            # existing_strategy = db.session.query(Strategy).filter_by(strategy_id=strategy_id).first()
            existing_strategy = Strategy.query.filter_by(strategy_id=strategy_id, status=True).first()

            if existing_strategy:
                previous_pid = existing_strategy.pid  # ✅ Get previous PID
                print(f"🔄 Updating Strategy {strategy_id} in DB. Previous PID: {previous_pid}, New PID: {pid}")  # Debugging
                # ✅ Stop the previous process if it's still running
                if previous_pid:
                    try:
                        os.kill(previous_pid, signal.SIGTERM)  # 🚀 Kill the previous process
                        print(f"🛑 Stopped previous process with PID: {previous_pid}")
                        app.logger.info(f"🛑 Stopped previous process with PID: {previous_pid}")
                    except ProcessLookupError:
                        print(f"⚠️ Process {previous_pid} not found. It may have already exited.")
                        app.logger.warning(f"⚠️ Process {previous_pid} not found. It may have already exited.")
                # print(f"🔄 Updating Strategy {strategy_id} in DB with PID {pid}")  # Debugging
                existing_strategy.pid = pid  # ✅ Update the PID
                existing_strategy.status = True  # ✅ Mark status as active
                existing_strategy.start_time = import_dubai_time()  # ✅ Reset start time
                app.logger.info(f"🔄 Restarted Algo {strategy_id} with new PID {pid}")
                try:
                    db.session.commit()  # ✅ Explicitly commit changes for existing strategies
                    AlgoManager.processes[strategy_id] = pid  # ✅ Track process in memory
                    return  # ✅ Avoid duplicate entry creation
                except Exception as e:
                    db.session.rollback()
                    app.logger.error(f"❌ Database error when updating Algo {strategy_id}: {e}")
                    flash(f"❌ Failed to update strategy '{strategy_name}'. Please try again.", 'error')
                    return
            else:
                app.logger.warning(f"⚠️ Strategy {strategy_id} not found in DB, creating a new one.")

        # ✅ If not from restart, create a new strategy entry
        if not from_restart or not existing_strategy:
            new_strategy = Strategy(
                strategy_id=strategy_id,
                strategy_name=strategy_name,
                instrument=instrument,
                execution_setting=execution_setting,
                quantity=quantity,
                long_slippage = long_slippage,
                short_slippage = short_slippage,
                status=True,
                pid=pid,
                start_time=import_dubai_time(),
                end_time=None,
                user=username
            )
            db.session.add(new_strategy)
            app.logger.info(f"✅ Started new Algo {strategy_id} with PID {pid}")


        try:
            db.session.commit()
            AlgoManager.processes[strategy_id] = pid  # ✅ Track process in memory
        except Exception as e:
            db.session.rollback()
            app.logger.error(f"Database error when starting Algo {strategy_id}: {e}")


    @staticmethod
    def stop_algo(strategy_id):
        """Stops the specific algo by strategy_id."""
        try:
            strategy_info = STRATEGY_MAPPING.get(str(strategy_id))
            if not strategy_info:
                app.logger.error(f"Invalid strategy ID: {strategy_id}")
                return False

            strategy_name = strategy_info["strategy_name"]
            # ✅ Use class name to access class variable
            port = AlgoManager.service_ports.get(strategy_name)

            if not port:
                app.logger.error(f"No service port found for strategy: {strategy_name}")
                return False

            # 🔎 Step 1: Find PID(s) running on the port
            try:
                pid_output = subprocess.check_output(
                    ["fuser", f"{port}/tcp"], stderr=subprocess.STDOUT
                ).decode().strip()

                if not pid_output:
                    app.logger.info(f"No process found on port {port}")
                    return True  # Nothing to stop

                pids = pid_output.split()
                app.logger.info(f"Found PIDs on port {port}: {pids}")

                # 🔪 Step 2: Kill the processes
                subprocess.run(["fuser", "-k", f"{port}/tcp"], check=False)
                app.logger.info(f"Killed PIDs {pids} on port {port}")

            except subprocess.CalledProcessError:
                app.logger.info(f"No process running on port {port}")
                return True

            # Log stop action
            try:
                user_id = getattr(current_user, "id", 0)
                username = getattr(current_user, "username", "System")
                AlgoManager.log_strategy_action(
                    user_id, username, strategy_id, strategy_name, "stop"
                )
            except Exception as e:
                app.logger.error(f"Failed to log strategy stop action: {e}")

            return True

        except Exception as e:
            app.logger.error(f"Error stopping strategy {strategy_id}: {e}")
            return False


    @staticmethod
    def restart_algos():
        """Restart all previously running algorithms after a system reboot or failure."""
        restarted_strategy_ids = []
        print("it is inside restart_algos")
        with app.app_context():
            print("Checking existing Strategy to run")
            running_strategies = Strategy.query.filter_by(status=True).all()
            print("Currently running strategies:", running_strategies)

            for strategy in running_strategies:
                AlgoManager.start_algo(strategy.strategy_id, strategy.strategy_name,
                                    strategy.instrument, strategy.execution_setting,
                                    strategy.quantity, strategy.long_slippage, strategy.short_slippage, from_restart=True)  # ✅ Skip user/auth checks
                restarted_strategy_ids.append(strategy.strategy_id)
            print("")
        return restarted_strategy_ids      


    @staticmethod
    def run_algo(strategy_id, quantity, long_slippage, short_slippage):
        """Runs the specific algo in a separate process and fetches its PID from runner.pid."""
        strategy_info = STRATEGY_MAPPING.get(str(strategy_id))
        strategy_name = strategy_info['strategy_name'] if strategy_info else "Unknown Strategy"

         # ✅ Determine strategy folder
        if strategy_info:
            strategy_folder = strategy_info['strategy_name']
        else:
            # handle case where strategy_id not found
            strategy_folder = None
            app.logger.error(f"Invalid strategy ID: {strategy_id}")
            return

        # 🔍 Navigate two levels up from this file to reach 'fi_trading' base dir
        base_dir = Path(__file__).resolve().parents[3]  # Go from /.../order_place_ib_dashboad/ → fi_trading/
        strategy_path = base_dir / "fi_trading_algo" / strategy_folder
        print("strategy_path is ",strategy_path)

        # ✅ Build paths
        file_path = strategy_path / "run_runner.sh"
        runner_pid_file = strategy_path / "runner.pid"

        command = [str(file_path), str(quantity), str(long_slippage), str(short_slippage), ]
        print("Executing command:", " ".join(command))



        try:
            process = subprocess.Popen(command)
            time.sleep(5)

            if runner_pid_file.exists():
                with open(runner_pid_file, "r") as f:
                    pid = f.read().strip()
                    print("Fetched PID from runner.pid:", pid)
                    try:
                        if pid:
                                    # For manual start
                                    user_id = getattr(current_user, "id", 0)
                                    username = getattr(current_user, "username", "System")
                                    AlgoManager.log_strategy_action(user_id, username, strategy_id, strategy_name, "start")
                    except Exception as e:
                        app.logger.error(f"Error logging strategy action: {e}")
                    return int(pid) if pid else None
            else:
                print("Error: runner.pid file not found")
                return None

        except Exception as e:
            app.logger.error(f"Error running strategy: {e}")
            return None
        



    
    @staticmethod
    def log_strategy_action(user_id, username, strategy_id, strategy_name, action):
        """Logs start/stop actions of strategies to the database."""
        try:
            action_log = StrategyActionLog(
                user_id=user_id,
                username=username,
                strategy_id=strategy_id,
                strategy_name=strategy_name,
                action=action
            )
            db.session.add(action_log)
            db.session.commit()
            app.logger.info(f"✅ Logged action '{action}' for strategy {strategy_name} by {username}")
        except Exception as e:
            db.session.rollback()
            app.logger.error(f"❌ Failed to log action '{action}' for strategy {strategy_name}: {e}")