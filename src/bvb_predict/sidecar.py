"""Minimal sidecar (playbook MVP): four endpoints over the standard library.

    GET  /products          ODPS product descriptor (discovery)
    GET  /contracts         all ODCS contracts; /contracts/<name> for one (discovery)
    GET  /pipelines         recent runs, dataset versions and quality results (control/observability)
    POST /pipelines         start a pipeline run in the background (control)
    GET  /user-activities   recorded user activities (observability)
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import yaml

from . import metadb
from .config import PRODUCT_DIR
from .quality import load_contracts

_run_lock = threading.Lock()


def _json(handler: BaseHTTPRequestHandler, status: int, payload) -> None:
    body = json.dumps(payload, indent=1, default=str).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        path = self.path.rstrip("/") or "/"
        if path in ("/", "/products"):
            _json(self, 200, yaml.safe_load((PRODUCT_DIR / "odps.yaml").read_text(encoding="utf-8")))
        elif path == "/contracts":
            _json(self, 200, list(load_contracts().values()))
        elif path.startswith("/contracts/"):
            contracts = load_contracts()
            name = path.split("/", 2)[2]
            if name in contracts:
                _json(self, 200, contracts[name])
            else:
                _json(self, 404, {"error": f"unknown contract {name}"})
        elif path == "/pipelines":
            runs = metadb.query("SELECT * FROM pipeline_runs ORDER BY started_at DESC LIMIT 20")
            latest = runs[0]["run_id"] if runs else None
            _json(self, 200, {
                "running": _run_lock.locked(),
                "runs": runs,
                "datasets": metadb.query("SELECT * FROM dataset_versions WHERE run_id=?", (latest,)) if latest else [],
                "quality": metadb.query("SELECT * FROM quality_results WHERE run_id=?", (latest,)) if latest else [],
            })
        elif path == "/user-activities":
            _json(self, 200, metadb.query("SELECT * FROM user_activities ORDER BY ts DESC LIMIT 200"))
        else:
            _json(self, 404, {"error": "not found"})

    def do_POST(self):  # noqa: N802
        if self.path.rstrip("/") != "/pipelines":
            _json(self, 404, {"error": "not found"})
            return
        if _run_lock.locked():
            _json(self, 409, {"status": "already running"})
            return

        def work():
            from .pipeline import run
            with _run_lock:
                try:
                    run()
                except Exception:  # recorded in the metaDb by run()
                    pass

        threading.Thread(target=work, daemon=True).start()
        metadb.log_activity("sidecar", "pipeline_start", self.client_address[0])
        _json(self, 202, {"status": "started"})

    def log_message(self, fmt, *args):  # quieter default logging
        metadb.log_activity("sidecar", "http", fmt % args)


def serve(port: int = 8765) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"sidecar listening on http://127.0.0.1:{port} (products, contracts, pipelines, user-activities)")
    server.serve_forever()
