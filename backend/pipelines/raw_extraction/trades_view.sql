CREATE OR REPLACE VIEW `porygon-pipelines.asset_manager.held_assets_view` AS (
    WITH 
    net_amount_per_ticker AS (
      SELECT 
        ticker, 
        sum(amount) AS net_amount, 
      FROM `porygon-pipelines.asset_manager.congress_trades_fct` 
      GROUP BY ticker
  )
  SELECT 
    sum(trades.net_amount) AS amount, 
    assets.ticker,
    assets.sector,
    assets.industry,
    assets.overall_risk,
    assets.marketcap AS market_cap,
    assets.region, 
    assets.country,
    assets.quote_type
  FROM net_amount_per_ticker trades
  LEFT JOIN `porygon-pipelines.asset_manager.assets_dim` assets
  ON trades.ticker = assets.ticker
  WHERE net_amount > 0
  AND quote_type IS NOT NULL
  AND quote_type != "NONE"
  GROUP BY 
    assets.ticker,
    assets.sector,
    assets.industry,
    assets.overall_risk,
    assets.marketcap,
    assets.region, 
    assets.country,
    assets.quote_type
)