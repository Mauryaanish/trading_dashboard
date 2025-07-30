# config/fetch_1d_data.sh
#!/bin/bash

# Navigate to the project root
cd /home/ubuntu/fi_trading/fi_trading_dashboard || exit 1

# Activate the correct virtual environment
source myenv_aws/bin/activate

# Run the daily data fetch script with logging
python3 scripts/fetch_ibkr_daily_data_05.py >> logs/fetch_1d_data.log 2>&1
