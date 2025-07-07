import pandas as pd
import numpy as np
from main_app.dashboard_services.instruement_price_converter import *

def generate_bid_ask_prices(bid, ask):
    try:
        # print(f'Bid price : {bid} ||  Ask Price : {ask}')
        fractional_increment = 0.25
        set_point = 2 
        
        # Split the bid and ask into whole and fractional parts
        whole_bid, fractional_bid = bid.split('-')
        whole_bid = int(whole_bid)
        fractional_bid = float(fractional_bid)

        whole_ask, fractional_ask = ask.split('-')
        whole_ask = int(whole_ask)
        fractional_ask = float(fractional_ask)

        data_list = []

        # Append the original bid and ask prices first
        data_list.append({
            'symbol': 'ZF',
            'bid_price': bid,
            'bid_qty': 100,
            'ask_price': ask,
            'ask_qty': 100,
            'timestamp': '20525'
        })

        # Generate additional bid-ask prices
        for _ in range(10):
            # Decrease the fractional part of the bid by fractional_increment
            fractional_bid -= fractional_increment

            if fractional_bid < 0:
                fractional_bid = 32 - fractional_increment
                whole_bid -= 1

            new_bid = f"{whole_bid}-{fractional_bid:.{set_point}f}"

            # Increase the fractional part of the ask by fractional_increment
            fractional_ask += fractional_increment

            if fractional_ask >= 32:
                fractional_ask = 0.0
                whole_ask += 1

            new_ask = f"{whole_ask}-{fractional_ask:.{set_point}f}"

            data_list.append({
                'symbol': 'ZF',
                'bid_price': new_bid,
                'bid_qty': 100,
                'ask_price': new_ask,
                'ask_qty': 100,
                'timestamp': '20525'
            })

    except Exception as e:
        current_datetime = import_dubai_time()
        print(f"{current_datetime} | error in generate bid ask prices: {e}")
    return data_list
