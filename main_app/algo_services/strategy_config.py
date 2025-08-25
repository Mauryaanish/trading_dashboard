# main_app/algo_services/strategy_config.py

STRATEGY_MAPPING = {
    '1': { 'strategy_name': "ZN_Volume_Spike_60", 'execution_order': "Urgent", 'instrument': "ZN" },
    '2': { 'strategy_name': "ZN_Trend_60", 'execution_order': "Urgent", 'instrument': "ZN" },
    '3': { 'strategy_name': "ZN_Chop_30", 'execution_order': "Urgent", 'instrument': "ZN" },
    '4': { 'strategy_name': "ZN_Momentum_5", 'execution_order': "Urgent", 'instrument': "ZN" },
    # '5': { 'strategy_name': "ZB_Compression_Breakout_30", 'execution_order': "Urgent", 'instrument': "ZB" },
    # '6': { 'strategy_name': "ZB_Breakout_15", 'execution_order': "Urgent", 'instrument': "ZB" },
}

def get_strategy_config(strategy_id: str):
    """Return strategy config by ID"""
    return STRATEGY_MAPPING.get(strategy_id)


def get_strategy_name(strategy_id: str):
    """Return only the strategy_name by ID"""
    config = get_strategy_config(strategy_id)
    if config:
        return config["strategy_name"]
    return None