import requests
import xml.etree.ElementTree as ET
import csv
from collections import defaultdict
from datetime import datetime
import pandas as pd
from sqlalchemy import create_engine
import pandas as pd
import yfinance as yf


# Replace with your actual Flex Token and Query ID
FLEX_TOKEN = "465268301038223899213246"
QUERY_ID = "1272130"

# Step 1: Get Reference Code
def get_reference_code(token, query_id):
    url = f"https://www.interactivebrokers.com/Universal/servlet/FlexStatementService.SendRequest?t={token}&q={query_id}&v=3"
    response = requests.get(url)

    if response.status_code != 200:
        print(f"❌ Reference code request failed: HTTP {response.status_code}")
        return None

    try:
        xml_root = ET.fromstring(response.content)
        return xml_root.find('ReferenceCode').text
    except Exception as e:
        print("❌ Failed to parse reference code:", e)
        print(response.text)
        return None

# Step 2: Download XML using the reference code
def download_flex_report(token, ref_code):
    url = f"https://www.interactivebrokers.com/Universal/servlet/FlexStatementService.GetStatement?t={token}&q={ref_code}&v=3"
    response = requests.get(url)
    if response.status_code != 200:
        print(f"❌ Report download failed: HTTP {response.status_code}")
        return None
    return response.content

# Step 3: Parse XML and create date-wise commission totals
def parse_mtm_report(xml_content):
    root = ET.fromstring(xml_content)
    
    flex_stmt = root.find(".//FlexStatement")
    to_date = flex_stmt.get("toDate") if flex_stmt is not None else None

    cash_report = root.find(".//CashReportCurrency")
    interest_report = root.find(".//InterestAccrualsCurrency")
   


    data = {
        "toDate": to_date,
        'cash_settling_mtm' :cash_report.get("cashSettlingMtm") if cash_report is not None else None,
        "commissionsCom": cash_report.get("commissionsCom") if cash_report is not None else None,
        "interestAccrued": interest_report.get("interestAccrued") if interest_report is not None else None,
        "otherFeesMTD": cash_report.get("otherFeesMTD") if cash_report is not None else None,
        "starting_cash": cash_report.get("startingCash") if cash_report is not None else None
    }

    return data



# Run the pipeline

def main():
    ref_code = get_reference_code(FLEX_TOKEN, QUERY_ID)
    if ref_code:
        xml_data = download_flex_report(FLEX_TOKEN, ref_code)
        if xml_data:
            data = parse_mtm_report(xml_data)
            if float(data['cash_settling_mtm']) == 0:
                print('No Trade today')
                return
            
            # U.S. 3-Month Treasury Yield symbol in FRED/Yahoo is "^IRX"
            ticker = yf.Ticker("^IRX")
            # Fetch historical daily yields
            hist = ticker.history(period="4D")
            hist = hist.reset_index()
            rf_annual = hist['Close'].iloc[-1]
            rf_annual = rf_annual/100
            rf_daily = (1 + rf_annual)**(1/252) - 1
            
            df = pd.DataFrame([{
                'date_utc': pd.to_datetime(data['toDate']).date(),
                'daily_pnl': round(float(data['cash_settling_mtm']), 2),
                'commissions': round(float(data['commissionsCom']), 2),
                'interest_accrued': round(float(data['interestAccrued']), 2),
                'other_fees_data_charge': round(float(data['otherFeesMTD']), 2),
                'net_pnl': round(
                    float(data['cash_settling_mtm']) +
                    float(data['commissionsCom']) +
                    float(data['interestAccrued']), 2),
                'starting_cash': round(float(data['starting_cash']), 2),
                'risk_free_interest' :rf_daily
            }])
            
            engine = create_engine("postgresql://postgres:FiTrading!123@40.172.109.175:5432/fi_trading")
            
            df.to_sql('portfolio_analytics_pnl', engine, if_exists='append', index=False)
            print("✅ Data inserted successfully")
            
            return df   # return it so you can capture df outside
    return None


if __name__ == "__main__":
    df = main()
    if df is None:
        print("⚠️ No data inserted (empty XML or reference code issue)")
