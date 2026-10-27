-- Run in a Databricks SQL warehouse (Unity Catalog). Adjust catalog/schema if needed;
-- they must match DATABRICKS_CATALOG / DATABRICKS_SCHEMA in the AWS secret.
CREATE CATALOG IF NOT EXISTS main;
CREATE SCHEMA IF NOT EXISTS main.finance;
USE CATALOG main;
USE SCHEMA finance;

-- Source of truth for every income / expense. The API inserts here.
CREATE TABLE IF NOT EXISTS transactions (
  id          STRING        NOT NULL,
  date        DATE          NOT NULL,
  type        STRING        NOT NULL,   -- 'income' | 'expense'
  category    STRING        NOT NULL,
  description STRING        NOT NULL,
  amount      DECIMAL(12,2) NOT NULL,   -- always positive; `type` gives the sign
  CONSTRAINT transactions_pk PRIMARY KEY (id)
) USING DELTA
COMMENT 'Personal finance ledger';

ALTER TABLE transactions ADD CONSTRAINT type_valid CHECK (type IN ('income', 'expense'));
ALTER TABLE transactions ADD CONSTRAINT amount_positive CHECK (amount > 0);
