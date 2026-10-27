"""Run the dashboard locally with fictional data: python local_server.py [port]

Serves ../frontend and routes /api/* through the same Lambda handler used on AWS.
Binds to 127.0.0.1 only. Nothing leaves your machine (AI falls back to rules
unless AWS credentials with Bedrock access are present).
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

os.environ.setdefault("DATA_SOURCE", "demo")

import handler  # noqa: E402

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"


class Handler(BaseHTTPRequestHandler):
    def _api(self):
        url = urlsplit(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        event = {
            "requestContext": {"http": {"method": self.command}},
            "rawPath": url.path,
            "queryStringParameters": dict(parse_qsl(url.query)),
            "headers": dict(self.headers),
            "body": self.rfile.read(length).decode() if length else "",
        }
        res = handler.lambda_handler(event)
        self._send(res["statusCode"], res["body"].encode(), res["headers"]["Content-Type"])

    def _send(self, status, body, ctype):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path.startswith("/api/"):
            return self._api()
        target = (FRONTEND / ("index.html" if path == "/" else path.lstrip("/"))).resolve()
        if FRONTEND in target.parents and target.is_file():
            ctype = "text/html; charset=utf-8" if target.suffix == ".html" else "text/plain"
            return self._send(200, target.read_bytes(), ctype)
        self._send(404, json.dumps({"error": "Not found"}).encode(), "application/json")

    def do_POST(self):
        if urlsplit(self.path).path.startswith("/api/"):
            return self._api()
        self._send(404, b"{}", "application/json")


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    print(f"Dashboard at http://127.0.0.1:{port}  (data source: {os.environ['DATA_SOURCE']})")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
