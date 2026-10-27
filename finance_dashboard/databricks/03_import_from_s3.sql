-- Optional: bulk-load bank exports dropped in S3 (needs an external location /
-- storage credential for the bucket). CSV header: date,type,category,description,amount
-- COPY INTO is idempotent: files already loaded are skipped.
USE CATALOG main;
USE SCHEMA finance;

COPY INTO transactions
FROM (
  SELECT uuid() AS id, CAST(date AS DATE) AS date, type, category, description, CAST(amount AS DECIMAL(12,2)) AS amount
  FROM 's3://YOUR-BUCKET/finance/imports/'
)
FILEFORMAT = CSV
FORMAT_OPTIONS ('header' = 'true')
COPY_OPTIONS ('mergeSchema' = 'false');
