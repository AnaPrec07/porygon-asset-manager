# Pipelines

This `README.md` has the objective of clearly explaining the steps to follow in the pipelines preceding the usage of the app. 

## Pipeline Runs

Every month (or alternatively determined x period of time), the pipeplines with name `congress_trades_fct` and `assets_dim` run to extract data from the two used sources for this project: 
1. QuiverQuants
2. Yahoo Finance

### `congress_trades_fct` Pipeline

This pipeline extracts data from the QuiverQuants API to download information on all trades performed by current congress members who have traded in the last 6 months. This is a fact table. 
#### Tale schema
#### Performance

### `assets_dim` Pipeline

This pipeline extracts attribute data from Yahoo Finance for all assest (tickers) listed in the table `congress_trades`. This is a dimensions table. 
#### Table Schema
#### Performance


## Technology Stack 

### BigQuery 
This part of the project leverages bigquery to store data for the above described tables.

### Cloud Run Functions
The Cloud Run Funciotns orchestrate the data extraction and aggregations process. 

# Process
In defining which processes to take the main idea was to consistently return to the final product. 