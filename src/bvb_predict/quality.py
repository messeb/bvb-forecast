"""Contract-driven data quality: the ODCS contract is the source of truth.

Supported checks (read from ``data_product/contracts/*.odcs.yaml``):

* schema: every declared property exists; ``required`` -> no nulls;
  ``unique`` -> no duplicates; ``logicalTypeOptions.minimum/maximum``
* quality rules of ``type: library``: ``rowCount``, ``nullValues``,
  ``duplicateValues``, ``invalidValues`` (with ``arguments.validValues``)
* quality rules of ``type: custom`` with ``engine: bvb_predict`` and an
  ``implementation`` name from ``CUSTOM_CHECKS``
* SLA ``latency`` on a timestamp element (freshness)
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from .config import CONTRACTS_DIR, ROOT


def load_contracts(directory: Path = CONTRACTS_DIR) -> dict[str, dict]:
    out = {}
    for path in sorted(directory.glob("*.odcs.yaml")):
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        out[doc["name"]] = doc
    return out


def _compare(observed: float, rule: dict) -> bool:
    ops = {
        "mustBe": lambda o, v: o == v,
        "mustNotBe": lambda o, v: o != v,
        "mustBeGreaterThan": lambda o, v: o > v,
        "mustBeGreaterOrEqualTo": lambda o, v: o >= v,
        "mustBeLessThan": lambda o, v: o < v,
        "mustBeLessOrEqualTo": lambda o, v: o <= v,
        "mustBeBetween": lambda o, v: v[0] <= o <= v[1],
    }
    for key, fn in ops.items():
        if key in rule:
            return bool(fn(observed, rule[key]))
    return True


def _expected(rule: dict) -> str:
    for key in ("mustBe", "mustNotBe", "mustBeGreaterThan", "mustBeGreaterOrEqualTo", "mustBeLessThan",
                "mustBeLessOrEqualTo", "mustBeBetween"):
        if key in rule:
            return f"{key} {rule[key]}"
    return ""


# --- custom checks -----------------------------------------------------------------
def _probabilities_sum_to_one(df: pd.DataFrame, columns: list[str], tolerance: float = 1e-6) -> float:
    s = df[columns].sum(axis=1)
    return float((np.abs(s - 1) > tolerance).sum())


def _probabilities_in_unit_interval(df: pd.DataFrame, columns: list[str]) -> float:
    vals = df[columns].to_numpy(float)
    return float(((vals < 0) | (vals > 1)).sum())


def _finished_have_scores(df: pd.DataFrame) -> float:
    fin = df["finished"].astype(str).str.lower().isin(["true", "1"])
    return float((fin & (df["home_goals"].isna() | df["away_goals"].isna())).sum())


def _no_self_matches(df: pd.DataFrame) -> float:
    return float((df["home_team"] == df["away_team"]).sum())


def _distribution_sums_to_one(df: pd.DataFrame, column: str, group: str | None = None,
                              tolerance: float = 1e-6) -> float:
    """Groups (or, without ``group``, the whole column) whose ``column`` does not sum to 1."""
    if group is None:
        return float(abs(df[column].sum() - 1) > tolerance)
    s = df.groupby(group)[column].sum()
    return float((np.abs(s - 1) > tolerance).sum())


def _dates_parse(df: pd.DataFrame, columns: list[str]) -> float:
    bad = 0
    for col in columns:
        vals = df[col].dropna().astype(str).str.strip()
        vals = vals[vals != ""]
        bad += int(pd.to_datetime(vals, errors="coerce", utc=True).isna().sum())
    return float(bad)


def _ordered_dates(df: pd.DataFrame, start: str, end: str) -> float:
    a = pd.to_datetime(df[start], errors="coerce", utc=True)
    b = pd.to_datetime(df[end], errors="coerce", utc=True)
    return float((a.notna() & b.notna() & (b < a)).sum())


def _group_sum_at_most(df: pd.DataFrame, group: list[str], column: str, limit_column: str | None = None,
                       limit: float | None = None, tolerance: float = 1e-6) -> float:
    """Groups whose sum of ``column`` exceeds a fixed ``limit`` or the group's ``limit_column``."""
    if df.empty:
        return 0.0
    if limit_column:
        g = df.groupby(group).agg(total=(column, "sum"), limit=(limit_column, "first"))
    else:
        g = df.groupby(group).agg(total=(column, "sum")).assign(limit=limit)
    return float((g["total"] > g["limit"] + tolerance).sum())


CUSTOM_CHECKS = {
    "dates_parse": _dates_parse,
    "ordered_dates": _ordered_dates,
    "group_sum_at_most": _group_sum_at_most,
    "probabilities_sum_to_one": _probabilities_sum_to_one,
    "probabilities_in_unit_interval": _probabilities_in_unit_interval,
    "finished_have_scores": _finished_have_scores,
    "no_self_matches": _no_self_matches,
    "distribution_sums_to_one": _distribution_sums_to_one,
}


def _result(contract, dataset, rule, dimension, ok, observed, expected) -> dict:
    return {"contract": contract, "dataset": dataset, "rule": rule, "dimension": dimension,
            "status": "passed" if ok else "failed", "observed": observed, "expected": expected}


def check_contract(contract: dict, root: Path = ROOT, as_of: datetime | None = None) -> list[dict]:
    results: list[dict] = []
    name = contract["name"]
    for obj in contract.get("schema", []):
        path = root / obj["physicalName"]
        ds = obj["name"]
        if not path.exists():
            results.append(_result(name, ds, "dataset exists", "completeness", False, "missing", str(path)))
            continue
        df = pd.read_csv(path, low_memory=False)
        results.append(_result(name, ds, "dataset exists", "completeness", True, len(df), "file present"))
        for prop in obj.get("properties", []):
            col = prop["name"]
            if col not in df.columns:
                results.append(_result(name, ds, f"{col}: column present", "conformity", False, "absent", "present"))
                continue
            if prop.get("required"):
                nulls = int(df[col].isna().sum())
                results.append(_result(name, ds, f"{col}: required", "completeness", nulls == 0, nulls, "0 nulls"))
            if prop.get("unique") or prop.get("primaryKey"):
                dup = int(df[col].duplicated().sum())
                results.append(_result(name, ds, f"{col}: unique", "uniqueness", dup == 0, dup, "0 duplicates"))
            opts = prop.get("logicalTypeOptions") or {}
            if "minimum" in opts or "maximum" in opts:
                vals = pd.to_numeric(df[col], errors="coerce").dropna()
                lo, hi = opts.get("minimum", -np.inf), opts.get("maximum", np.inf)
                bad = int(((vals < lo) | (vals > hi)).sum())
                results.append(_result(name, ds, f"{col}: range", "accuracy", bad == 0, bad, f"[{lo}, {hi}]"))
            if "enum" in opts:
                bad = int((~df[col].dropna().isin(opts["enum"])).sum())
                results.append(_result(name, ds, f"{col}: enum", "conformity", bad == 0, bad, "one of " + ", ".join(map(str, opts["enum"]))))
        for rule in obj.get("quality", []):
            rtype, dim = rule.get("type", "library"), rule.get("dimension", "")
            label = rule.get("name") or rule.get("metric") or rule.get("implementation")
            if rtype == "library":
                metric, args = rule["metric"], rule.get("arguments", {}) or {}
                cols = args.get("properties") or [c for c in [rule.get("property")] if c]
                if metric == "rowCount":
                    observed = len(df)
                elif metric == "nullValues":
                    observed = int(df[cols].isna().sum().sum())
                elif metric == "duplicateValues":
                    observed = int(df.duplicated(subset=cols).sum())
                elif metric == "invalidValues":
                    observed = int((~df[cols[0]].dropna().isin(args["validValues"])).sum())
                else:
                    continue
            elif rtype == "custom" and rule.get("engine") == "bvb_predict":
                fn = CUSTOM_CHECKS[rule["implementation"]]
                observed = fn(df, **(rule.get("arguments") or {}))
            else:
                continue
            results.append(_result(name, ds, label, dim, _compare(observed, rule), observed, _expected(rule)))
    # Freshness SLA (latency on a timestamp element), e.g. latest finished match age.
    as_of = as_of or datetime.now(timezone.utc)
    for sla in contract.get("slaProperties", []) or []:
        if sla.get("property") != "latency" or "element" not in sla:
            continue
        ds_name, col = sla["element"].split(".")
        obj = next((o for o in contract.get("schema", []) if o["name"] == ds_name), None)
        if obj is None or not (root / obj["physicalName"]).exists():
            continue
        df = pd.read_csv(root / obj["physicalName"], low_memory=False)
        ts = pd.to_datetime(df[col], utc=True, errors="coerce")
        now = pd.Timestamp(as_of)
        if "finished" in df.columns:
            # Result latency: how long the oldest past fixture has been waiting for its result
            # (0 when every match that kicked off has one, e.g. during an international break).
            done = df["finished"].astype(str).str.lower().isin(["true", "1"])
            waiting = ts[~done & (ts <= now - pd.Timedelta(hours=3))]
            age_days = (now - waiting.min()).total_seconds() / 86400 if len(waiting) else 0.0
        else:
            ts = ts[ts <= now]
            age_days = (now - ts.max()).total_seconds() / 86400 if len(ts) else np.inf
        limit = float(sla["value"]) * (1 if sla.get("unit", "d") in ("d", "day", "days") else 1 / 24)
        results.append(_result(name, ds_name, f"freshness: {col} age <= {sla['value']}{sla.get('unit', 'd')}",
                               "timeliness", age_days <= limit, round(age_days, 2), f"<= {limit} days"))
    return results


def run_all(root: Path = ROOT, as_of: datetime | None = None) -> list[dict]:
    results = []
    for contract in load_contracts(root / "data_product" / "contracts").values():
        results.extend(check_contract(contract, root, as_of))
    return results
