"""ShipReady web app server (Fireworks version). Stdlib only, no deps.
Run: python app.py  ->  http://localhost:8000
POST /api/analyze {"text": "..."} -> JSON report.
"""
import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from shipready_engine import analyze, format_report
from llm import enrich

MAX_BODY = 65536

WEB = Path(__file__).parent / "web"


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(WEB), **kw)

    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/health":
            return self._json(200, {"ok": True, "service": "shipready"})
        return super().do_GET()

    def do_POST(self):
        if self.path != "/api/analyze":
            return self._json(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            return self._json(400, {"error": "bad Content-Length"})
        if length > MAX_BODY:
            return self._json(413, {"error": f"body over {MAX_BODY} bytes"})
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self._json(400, {"error": "invalid JSON"})
        text = payload.get("text", "")
        if not isinstance(text, str):
            return self._json(400, {"error": "text must be a string"})
        report = analyze(text)
        report["exec_brief"] = enrich(format_report(report), text)
        return self._json(200, report)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print("ShipReady web app: http://localhost:8000")
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
