"""API-Football adapter (https://www.api-football.com): player absences.

The ``/injuries`` endpoint lists, per fixture, the players reported missing
("Missing Fixture") or doubtful ("Questionable") with a reason (injury,
suspension, illness). On the free plan only fixture dates from yesterday to
tomorrow are available, and only seasons up to 2024 by league, so the adapter
asks by date: every run fetches yesterday, today and tomorrow (3 of the 100 daily
requests) and keeps each day in the raw cache. Run the pipeline daily (or on match
days) and the cache holds every team's latest report.

Authentication: the key is sent in the ``x-apisports-key`` header from the
``API_FOOTBALL_KEY`` environment variable. In the Claude cloud environment the
network proxy injects the saved key, so no variable is needed there. Without a
key the feed is skipped and only the manual absences file is used.
"""

from __future__ import annotations

import difflib
import json
import logging
import os
import time
import unicodedata
from pathlib import Path

import pandas as pd
import requests

from ..config import RAW_DIR
from ..teams import canonical

log = logging.getLogger("bvb_predict")

BASE = "https://v3.football.api-sports.io"
CACHE_DIR = RAW_DIR / "apifootball"
REFETCH_AFTER_HOURS = 3
REPORT_MAX_AGE_DAYS = 21   # a team's latest report older than this is ignored
TIMEOUT = 30

_REASON_MAP = (
    ("suspen", "suspension"), ("red card", "suspension"), ("yellow card", "suspension"),
    ("illness", "illness"), ("virus", "illness"), ("flu", "illness"),
    ("personal", "personal"), ("family", "personal"), ("birth", "personal"),
    ("injur", "injury"), ("knock", "injury"), ("surgery", "injury"), ("broken", "injury"), ("fracture", "injury"),
    ("ligament", "injury"), ("acl", "injury"), ("muscle", "injury"), ("strain", "injury"), ("concussion", "injury"),
)
_NOT_ABSENT = ("coach", "decision", "inactive", "lack of match fitness")  # selection, not availability


def _key() -> str:
    # The placeholder is replaced by the cloud environment's network proxy; elsewhere a
    # real key must be set in API_FOOTBALL_KEY.
    # strip(): a key pasted into a secrets form often ends with a line break, which is not
    # allowed in an HTTP header.
    return (os.environ.get("API_FOOTBALL_KEY") or "").strip() or "proxy-injected"


def _get(path: str, params: dict) -> dict | None:
    try:
        resp = requests.get(f"{BASE}/{path}", params=params, headers={"x-apisports-key": _key()}, timeout=TIMEOUT)
    except requests.RequestException as err:
        log.warning("api-football %s unreachable: %s", path, err)
        return None
    if resp.status_code != 200:
        log.warning("api-football %s HTTP %s", path, resp.status_code)
        return None
    data = resp.json()
    errors = data.get("errors")
    if errors:
        log.warning("api-football %s %s: %s", path, params, errors)
        return None
    return data


def fetch_injuries(day: pd.Timestamp, refresh: bool = False) -> Path | None:
    """Download the injury list for one fixture date into the raw cache."""
    path = CACHE_DIR / f"injuries_{day:%Y-%m-%d}.json"
    if path.exists() and not refresh:
        age_h = (time.time() - path.stat().st_mtime) / 3600
        if age_h < REFETCH_AFTER_HOURS:
            return path
    data = _get("injuries", {"date": f"{day:%Y-%m-%d}"})
    if data is None:
        return path if path.exists() else None
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    log.info("api-football injuries %s: %d reports", f"{day:%Y-%m-%d}", data.get("results", 0))
    return path


def _norm(name: str) -> str:
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    drop = {"fc", "sv", "sc", "vfb", "vfl", "tsg", "cf", "ac", "as", "rc", "sk", "fk", "afc", "cd", "ssc", "1.",
            "1", "04", "05", "07", "1846", "1899", "29"}
    return " ".join(t for t in text.replace(".", ". ").replace("-", " ").split() if t not in drop)


def match_team(name: str, known: set[str]) -> str | None:
    """Map an API-Football club name to a canonical one from ``known``."""
    c = canonical(name)
    if c in known:
        return c
    targets = {_norm(k): k for k in known}
    hit = difflib.get_close_matches(_norm(name), list(targets), n=1, cutoff=0.85)
    return targets[hit[0]] if hit else None


def _reason(text: str | None) -> str:
    t = (text or "").lower()
    for needle, reason in _REASON_MAP:
        if needle in t:
            return reason
    return "other"


def parse(raw: dict, known: set[str]) -> pd.DataFrame:
    rows = []
    for item in raw.get("response") or []:
        team = match_team(item["team"]["name"], known)
        if team is None:
            continue
        pl = item["player"]
        if any(word in (pl.get("reason") or "").lower() for word in _NOT_ABSENT):
            continue
        rows.append({
            "team": team,
            "player": pl.get("name"),
            "api_player_id": pl.get("id"),
            "status": "doubtful" if (pl.get("type") or "").lower().startswith("question") else "out",
            "reason": _reason(pl.get("reason")),
            "detail": pl.get("reason"),
            "fixture_id": item["fixture"]["id"],
            "fixture_utc": item["fixture"]["date"],
            "league": item["league"]["name"],
        })
    return pd.DataFrame(rows)


def load(as_of: pd.Timestamp, known: set[str], refresh: bool = True) -> pd.DataFrame:
    """Current absences per team: the players in each team's latest report before ``as_of``.

    Fetches yesterday/today/tomorrow (relative to the wall clock, which is all the free
    plan serves), then reads every cached day."""
    if refresh:
        today = pd.Timestamp.now(tz="UTC").normalize()
        for offset in (-1, 0, 1):
            fetch_injuries(today + pd.Timedelta(days=offset))
    frames = []
    for path in sorted(CACHE_DIR.glob("injuries_*.json")):
        try:
            frames.append(parse(json.loads(path.read_text(encoding="utf-8")), known))
        except (ValueError, KeyError) as err:
            log.warning("unreadable api-football cache %s: %s", path.name, err)
    cols = ["team", "player", "status", "reason", "detail", "from_date", "source", "api_player_id"]
    if not frames:
        return pd.DataFrame(columns=cols)
    rep = pd.concat(frames, ignore_index=True)
    if rep.empty:
        return pd.DataFrame(columns=cols)
    rep["fixture_utc"] = pd.to_datetime(rep["fixture_utc"], utc=True)
    # Reports for fixtures up to a day after the as-of instant are pre-match information.
    rep = rep[rep["fixture_utc"] <= as_of + pd.Timedelta(days=1)]
    rep = rep[rep["fixture_utc"] >= as_of - pd.Timedelta(days=REPORT_MAX_AGE_DAYS)]
    if rep.empty:
        return pd.DataFrame(columns=cols)
    latest = rep.groupby("team")["fixture_utc"].transform("max")
    cur = rep[rep["fixture_utc"] == latest].drop_duplicates(["team", "player"])
    cur = cur.assign(from_date=cur["fixture_utc"].dt.strftime("%Y-%m-%d"),
                     source="api-football: " + cur["league"] + " fixture " + cur["fixture_id"].astype(str))
    return cur[cols].sort_values(["team", "player"]).reset_index(drop=True)
