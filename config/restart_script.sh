# /home/eanand/ean/fi_trading/fi_trading_dashboard/config/restart_script.sh
#!/bin/bash

echo "🛑 Stopping all Supervisor processes..."
# Stop all the running Supervisor-managed processes
sudo supervisorctl stop all

echo "✅ All processes stopped."

# Optional: If you've made changes to Supervisor configuration (e.g., added/modified programs), use these
echo "🔄 Reloading Supervisor configuration..."
sudo supervisorctl reread
sudo supervisorctl update

echo "✅ Supervisor configuration reloaded."

echo "🚀 Starting Supervisor processes..."
# Start all the processes as per the Supervisor configuration
sudo supervisorctl start historical_5_min_to_db historical_1_min_to_db real_time_ltp parallel_db_sync five_second_all_instrument sync_algo_signal zn_momentum_5 zn_chop_30 zn_volume_spike_60 zn_trend_60 runner_base algo_controller

echo "✅ All processes started."
