#!/bin/bash

echo "🛑 Stopping all Supervisor processes..."
# Stop all the running Supervisor-managed processes
sudo supervisorctl stop all

echo "✅ All processes stopped."

echo "🚀 Starting Supervisor processes..."
# Start all the processes as per the Supervisor configuration
sudo supervisorctl start all

echo "✅ All processes started."
