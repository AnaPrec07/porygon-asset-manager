
"""Congerss Trades Fct"""

import requests
import pandas as pd
import os
from dotenv import load_dotenv
from datetime import datetime
from dateutil.relativedelta import relativedelta
from google.cloud import bigquery
import logging

from core.authenticate import get_sa_credentials
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


load_dotenv()

QQ_API_KEY = os.getenv("QQ_API_KEY")
PROJECT_ID = os.getenv("PROJECT_ID")
DATASET_ID = os.getenv("DATASET_ID")
TABLE_NAME = "congress_trades_fct"
BASE_URL = "https://api.quiverquant.com/beta"
headers = {
    "Authorization": f"Bearer {QQ_API_KEY}"
}

def extract_historical_trades():
    """This function extracts data from the bulk historical trades enpoing from quiver quants.
    
    Input: None
    Output: DataFrame
    """


    endpoint_url = f"{BASE_URL}/bulk/congresstrading"

    response = requests.get(endpoint_url, headers=headers)

    if response.status_code != 200:
        raise Exception(f"Error: {response.status_code} - {response.text}")

    data = response.json()

    df = pd.DataFrame(data)
    return df

def transform_raw_extraction(df: pd.DataFrame):
    """Transform extracted data.
    
    Input: Raw DataFrame
    Output: Transforme DataFrame
    """

    # Transform alphanumeric strings to numeric strings.
    df.loc[
        df["Trade_Size_USD"]=="Over $50,000,000",
        "Trade_Size_USD"
    ] = "50000000"
    df.loc[
        df["Trade_Size_USD"]=='Transaction in a Spouse or Dependent Child Asset over $1,000,000',
        "Trade_Size_USD"
    ] = "1000000"

    # Categorize Ticker Type
    df.loc[
        df["TickerType"].isin(
            ["CS", "PS", "Stock", "ST"]
        ),
        "ticker_category"
    ] = "stock"
    df.loc[
        df["TickerType"].isin(
            ["GS", "AB", "Corporate Bond"]
        ),
        "ticker_category"
    ] = "Fixed Income"
    df.loc[
        df["TickerType"].isin(
            ["Other Securities", "OL", "OT", "OI", "CT", "Stock Option","OP", "HN"]
        ),
        "ticker_category"
    ] = "Other Investments"
    df.loc[
        df["TickerType"].isin(
            ["Cryptocurrency"]
        ),
        "ticker_category"
    ] = "Crypto"
    df.loc[
        df["TickerType"].isin(
            ["ET"]
        ),
        "ticker_category"
    ] = "ETFs"

    # Cast data types
    df["Trade_Size_USD"] = df["Trade_Size_USD"].astype(float)
    df["excess_return"] = df["excess_return"].astype(float)
    df["Traded"] = pd.to_datetime(df["Traded"])

    # Rename Sale Transactions Types
    df.loc[
        df["Transaction"].isin(
            ['Sale', 'Sale (Partial)',  'Sale (Full)']
        ),
        "Transaction"
    ] = "Sale"


    # Transform selling transactions into negative amounts.
    df.loc[
        df["Transaction"]=="Sale",
        "Trade_Size_USD"
    ] = df.loc[
         df["Transaction"]=="Sale",
        "Trade_Size_USD"
    ] * -1

    return df

def keep_trades_from_the_last_3_years(df):
    """This function filters for trades in the last 3 years.
    
    Input: DataFrame to be filtered.
    Output: Filtered DataFrame.
    """

    # Dynamically defien when was 6 months ago
    three_years_ago = pd.to_datetime(datetime.today() - relativedelta(years=3))

    df_filtered = df[df["Traded"]>=three_years_ago]

    return df_filtered

def select_and_rename_fields(df):
    """Selects required fields and renames them to cammel case.

    Input: DataFrame
    Output: Transformed DataFrame.
    """

    fields_to_rename = {
        "ticker": "Ticker",
        "transaction_date": "Traded",
        "transaction_type" : "Transaction",
        "amount": "Trade_Size_USD",
        "party": "Party",
        "description": "Description"
    }

    fields_to_keep = list(fields_to_rename.keys()) + ["ticker_category", "excess_return"]

    for k,v in fields_to_rename.items():
        df = df.rename(columns={v:k})
    
    df = df[fields_to_keep]

    return df

def clean_incomplete_values(df):
    """This function filters out rows with incomplete or non-descriptive data."""

    # Filter out Exchange transations (non-descriptive)
    df = df[
        df["transaction_type"]!="Exchange"
    ]
    print(f"these are transaction type unique values {df['transaction_type'].unique()}")

    # Filter out rwos with ticker_category = "Other" because 
    # there is not enough information as to what the products are.
    df = df[
        df["ticker_category"]!="Other Investments"
    ]


    return df


def run_congress_trades_fct():
    """This functions runs the pipeline required to update the BigQuery table 
    `congress_trades_fct` with tha most recent data.

    Input: None
    Output: Transformed dataframe with latest records."""


    # Extract
    df_raw = extract_historical_trades()
    logger.info(f"---- Extracted {df_raw.shape[0]} from the Quiver Quants API ----")
    
    # Transform 
    df_transformed = transform_raw_extraction(df = df_raw)
    df_filtered = keep_trades_from_the_last_3_years(df=df_transformed)
    logger.info(f"---- Filtered DF to last three years. Now it has {df_filtered.shape[0]} rows ----")
    df_fiedls_selected = select_and_rename_fields(df=df_filtered)
    df_complete_rows = clean_incomplete_values(df=df_fiedls_selected)
    logger.info(f"---- Filtered DF to rows with complete information. Now it has {df_complete_rows.shape[0]} rows ----")

    # Load
    # Authenticate bigquery client
    bq_client = bigquery.Client(
        project=PROJECT_ID,
        credentials=get_sa_credentials()

    )
    bq_client.load_table_from_dataframe(
        df_complete_rows, f"{PROJECT_ID}.{DATASET_ID}.{TABLE_NAME}"
    )
    logger.info(f"---- Loaded DF {df_complete_rows.shape[0]} Rows to {TABLE_NAME} ----")


if __name__ == "__main__":
    # Run pipeline. 
    run_congress_trades_fct()

    

    


