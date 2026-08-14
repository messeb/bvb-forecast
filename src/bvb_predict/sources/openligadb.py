"""OpenLigaDB adapter (https://api.openligadb.de): fixtures and results for the
Bundesliga, 2. Bundesliga, DFB-Pokal and the UEFA Champions League.

OpenLigaDB is a community-maintained open data source with the same results that
kicker.de publishes; kicker.de itself blocks automated clients with a captcha, so
it is not scraped.
"""

from __future__ import annotations

import json

import pandas as pd

from ..config import CURRENT_SEASON, OPENLIGADB_FEEDS, RAW_DIR
from ..teams import canonical
from . import fetch_cached

BASE = "https://api.openligadb.de/getmatchdata/{shortcut}/{season}"


def _result(match: dict, kinds: tuple[str, ...]) -> tuple[int, int] | None:
    for kind in kinds:
        for r in match.get("matchResults") or []:
            if r.get("resultTypeKind") == kind or r.get("resultName") == kind:
                return int(r["pointsTeam1"]), int(r["pointsTeam2"])
    return None


def parse(raw: list[dict], competition: str, season: int) -> pd.DataFrame:
    rows = []
    for m in raw:
        ft90 = _result(m, ("After90Minutes", "Endergebnis"))
        aet = _result(m, ("AfterExtraTime", "nach Verlängerung", "n.V."))
        pens = _result(m, ("AfterPenalties", "nach Elfmeterschießen", "i.E."))
        finished = bool(m.get("matchIsFinished")) and ft90 is not None
        loc = m.get("location") or {}
        rows.append(
            {
                "source": "openligadb",
                "source_match_id": str(m["matchID"]),
                "competition": competition,
                "season": season,
                "round": (m.get("group") or {}).get("groupName"),
                "round_order": (m.get("group") or {}).get("groupOrderID"),
                "kickoff_utc": m.get("matchDateTimeUTC"),
                "home_team": canonical(m["team1"]["teamName"]),
                "away_team": canonical(m["team2"]["teamName"]),
                "home_goals": ft90[0] if finished else None,
                "away_goals": ft90[1] if finished else None,
                "home_goals_aet": aet[0] if (finished and aet) else None,
                "away_goals_aet": aet[1] if (finished and aet) else None,
                "home_pens": pens[0] if (finished and pens) else None,
                "away_pens": pens[1] if (finished and pens) else None,
                "finished": finished,
                "stadium": loc.get("locationStadium"),
                "city": loc.get("locationCity"),
            }
        )
    return pd.DataFrame(rows)


def load(refresh: bool = False) -> pd.DataFrame:
    frames = []
    for (competition, season), shortcut in OPENLIGADB_FEEDS.items():
        path = RAW_DIR / "openligadb" / f"{competition}_{season}.json"
        fetch_cached(
            BASE.format(shortcut=shortcut, season=season),
            path,
            refresh=refresh or season == CURRENT_SEASON,
        )
        raw = json.loads(path.read_text(encoding="utf-8"))
        frames.append(parse(raw, competition, season))
    df = pd.concat(frames, ignore_index=True)
    df["kickoff_utc"] = pd.to_datetime(df["kickoff_utc"], utc=True)
    return df
