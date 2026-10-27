# Personal Finance Dashboard (Databricks + AWS + AI)

A single-page dashboard (Spanish UI) that tracks income and spending, flags where you overspend versus common budget benchmarks, and uses an LLM to recommend how to save more.

```
Browser ──► CloudFront ──► S3 (frontend/index.html)
               │
               └─ /api/* ─► API Gateway ─► Lambda (backend/)
                                              ├─► Databricks SQL warehouse (Delta table + gold views)
                                              └─► Amazon Bedrock (AI recommendations)
```

| Piece | Role |
|---|---|
| `databricks/` | Delta table `transactions`, gold views (`gold_monthly_category`, `gold_merchants`, `gold_recurring`), optional S3 CSV import |
| `backend/` | Lambda API. Python stdlib only; talks to Databricks through the SQL Statement Execution REST API with bound parameters |
| `backend/ai.py` | Sends **aggregated totals only** (never raw transactions) to Bedrock; validates/clamps the JSON reply; falls back to rule-based advice if Bedrock is unavailable |
| `infra/template.yaml` | AWS SAM: private S3 bucket, CloudFront (same-origin `/api/*`, so no CORS), HTTP API (throttled), Lambda, least-privilege IAM |
| `frontend/index.html` | Dependency-free dashboard: KPIs, category breakdown vs. benchmarks, trend, add-transaction form, AI panel |

## Try it locally (no AWS or Databricks needed)

```bash
cd finance_dashboard/backend
python3 local_server.py        # http://127.0.0.1:8080 with fictional data
python3 -m unittest discover -s ../tests
```

With AWS credentials that have Bedrock access, the AI button uses Bedrock locally too; otherwise it shows rule-based advice.

## Deploy

1. **Databricks**: run `databricks/01_schema.sql` then `02_gold_views.sql` on a **serverless** SQL warehouse (fast cold start, important for the 30 s API limit). Create a personal access token or service-principal token with `SELECT`/`MODIFY` on the schema and `CAN USE` on the warehouse.
2. **AWS Bedrock**: enable access to a Claude model in your region (Bedrock console → Model access).
3. **Secret** (keeps credentials out of CloudFormation):
   ```bash
   aws secretsmanager create-secret --name finance-dashboard/config --secret-string '{
     "databricks_host": "dbc-xxxx.cloud.databricks.com",
     "databricks_token": "dapi...",
     "databricks_warehouse_id": "abc123",
     "databricks_catalog": "main",
     "databricks_schema": "finance",
     "api_token": "<long random string>"
   }'
   ```
4. **Deploy**:
   ```bash
   cd finance_dashboard/infra
   sam build -t template.yaml && sam deploy --guided \
     --parameter-overrides SecretArn=<secret arn> BedrockModelId=<model or inference-profile id>
   aws s3 sync ../frontend s3://<SiteBucketName output>
   ```
5. Open the `SiteUrl` output and enter your `api_token` when prompted.

## Security notes

- Every endpoint requires `Authorization: Bearer <api_token>` (constant-time compare). The server **fails closed** if no token is configured. This is single-user protection; for multiple users, swap in Cognito + an API Gateway JWT authorizer.
- All SQL values are bound parameters; catalog/schema/host are validated; transaction fields are validated server-side; the UI escapes all rendered data.
- The token is kept in `sessionStorage` (cleared when the tab closes).
- AI output is advisory only and not financial advice.

## API

`GET /api/summary?period=all|YYYY-MM` · `GET /api/insights?goal=20` · `GET|POST /api/transactions` · `POST /api/recommendations {"goal_rate":20}`

## Notes

- Default `BedrockModelId` is a Claude 3.5 Haiku inference profile; use any Bedrock model that supports the Converse API.
- Importing real data: insert via the form/API, or drop CSVs in S3 and use `databricks/03_import_from_s3.sql`.
- Benchmarks (e.g. housing 35% of income) and the 20% savings goal are general rules of thumb in `backend/analytics.py`; adjust to your situation.
