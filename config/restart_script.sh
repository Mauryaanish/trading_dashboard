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
sudo supervisorctl start all

echo "✅ All processes started."
