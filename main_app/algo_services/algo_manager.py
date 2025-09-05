# /home/eanand/ean/fi_trading/fi_trading_anish/order_place_ib_dashboad/algo_manager.py
from datetime import datetime
from flask import current_app as app, flash
from flask_login import current_user
from main_app.models.database_table_models import db, Strategy, StrategyActionLog


class AlgoManager:

    @staticmethod
    def start_algo(strategy_id, strategy_name, instrument, execution_setting, quantity, long_slippage, short_slippage):
        """Start an algo session and save details in DB (active session only)."""

        if not current_user.is_authenticated:
            app.logger.error("❌ Unauthorized: no user logged in.")
            flash("You must be logged in to start an algorithm.", "error")
            return

        username = current_user.username

        # Check if already running
        existing_strategy = Strategy.query.filter_by(strategy_id=strategy_id).first()
        if existing_strategy:
            app.logger.info(f"⚠️ Algo {strategy_id} is already running.")
            return

        # Insert active strategy row
        new_strategy = Strategy(
            strategy_id=strategy_id,
            strategy_name=strategy_name,
            instrument=instrument,
            execution_setting=execution_setting,
            quantity=quantity,
            long_slippage=long_slippage,
            short_slippage=short_slippage,
            status=True,
            start_time_utc=datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
            user=username,
            backend_status=False
        )

        try:
            db.session.add(new_strategy)
            db.session.commit()
            app.logger.info(f"✅ Started Algo {strategy_id} ({strategy_name}) and saved in Strategy table.")
        except Exception as e:
            db.session.rollback()
            app.logger.error(f"❌ DB error starting Algo {strategy_id}: {e}")
            return

        # Log the action
        AlgoManager.log_strategy_action(
            user_id=current_user.id,
            username=username,
            strategy_id=strategy_id,
            strategy_name=strategy_name,
            action="start",
            instrument=instrument,
            execution_setting=execution_setting,
            quantity=quantity,
            long_slippage=long_slippage,
            short_slippage=short_slippage,
        )

    @staticmethod
    def stop_algo(strategy_id):
        """Stops the algo session → removes it from Strategy table."""

        strategy = Strategy.query.filter_by(strategy_id=strategy_id).first()
        if not strategy:
            app.logger.warning(f"⚠️ Strategy {strategy_id} not found in Strategy table (already stopped).")
            return False

        try:
            db.session.delete(strategy)
            db.session.commit()
            app.logger.info(f"🛑 Stopped Algo {strategy_id} → removed from Strategy table.")
        except Exception as e:
            db.session.rollback()
            app.logger.error(f"❌ DB error stopping Algo {strategy_id}: {e}")
            return False

        # Log the action (with minimal info)
        try:
            user_id = getattr(current_user, "id", 0)
            username = getattr(current_user, "username", "System")
            AlgoManager.log_strategy_action(
                user_id=user_id,
                username=username,
                strategy_id=strategy.strategy_id,
                strategy_name=strategy.strategy_name,
                action="stop"
            )
        except Exception as e:
            app.logger.error(f"⚠️ Failed to log strategy stop action: {e}")

        return True

    @staticmethod
    def log_strategy_action(
        user_id,
        username,
        strategy_id,
        strategy_name,
        action,
        instrument=None,
        execution_setting=None,
        quantity=None,
        long_slippage=None,
        short_slippage=None,
    ):
        """Logs start/stop actions of strategies to StrategyActionLog table."""
        try:
            action_log = StrategyActionLog(
                user_id=user_id,
                username=username,
                strategy_id=strategy_id,
                strategy_name=strategy_name,
                instrument=instrument,
                execution_setting=execution_setting,
                quantity=quantity,
                long_slippage=long_slippage,
                short_slippage=short_slippage,
                action=action,
                timestamp_utc=datetime.utcnow(),
            )
            db.session.add(action_log)
            db.session.commit()
            app.logger.info(f"📒 Logged action '{action}' for {strategy_name} by {username}")
        except Exception as e:
            db.session.rollback()
            app.logger.error(f"❌ Failed to log '{action}' for {strategy_name}: {e}")