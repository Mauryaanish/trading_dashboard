#!/bin/bash
cd /home/ubuntu/fi_trading/fetch_scripts
source /home/ubuntu/fi_trading/myenv/bin/activate
python scripts/fetch_ibkr_daily_data_05.py
