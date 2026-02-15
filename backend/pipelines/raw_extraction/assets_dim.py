"""Assets Dim"""

# TODO: NOTE THAT THIS SECTION MAY STILL REQUIRE SOME ADDITOINAL CONTROL FLOW EXTRACTIONS FOR 
# ASSETS THAT ARE MUTUAL FUNDS ETC TO GET INFORMATION BEYOND INDUSTRY.
# TODO: GET THE TICKER NAME SO THAT YOU CAN PORTRAY IT TOO. 

import yfinance as yf
from typing import List
import pandas as pd
import os

from dotenv import load_dotenv
from google.cloud import bigquery
import logging
import concurrent.futures

from core.authenticate import get_sa_credentials
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

load_dotenv()

PROJECT_ID = os.getenv("PROJECT_ID")
DATASET_ID = os.getenv("DATASET_ID")
TABLE_NAME = "assets_dim"


def fetch_ticker_info(asset_ticker):
    asset = yf.Ticker(asset_ticker)
    try: 
        results_dictionary = {
            "ticker": asset_ticker,
            "industry": asset.info.get("industry", None),
            "sector": asset.info.get("sector", None),
            "overall_risk": asset.info.get("overallRisk", None),
            "marketcap": asset.info.get("marketCap", None),
            "region": asset.info.get("region", None),
            "country": asset.info.get("country", None),
            "quote_type": asset.info.get("quoteType", None)
        }
    except:
        results_dictionary = {
            "ticker": None,
            "industry": None,
            "sector": None,
            "overall_risk": None,
            "marketcap": None,
            "region": None,
            "country": None,
            "quote_type": None,
        }
    return results_dictionary

def extract_ticker_info_parallel(asset_tickers_list: List):
    logger.info(f"---- Starting ticker info extraction for {len(asset_tickers_list)} tickers ----")
    #with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        #results = list(executor.map(fetch_ticker_info, asset_tickers_list))
    results = []

    for a in asset_tickers_list:
        results.append(
            fetch_ticker_info(a)
        )

    df_ticker_info = pd.DataFrame(results)
    return df_ticker_info




def run_asset_dim():
    """This functions runs the pipeline required to update the BigQuery table 
    `assets_dim` with tha most recent data.

    Input: None
    Output: Transformed dataframe with latest records."""

    # Initialize BigQuery Client
    bq_client = bigquery.Client(
        project=PROJECT_ID,
        credentials=get_sa_credentials()

    )

    # Extract congress trades
    df_congress_trades = bq_client.query(
        """
        SELECT
            DISTINCT 
            ticker
        FROM `porygon-pipelines.asset_manager.congress_trades_fct`
        """
    ).to_dataframe()

    # Retrive tickers
    tickers_list = list(df_congress_trades["ticker"])


    # Extract ticker information
    df_ticker_info = extract_ticker_info_parallel(tickers_list)

    # Load to BigQuery 
    bq_client.load_table_from_dataframe(
        df_ticker_info, f"{PROJECT_ID}.{DATASET_ID}.{TABLE_NAME}"
    )
    logger.info(f"---- Loaded DF {df_ticker_info.shape[0]} Rows to {TABLE_NAME} ----")


if __name__ == "__main__":
    # Run pipeline. 
    run_asset_dim()


    




