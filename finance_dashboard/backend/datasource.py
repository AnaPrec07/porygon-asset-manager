"""Data sources: Databricks SQL (production) and in-memory demo (local dev, tests).

The Databricks source calls the SQL Statement Execution REST API with the
standard library only, so the Lambda package has no third-party dependencies.
Every value is sent as a bound parameter; table names come from validated config.
"""
import json
import re
import threading
import urllib.error
import urllib.request
import uuid

import demo_data

_IDENT = re.compile(r"^[A-Za-z0-9_]+$")
_INT_TYPES = {"BYTE", "SHORT", "INT", "LONG"}
_FLOAT_TYPES = {"FLOAT", "DOUBLE", "DECIMAL"}


class DataSourceError(Exception):
    """Upstream data store failed. The message is safe to log, not to show."""


class DemoSource:
    name = "demo"

    def __init__(self):
        self._txs = demo_data.generate()
        self._lock = threading.Lock()

    def monthly(self):
        return demo_data.monthly_rows(self._txs)

    def merchants(self):
        return demo_data.merchant_rows(self._txs)

    def recurring(self):
        return demo_data.recurring_rows(self._txs)

    def recent(self, limit):
        return sorted(self._txs, key=lambda t: (t["date"], t["id"]), reverse=True)[:limit]

    def add_transaction(self, tx):
        row = {"id": str(uuid.uuid4()), **tx}
        with self._lock:
            self._txs.append(row)
        return row


class DatabricksSource:
    name = "databricks"

    def __init__(self, host, token, warehouse_id, catalog, schema, timeout=28):
        for label, value in (("catalog", catalog), ("schema", schema)):
            if not _IDENT.match(value or ""):
                raise ValueError(f"Invalid Databricks {label} name")
        if not re.match(r"^[A-Za-z0-9.-]+$", host or ""):
            raise ValueError("Invalid Databricks host")
        self._url = f"https://{host}/api/2.0/sql/statements"
        self._token = token
        self._warehouse = warehouse_id
        self._ns = f"`{catalog}`.`{schema}`"
        self._timeout = timeout

    # -- reads (aggregated by the gold views) ---------------------------------
    def monthly(self):
        return self._query(f"SELECT month, type, category, total, txn_count, small_total FROM {self._ns}.gold_monthly_category")

    def merchants(self):
        return self._query(f"SELECT month, description, category, total FROM {self._ns}.gold_merchants")

    def recurring(self):
        return self._query(f"SELECT description, category, avg_amount, months_seen FROM {self._ns}.gold_recurring")

    def recent(self, limit):
        return self._query(
            f"SELECT id, CAST(date AS STRING) AS date, type, category, description, amount "
            f"FROM {self._ns}.transactions ORDER BY date DESC, id LIMIT :limit",
            {"limit": (int(limit), "INT")},
        )

    # -- write ----------------------------------------------------------------
    def add_transaction(self, tx):
        row = {"id": str(uuid.uuid4()), **tx}
        self._query(
            f"INSERT INTO {self._ns}.transactions (id, date, type, category, description, amount) "
            f"VALUES (:id, CAST(:date AS DATE), :type, :category, :description, CAST(:amount AS DECIMAL(12,2)))",
            {k: (str(v), "STRING") for k, v in row.items()},
        )
        return row

    # -- plumbing -------------------------------------------------------------
    def _query(self, statement, params=None):
        body = {
            "warehouse_id": self._warehouse,
            "statement": statement,
            "wait_timeout": "25s",
            "on_wait_timeout": "CANCEL",
            "format": "JSON_ARRAY",
            "disposition": "INLINE",
            "parameters": [{"name": n, "value": v, "type": t} for n, (v, t) in (params or {}).items()],
        }
        req = urllib.request.Request(
            self._url, data=json.dumps(body).encode(), method="POST",
            headers={"Authorization": f"Bearer {self._token}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                payload = json.load(resp)
        except urllib.error.HTTPError as e:
            raise DataSourceError(f"Databricks HTTP {e.code}: {e.read()[:300]!r}") from e
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            raise DataSourceError(f"Databricks request failed: {e}") from e

        state = payload.get("status", {}).get("state")
        if state != "SUCCEEDED":
            err = payload.get("status", {}).get("error", {}).get("message", "")
            raise DataSourceError(f"Databricks statement {state}: {err[:300]}")

        cols = payload.get("manifest", {}).get("schema", {}).get("columns", [])
        rows = payload.get("result", {}).get("data_array", []) or []
        return [{c["name"]: _convert(v, c["type_name"]) for c, v in zip(cols, row)} for row in rows]


def _convert(value, type_name):
    if value is None:
        return None
    if type_name in _INT_TYPES:
        return int(value)
    if type_name in _FLOAT_TYPES:
        return float(value)
    return value
