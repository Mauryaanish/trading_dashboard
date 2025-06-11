#!/bin/bash

echo "🛑 Stopping Supervisor to kill previously managed script processes..."
sudo systemctl stop supervisor

echo "✅ Supervisor stopped."

cd /home/ubuntu/fi_trading/fi_trading_dashboard/scripts

for script in *.py; do
    echo "🔁 Starting $script"
    python3 "$script" &
done

wait
