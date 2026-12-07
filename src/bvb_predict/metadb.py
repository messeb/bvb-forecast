"""metaDb: the data product's own state (playbook "Building Your First Data Product").

A small embedded SQLite database that records pipeline runs, dataset versions,
contract quality results and user activities. The sidecar and the Streamlit app
read it for the observability port.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .config import METADB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id TEXT PRIMARY KEY, started_at TEXT, finished_at TEXT, status TEXT,
    as_of TEXT, product_version TEXT, steps TEXT, message TEXT
);
CREATE TABLE IF NOT EXISTS dataset_versions (
    run_id TEXT, dataset TEXT, path TEXT, rows INTEGER, sha256 TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS quality_results (
    run_id TEXT, contract TEXT, dataset TEXT, rule TEXT, dimension TEXT, status TEXT,
    observed TEXT, expected TEXT, checked_at TEXT
);
CREATE TABLE IF NOT EXISTS user_activities (
    ts TEXT, actor TEXT, activity TEXT, detail TEXT
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def connect(path: Path = METADB_PATH):
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    try:
        con.executescript(SCHEMA)
        yield con
        con.commit()
    finally:
        con.close()


def start_run(as_of: str, version: str, path: Path = METADB_PATH) -> str:
    run_id = uuid.uuid4().hex[:12]
    with connect(path) as con:
        con.execute("INSERT INTO pipeline_runs VALUES (?,?,?,?,?,?,?,?)",
                    (run_id, now(), None, "running", as_of, version, "[]", None))
    return run_id


def finish_run(run_id: str, status: str, steps: list[dict], message: str = "", path: Path = METADB_PATH) -> None:
    with connect(path) as con:
        con.execute("UPDATE pipeline_runs SET finished_at=?, status=?, steps=?, message=? WHERE run_id=?",
                    (now(), status, json.dumps(steps), message, run_id))


def record_dataset(run_id: str, dataset: str, file: Path, rows: int, sha: str, path: Path = METADB_PATH) -> None:
    with connect(path) as con:
        con.execute("INSERT INTO dataset_versions VALUES (?,?,?,?,?,?)",
                    (run_id, dataset, str(file), rows, sha, now()))


def record_quality(run_id: str, results: list[dict], path: Path = METADB_PATH) -> None:
    with connect(path) as con:
        con.executemany(
            "INSERT INTO quality_results VALUES (?,?,?,?,?,?,?,?,?)",
            [(run_id, r["contract"], r["dataset"], r["rule"], r.get("dimension", ""), r["status"],
              str(r.get("observed")), str(r.get("expected")), now()) for r in results],
        )


def log_activity(actor: str, activity: str, detail: str = "", path: Path = METADB_PATH) -> None:
    try:
        with connect(path) as con:
            con.execute("INSERT INTO user_activities VALUES (?,?,?,?)", (now(), actor, activity, detail))
    except sqlite3.Error:  # read-only deployments must not break the app
        pass


def query(sql: str, params: tuple = (), path: Path = METADB_PATH) -> list[dict]:
    if not path.exists():
        return []
    with connect(path) as con:
        con.row_factory = sqlite3.Row
        return [dict(r) for r in con.execute(sql, params).fetchall()]
