import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

os.environ["DATA_SOURCE"] = "demo"
os.environ.pop("SECRET_ARN", None)
os.environ.pop("API_TOKEN", None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import ai  # noqa: E402
import analytics  # noqa: E402
import datasource  # noqa: E402
import demo_data  # noqa: E402
import handler  # noqa: E402


def call(method, path, query=None, body=None, headers=None):
    event = {"requestContext": {"http": {"method": method}}, "rawPath": path,
             "queryStringParameters": query or {}, "headers": headers or {},
             "body": json.dumps(body) if body is not None else ""}
    res = handler.lambda_handler(event)
    return res["statusCode"], json.loads(res["body"])


class AnalyticsTests(unittest.TestCase):
    def setUp(self):
        txs = demo_data.generate()
        self.monthly = demo_data.monthly_rows(txs)
        self.merchants = demo_data.merchant_rows(txs)
        self.recurring = demo_data.recurring_rows(txs)

    def test_demo_is_deterministic(self):
        self.assertEqual(demo_data.generate(), demo_data.generate())

    def test_summary_all_matches_month_sum(self):
        all_ = analytics.summarize(self.monthly, self.merchants, "all")
        one = [analytics.summarize(self.monthly, self.merchants, m)["kpis"] for m in all_["months"]]
        self.assertAlmostEqual(all_["kpis"]["income"], sum(k["income"] for k in one), places=1)
        self.assertAlmostEqual(all_["kpis"]["spent"], sum(k["spent"] for k in one), places=1)
        self.assertNotIn("Ahorro", [c["category"] for c in all_["categories"]])

    def test_unknown_period(self):
        with self.assertRaises(ValueError):
            analytics.summarize(self.monthly, self.merchants, "2030-01")

    def test_recurring_detects_subscriptions_only(self):
        names = {r["description"] for r in self.recurring}
        self.assertEqual(names, {"Streaming de video", "Música en línea", "Gimnasio Fit"})  # Servicios (cloud storage) is excluded by design

    def test_insights_sorted_and_goal_excluded_from_total(self):
        items = analytics.build_insights(self.monthly, self.recurring, 20)
        gains = [i["gain"] for i in items]
        self.assertEqual(gains, sorted(gains, reverse=True))
        self.assertTrue(any(i["kind"] == "goal" for i in items))
        self.assertAlmostEqual(analytics.total_potential(items), sum(i["gain"] for i in items if i["kind"] != "goal"), places=1)

    def test_no_income_does_not_divide_by_zero(self):
        rows = [{"month": "2026-01", "type": "expense", "category": "Vivienda", "total": 500, "txn_count": 1, "small_total": 0}]
        self.assertEqual(analytics.summarize(rows, [], "all")["kpis"]["rate"], 0)
        self.assertEqual(analytics.build_insights(rows, [], 20), [])


class AITests(unittest.TestCase):
    def setUp(self):
        txs = demo_data.generate()
        self.monthly, self.recurring = demo_data.monthly_rows(txs), demo_data.recurring_rows(txs)
        self.insights = analytics.build_insights(self.monthly, self.recurring, 20)
        self.ctx = ai.build_context(self.monthly, self.recurring, self.insights, 20)

    def test_context_has_no_raw_transactions(self):
        text = json.dumps(self.ctx)
        self.assertNotIn("Supermercado", text)
        self.assertNotIn("Restaurante", text)

    def test_parse_json_handles_fences_and_prose(self):
        self.assertEqual(ai.parse_json('```json\n{"a": 1}\n```'), {"a": 1})
        self.assertEqual(ai.parse_json('Claro: {"a": 1} listo'), {"a": 1})
        self.assertIsNone(ai.parse_json("no json"))

    def test_sanitize_clamps_and_drops_bad_items(self):
        out = ai.sanitize({"summary": "x", "recommendations": [
            {"title": "A", "action": "do", "monthly_savings": 10**9, "priority": "URGENT"},
            {"title": "B", "action": "do", "monthly_savings": "nan"},
            {"title": "", "action": "missing title"},
            "junk",
        ]}, self.ctx)
        self.assertEqual(len(out["recommendations"]), 2)
        self.assertEqual(out["recommendations"][0]["monthly_savings"], self.ctx["avg_monthly_spending"])
        self.assertEqual(out["recommendations"][0]["priority"], "media")
        self.assertEqual(out["recommendations"][1]["monthly_savings"], 0.0)
        self.assertIsNone(ai.sanitize({"recommendations": []}, self.ctx))
        self.assertIsNone(ai.sanitize("text", self.ctx))

    def test_bedrock_success(self):
        reply = json.dumps({"summary": "ok", "recommendations": [{"title": "T", "action": "A", "monthly_savings": 50, "priority": "alta"}], "plan": "p"})
        with mock.patch.object(ai, "_invoke_bedrock", return_value=reply):
            out = ai.recommend(self.ctx, self.insights)
        self.assertEqual(out["source"], "bedrock")
        self.assertEqual(out["recommendations"][0]["monthly_savings"], 50)

    def test_bedrock_failure_or_garbage_falls_back(self):
        for side in ({"side_effect": RuntimeError("AccessDenied")}, {"return_value": "not json"}):
            with mock.patch.object(ai, "_invoke_bedrock", **side):
                out = ai.recommend(self.ctx, self.insights)
            self.assertEqual(out["source"], "rules")
            self.assertTrue(out["recommendations"])


class HandlerTests(unittest.TestCase):
    def setUp(self):
        handler._cache.clear()

    def test_summary_and_insights(self):
        status, body = call("GET", "/api/summary")
        self.assertEqual(status, 200)
        self.assertEqual(body["meta"]["data_source"], "demo")
        self.assertEqual(len(body["months"]), 6)
        status, body = call("GET", "/api/insights", {"goal": "20"})
        self.assertEqual(status, 200)
        self.assertGreater(body["total_gain"], 0)

    def test_bad_inputs(self):
        self.assertEqual(call("GET", "/api/summary", {"period": "'; DROP TABLE x"})[0], 400)
        self.assertEqual(call("GET", "/api/summary", {"period": "2030-01"})[0], 400)
        self.assertEqual(call("GET", "/api/insights", {"goal": "abc"})[0], 400)
        self.assertEqual(call("GET", "/api/insights", {"goal": "nan"})[0], 400)
        self.assertEqual(call("GET", "/api/nope")[0], 404)
        self.assertEqual(call("DELETE", "/api/summary")[0], 405)

    def test_create_transaction(self):
        tx = {"date": "2026-09-30", "type": "expense", "category": "Ropa", "description": "Abrigo", "amount": "49.99"}
        status, body = call("POST", "/api/transactions", body=tx)
        self.assertEqual(status, 201)
        self.assertEqual(body["transaction"]["amount"], 49.99)
        self.assertEqual(call("GET", "/api/transactions", {"limit": "1"})[1]["transactions"][0]["description"], "Abrigo")

    def test_transaction_validation(self):
        good = {"date": "2026-09-30", "type": "expense", "category": "Ropa", "description": "x", "amount": 5}
        for patch in ({"type": "refund"}, {"category": "Salario"}, {"date": "30/09/2026"}, {"amount": -5},
                      {"amount": "NaN"}, {"amount": "1e12"}, {"description": ""}, {"description": "a" * 81}):
            self.assertEqual(call("POST", "/api/transactions", body={**good, **patch})[0], 400, patch)
        self.assertEqual(call("POST", "/api/transactions", body=[1])[0], 400)

    def test_recommendations_fall_back_without_aws(self):
        status, body = call("POST", "/api/recommendations", body={"goal_rate": 25})
        self.assertEqual(status, 200)
        self.assertIn(body["source"], ("rules", "bedrock"))
        self.assertEqual(call("POST", "/api/recommendations", body={"goal_rate": 500})[0], 400)

    def test_auth(self):
        with mock.patch.dict(os.environ, {"API_TOKEN": "s3cret"}):
            handler._cache.clear()
            self.assertEqual(call("GET", "/api/summary")[0], 401)
            self.assertEqual(call("GET", "/api/summary", headers={"Authorization": "Bearer wrong"})[0], 401)
            self.assertEqual(call("GET", "/api/summary", headers={"Authorization": "Bearer s3cret"})[0], 200)

    def test_missing_token_fails_closed_outside_demo(self):
        with mock.patch.dict(os.environ, {"DATA_SOURCE": "databricks"}):
            handler._cache.clear()
            self.assertEqual(call("GET", "/api/summary")[0], 500)


class DatabricksSourceTests(unittest.TestCase):
    def make(self):
        return datasource.DatabricksSource("dbc-123.cloud.databricks.com", "tok", "wh1", "main", "finance")

    def test_rejects_bad_identifiers(self):
        with self.assertRaises(ValueError):
            datasource.DatabricksSource("h.com", "t", "w", "main; DROP", "finance")
        with self.assertRaises(ValueError):
            datasource.DatabricksSource("evil.com/x?", "t", "w", "main", "finance")

    def test_query_parses_types_and_binds_params(self):
        resp = {"status": {"state": "SUCCEEDED"},
                "manifest": {"schema": {"columns": [{"name": "month", "type_name": "STRING"}, {"name": "total", "type_name": "DOUBLE"},
                                                    {"name": "txn_count", "type_name": "LONG"}]}},
                "result": {"data_array": [["2026-09", "12.5", "3"]]}}
        sent = {}

        class FakeResp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return json.dumps(resp).encode()

        def fake_urlopen(req, timeout):
            sent["body"] = json.loads(req.data)
            sent["auth"] = req.headers["Authorization"]
            return FakeResp()

        with mock.patch("urllib.request.urlopen", fake_urlopen):
            src = self.make()
            self.assertEqual(src.monthly(), [{"month": "2026-09", "total": 12.5, "txn_count": 3}])
            src.add_transaction({"date": "2026-09-01", "type": "expense", "category": "Ropa",
                                 "description": "x'); DROP TABLE t;--", "amount": 5.0})
        self.assertEqual(sent["auth"], "Bearer tok")
        stmt = sent["body"]["statement"]
        self.assertNotIn("DROP", stmt)  # user text only travels as a bound parameter
        self.assertIn("DROP TABLE t", [p["value"] for p in sent["body"]["parameters"] if p["name"] == "description"][0])

    def test_failed_statement_raises(self):
        class FakeResp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return json.dumps({"status": {"state": "FAILED", "error": {"message": "boom"}}}).encode()

        with mock.patch("urllib.request.urlopen", lambda req, timeout: FakeResp()):
            with self.assertRaises(datasource.DataSourceError):
                self.make().monthly()


if __name__ == "__main__":
    unittest.main()
