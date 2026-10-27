-- Aggregations the dashboard reads. Keep in sync with backend/demo_data.py.
USE CATALOG main;
USE SCHEMA finance;

-- Totals per month / type / category. small_total = purchases under $15
-- (excluding transport and savings transfers), used for the "small spend" insight.
CREATE OR REPLACE VIEW gold_monthly_category AS
SELECT
  date_format(date, 'yyyy-MM') AS month,
  type,
  category,
  CAST(SUM(amount) AS DOUBLE) AS total,
  COUNT(*) AS txn_count,
  CAST(SUM(CASE WHEN type = 'expense' AND amount < 15
                 AND category NOT IN ('Transporte', 'Ahorro') THEN amount ELSE 0 END) AS DOUBLE) AS small_total
FROM transactions
GROUP BY 1, 2, 3;

CREATE OR REPLACE VIEW gold_merchants AS
SELECT
  date_format(date, 'yyyy-MM') AS month,
  description,
  category,
  CAST(SUM(amount) AS DOUBLE) AS total
FROM transactions
WHERE type = 'expense'
GROUP BY 1, 2, 3;

-- Subscription-like charges: exactly one charge per month, for at least 3 months,
-- with a stable amount. Rent, utilities, debt and savings are excluded.
CREATE OR REPLACE VIEW gold_recurring AS
SELECT
  description,
  category,
  CAST(AVG(amount) AS DOUBLE) AS avg_amount,
  COUNT(DISTINCT date_format(date, 'yyyy-MM')) AS months_seen
FROM transactions
WHERE type = 'expense'
  AND category NOT IN ('Vivienda', 'Servicios', 'Deudas', 'Ahorro')
GROUP BY description, category
HAVING COUNT(DISTINCT date_format(date, 'yyyy-MM')) >= 3
   AND COUNT(*) = COUNT(DISTINCT date_format(date, 'yyyy-MM'))
   AND STDDEV_POP(amount) <= 0.1 * AVG(amount);
