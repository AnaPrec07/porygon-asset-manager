"""Utils.py: This modules provides with the yahoo finance utils functions to download data from the api."""

import yfinance as yf
from typing import Dict
from google.cloud import bigquery
import logging
import os
from dotenv import load_dotenv
from core.authenticate import get_sa_credentials
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

load_dotenv()

PROJECT_ID = os.getenv("PROJECT_ID")
DATASET_ID = os.getenv("DATASET_ID")
TABLE_NAME = "assets_dim"

def get_ticker_data(positions_dictionary: Dict[str,float]) ->None:

    results_dictionary={}

    # Define sector names map: 
    def retrieve_standardized_name(sector_name: str):
        sector_name_mapping = {
            "technology": "Technology",
            "financial_services": "Financial Services",
            "healthcare": "Healthcare",
            "consumer_cyclical": "Consumer Cyclical",
            "industrials": "Industrials",
            "communication_services": "Communication Services",
            "consumer_defensive": "Consumer Defensive",
            "energy": "Energy",
            "utilities": "Utilities",
            "basic_materials": "Basic Materials",
            "realestate": "Real Estate"
        }
        return sector_name_mapping.get(sector_name, sector_name)

    try:

        for asset_name, position in positions_dictionary.items():
            asset = yf.Ticker(asset_name)
            try: 
                for sector, weight in asset.funds_data.sector_weightings.items():
                    results_dictionary[sector] = results_dictionary.get(sector, 0) + (weight*position)

            except Exception as e:
                    print(f"function get_ticker_data errored out for fund {asset_name} with: {e}")
                    print(e)

        results_renamed ={}
        for k,v in results_dictionary.items():
            results_renamed[retrieve_standardized_name(k)]= v

    except Exception as e:
        print(f"function get_ticker_data errored out with: {e}")
        print(e)


    return results_renamed

def get_congres_etfs_positions_dictionary():
    """Get the positions dictionary from ETF and Mutual Funds held by Congress."""
    bq_client = bigquery.Client(
        project=PROJECT_ID,
        credentials=get_sa_credentials()

    )

    # Extract congress trades
    positions_df = bq_client.query(
        """
        SELECT 
            ticker,
            SUM(amount) / SUM(SUM(amount)) OVER () AS position
        FROM `porygon-pipelines.asset_manager.held_assets_view`
        WHERE quote_type = "ETF"
        GROUP BY ticker
        """
    ).to_dataframe()

    # Creates the positions dictionray 
    result = dict(zip(positions_df["ticker"], positions_df["position"]))

    return result

def get_congres_mfs_positions_dictionary():
    """Get the positions dictionary from ETF and Mutual Funds held by Congress."""
    bq_client = bigquery.Client(
        project=PROJECT_ID,
        credentials=get_sa_credentials()

    )

    # Extract congress trades
    positions_df = bq_client.query(
        """
        SELECT 
            ticker,
            SUM(amount) / SUM(SUM(amount)) OVER () AS position
        FROM `porygon-pipelines.asset_manager.held_assets_view`
        WHERE quote_type = "MUTUALFUND"
        GROUP BY ticker
        """
    ).to_dataframe()

    # Creates the positions dictionray 
    result = dict(zip(positions_df["ticker"], positions_df["position"]))

    return result

def get_ticker_data_equities():
    """Get the positions dictionary from ETF and Mutual Funds held by Congress."""
    bq_client = bigquery.Client(
        project=PROJECT_ID,
        credentials=get_sa_credentials()

    )

    # Extract congress trades
    positions_df = bq_client.query(
        """
        SELECT 
            sector,
            SUM(amount) / SUM(SUM(amount)) OVER () AS position
        FROM `porygon-pipelines.asset_manager.held_assets_view`
        WHERE quote_type = "EQUITY"
        GROUP BY sector
        """
    ).to_dataframe()

    # Creates the positions dictionray 
    result = dict(zip(positions_df["sector"], positions_df["position"]))

    return result

def transform_sector_data(category, data_dict, congress_mfs = {}, congress_etfs={}, congress_equities={}):
    list_sectors = []
    for k,v in data_dict.items():
        c_mfs = congress_mfs.get(k, 0)
        c_etfs = congress_etfs.get(k,0)
        c_eq = congress_equities.get(k,0)
        list_sectors.append(
            {category: k.replace("_", " "),
            "position": v,
            "position_string": f"{round(v *100, 2)}%",
            "position_congress_mfs": f"{round(c_mfs *100, 2)}%",
            "position_congress_etfs": f"{round(c_etfs *100, 2)}%",
            "position_congress_equities": f"{round(c_eq *100, 2)}%",
            }
        )

    list_sectors = sorted(list_sectors, key=lambda x: x['position'], reverse=True)
    return list_sectors


def get_top_holdings_data(positions_dictionary: Dict[str,float]) ->None:
    
    results_dictionary = {}
    for asset_name, position in positions_dictionary.items():
        asset = yf.Ticker(asset_name)
        try: 
            for idx, row in asset.funds_data.top_holdings.reset_index().iterrows():
                current_ticker = row['Symbol']
                results_dictionary[current_ticker] = results_dictionary.get(
                    current_ticker, {
                    "Ticker": row['Symbol'],
                    "Name": row['Name'],
                })
                results_dictionary[current_ticker].update(
                    {

                        "holding_percent": results_dictionary[current_ticker].get(
                            "holding_percent",0) + (row['Holding Percent']*position)
                    }
                )
        except Exception as e:
            print(f"Failed for ETF {asset_name} with error {e}.")

    list_sectors = []
    for k,v in results_dictionary.items():
        list_sectors.append(
            v
        )
    
    list_sectors = sorted(list_sectors, key=lambda x: x['holding_percent'], reverse=True)
    return list_sectors

def get_asset_classes(positions_dictionary: Dict[str,float]) ->None:

    results_dictionary={}

    for asset_name, position in positions_dictionary.items():
        asset = yf.Ticker(asset_name)
        for asset_class, weight in asset.funds_data.asset_classes.items():
            results_dictionary[asset_class] = results_dictionary.get(asset_class, 0) + (weight*position)

    return results_dictionary