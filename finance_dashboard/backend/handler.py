"""AWS Lambda entry point (API Gateway HTTP API, payload v2) and request routing.

Routes (all under /api, Bearer token required unless running the demo source
with no token configured):
  GET  /api/summary?period=all|YYYY-MM
  GET  /api/insights?goal=20
  GET  /api/transactions?limit=15
  POST /api/transactions
  POST /api/recommendations   {"goal_rate": 20}
"""
import base64
import hmac
import json
import logging
import math
import os
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

import ai
import analytics
from datasource import DatabricksSource, DataSourceError, DemoSource

log = logging.getLogger()
log.setLevel(logging.INFO)

_PERIOD = re.compile(r"^(all|\d{4}-(0[1-9]|1[0-2]))$")
_cache = {}


class HttpError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


# --- configuration -----------------------------------------------------------

def _config():
    """Secrets Manager JSON when SECRET_ARN is set, otherwise environment variables."""
    if "config" not in _cache:
        cfg = {k.lower(): v for k, v in os.environ.items()
               if k in ("DATABRICKS_HOST", "DATABRICKS_TOKEN", "DATABRICKS_WAREHOUSE_ID",
                        "DATABRICKS_CATALOG", "DATABRICKS_SCHEMA", "API_TOKEN")}
        arn = os.environ.get("SECRET_ARN")
        if arn:
            import boto3
            secret = boto3.client("secretsmanager").get_secret_value(SecretId=arn)["SecretString"]
            cfg.update({k.lower(): v for k, v in json.loads(secret).items()})
        _cache["config"] = cfg
    return _cache["config"]


def _source():
    if "source" not in _cache:
        if os.environ.get("DATA_SOURCE", "databricks") == "demo":
            _cache["source"] = DemoSource()
        else:
            c = _config()
            _cache["source"] = DatabricksSource(
                host=c["databricks_host"], token=c["databricks_token"],
                warehouse_id=c["databricks_warehouse_id"],
                catalog=c.get("databricks_catalog", "main"), schema=c.get("databricks_schema", "finance"),
            )
    return _cache["source"]


def _authorize(headers):
    token = _config().get("api_token", "")
    if not token:
        if os.environ.get("DATA_SOURCE") == "demo":
            return  # local development only
        raise HttpError(500, "Server misconfigured")  # fail closed
    supplied = headers.get("authorization", "")
    expected = f"Bearer {token}"
    if not hmac.compare_digest(supplied.encode(), expected.encode()):
        raise HttpError(401, "Unauthorized")


# --- validation --------------------------------------------------------------

def validate_transaction(body):
    if not isinstance(body, dict):
        raise HttpError(400, "Body must be a JSON object")
    type_ = body.get("type")
    allowed = {"income": analytics.INCOME_CATEGORIES, "expense": analytics.EXPENSE_CATEGORIES}
    if type_ not in allowed:
        raise HttpError(400, "type must be 'income' or 'expense'")
    category = body.get("category")
    if category not in allowed[type_]:
        raise HttpError(400, "Unknown category")
    try:
        day = date.fromisoformat(str(body.get("date")))
    except ValueError:
        raise HttpError(400, "date must be YYYY-MM-DD") from None
    if day.year < 2000 or day > date.today() + timedelta(days=366):
        raise HttpError(400, "date out of range")
    description = re.sub(r"[\x00-\x1f\x7f]+", " ", str(body.get("description", ""))).strip()
    if not 1 <= len(description) <= 80:
        raise HttpError(400, "description must be 1-80 characters")
    try:
        amount = Decimal(str(body.get("amount"))).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise HttpError(400, "amount must be a number") from None
    if not amount.is_finite() or not Decimal("0.01") <= amount <= Decimal("10000000"):
        raise HttpError(400, "amount out of range")
    return {"date": day.isoformat(), "type": type_, "category": category,
            "description": description, "amount": float(amount)}


def _goal(value):
    try:
        goal = float(value) if value is not None else analytics.DEFAULT_GOAL_RATE
    except (TypeError, ValueError):
        raise HttpError(400, "goal must be a number") from None
    if not math.isfinite(goal) or not 1 <= goal <= 60:
        raise HttpError(400, "goal must be between 1 and 60")
    return round(goal)


# --- routes ------------------------------------------------------------------

def _summary(q, _body):
    period = q.get("period", "all")
    if not _PERIOD.match(period):
        raise HttpError(400, "Invalid period")
    src = _source()
    try:
        data = analytics.summarize(src.monthly(), src.merchants(), period)
    except ValueError as e:
        raise HttpError(400, str(e)) from None
    data["meta"] = {"currency": "USD", "data_source": src.name,
                    "expense_categories": analytics.EXPENSE_CATEGORIES,
                    "income_categories": analytics.INCOME_CATEGORIES}
    return 200, data


def _insights(q, _body):
    src = _source()
    items = analytics.build_insights(src.monthly(), src.recurring(), _goal(q.get("goal")))
    return 200, {"insights": items, "total_gain": analytics.total_potential(items)}


def _list_transactions(q, _body):
    try:
        limit = min(max(int(q.get("limit", 15)), 1), 100)
    except ValueError:
        raise HttpError(400, "limit must be an integer") from None
    return 200, {"transactions": _source().recent(limit)}


def _create_transaction(_q, body):
    return 201, {"transaction": _source().add_transaction(validate_transaction(body))}


def _recommendations(_q, body):
    goal = _goal((body or {}).get("goal_rate") if isinstance(body, dict) else None)
    src = _source()
    monthly, recurring = src.monthly(), src.recurring()
    insights = analytics.build_insights(monthly, recurring, goal)
    context = ai.build_context(monthly, recurring, insights, goal)
    return 200, ai.recommend(context, insights)


ROUTES = {
    ("GET", "/api/summary"): _summary,
    ("GET", "/api/insights"): _insights,
    ("GET", "/api/transactions"): _list_transactions,
    ("POST", "/api/transactions"): _create_transaction,
    ("POST", "/api/recommendations"): _recommendations,
}


def _response(status, payload):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json", "Cache-Control": "no-store",
                    "X-Content-Type-Options": "nosniff"},
        "body": json.dumps(payload, ensure_ascii=False),
    }


def lambda_handler(event, _context=None):
    http = event.get("requestContext", {}).get("http", {})
    method, path = http.get("method", ""), event.get("rawPath", "").rstrip("/") or "/"
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    try:
        route = ROUTES.get((method, path))
        if route is None:
            if any(p == path for _, p in ROUTES):
                raise HttpError(405, "Method not allowed")
            raise HttpError(404, "Not found")
        _authorize(headers)
        body = None
        if method == "POST":
            raw = event.get("body") or ""
            if event.get("isBase64Encoded"):
                raw = base64.b64decode(raw).decode()
            if len(raw) > 10_000:
                raise HttpError(413, "Body too large")
            try:
                body = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                raise HttpError(400, "Invalid JSON") from None
        status, payload = route(event.get("queryStringParameters") or {}, body)
        return _response(status, payload)
    except HttpError as e:
        return _response(e.status, {"error": e.message})
    except DataSourceError:
        log.exception("Data source failure")
        return _response(502, {"error": "No se pudo consultar Databricks. Inténtalo de nuevo."})
    except Exception:
        log.exception("Unhandled error")
        return _response(500, {"error": "Internal error"})
