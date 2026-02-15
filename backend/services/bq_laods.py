"""BigQuery Loads: This module provides with functions to load data from BigQuery quieres."""
import yfinance as yf
from typing import Dict, List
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


bq_client = bigquery.Client(
    project=PROJECT_ID,
    credentials=get_sa_credentials()
)

def get_stock_top_holdings():
    """Get top stock holdings."""
    return bq_client.query(
        """
        WITH market_cap_categories AS (
            SELECT 
            *,
            CASE WHEN market_cap >= 10000000000 THEN "Large Cap"
                WHEN market_cap < 1000000000 AND market_cap >= 200000000 THEN "Mid Cap"
                ELSE "Small Cap"
                END AS market_cap_category
            FROM `porygon-pipelines.asset_manager.held_assets_view`
            WHERE quote_type = "EQUITY" 
        )
        SELECT 
            SUM(amount) AS transaction_balance,
            FORMAT("%'.2f", SUM(amount)) AS transaction_balance_formatted,
            ticker, 
            sector, 
            industry, 
            overall_risk, 
            market_cap_category, 
            region 
        FROM market_cap_categories
        GROUP BY
            ticker, 
            sector, 
            industry, 
            overall_risk, 
            market_cap_category, 
            region
        ORDER BY 
            transaction_balance DESC
        LIMIT 20
        """
    ).to_dataframe().to_dict(orient="records")


def get_stock_industries():
    """Get top stock industries."""
    return bq_client.query(
        """
        SELECT 
            ROUND(SUM(amount), 2) AS transaction_balance, 
            FORMAT("%'.2f", SUM(amount)) AS transaction_balance_formatted,
            industry, 
            sector
        FROM `porygon-pipelines.asset_manager.held_assets_view`
        WHERE quote_type = "EQUITY"
        GROUP BY industry, sector
        ORDER BY transaction_balance DESC
        LIMIT 20
        """
    ).to_dataframe().to_dict(orient="records")

def get_etf_top_holdings():
    """Get top holdings stocks."""
    return bq_client.query(
        """
        SELECT 
            SUM(amount) AS transaction_balance,
            FORMAT("%'.2f", SUM(amount)) AS transaction_balance_formatted,
            ticker
        FROM `porygon-pipelines.asset_manager.held_assets_view`
        WHERE quote_type = "ETF"
        GROUP BY
            ticker
        ORDER BY 
            transaction_balance DESC
        LIMIT 20
        """
    ).to_dataframe().to_dict(orient="records")

def get_mfs_top_holdings():
    """Get top holdings stocks."""
    return bq_client.query(
        """
        SELECT 
            SUM(amount) AS transaction_balance,
            FORMAT("%'.2f", SUM(amount)) AS transaction_balance_formatted,
            ticker
        FROM `porygon-pipelines.asset_manager.held_assets_view`
        WHERE quote_type = "MUTUALFUND"
        GROUP BY
            ticker
        ORDER BY 
            transaction_balance DESC
        LIMIT 20
        """
    ).to_dataframe().to_dict(orient="records")