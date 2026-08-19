"""Build the curated ``matches`` dataset (one row per match, all competitions).

Backbone: OpenLigaDB for BL1, BL2, DFB-Pokal and UCL (fixtures + results).
Enrichment: football-data.co.uk shots, xG and odds for German league matches,
joined on (division, season, home, away) because each league pairing is unique
within a season. Foreign domestic leagues are appended as additional results.
"""

from __future__ import annotations

import unicodedata

import numpy as np
import pandas as pd

from .config import COMPETITION_NAMES, CURRENT_SEASON, FOOTBALLDATA_FOREIGN
from .sources import footballdata, openligadb

COLUMNS = [
    "match_id", "competition", "competition_name", "season", "round", "round_order",
    "date", "kickoff_utc", "home_team", "away_team", "neutral", "finished",
    "home_goals", "away_goals", "home_goals_aet", "away_goals_aet", "home_pens", "away_pens",
    "home_shots", "away_shots", "home_sot", "away_sot", "home_xg", "away_xg",
    "odds_home", "odds_draw", "odds_away",
    "closing_odds_home", "closing_odds_draw", "closing_odds_away",
    "source",
]

ENRICH_COLS = [
    "home_shots", "away_shots", "home_sot", "away_sot", "home_xg", "away_xg",
    "odds_home", "odds_draw", "odds_away",
    "closing_odds_home", "closing_odds_draw", "closing_odds_away",
]

_NEUTRAL_ROUNDS = ("finale", "final", "endspiel", "finalspiel")


def _is_final(round_name: str | None) -> bool:
    if not round_name:
        return False
    r = round_name.lower().strip()
    return r in _NEUTRAL_ROUNDS or (r.endswith("finale") and not any(
        p in r for p in ("viertel", "halb", "achtel", "semi", "quarter")))


def _id_part(name: str) -> str:
    """ASCII letters and digits only, in pure Python so ids do not depend on the regex
    engine of the installed pandas (pyarrow strings treat accented letters differently)."""
    text = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode()
    return "".join(ch for ch in text if ch.isalnum())


def build_matches(refresh: bool = False, with_fixture_odds: bool = True) -> pd.DataFrame:
    old = openligadb.load(refresh=refresh)
    old["date"] = old["kickoff_utc"].dt.tz_convert("Europe/Berlin").dt.date
    old["match_id"] = old["competition"] + "-" + old["season"].astype(str) + "-" + old["source_match_id"]
    old["neutral"] = old["round"].map(_is_final)

    fd = footballdata.load(refresh=refresh)
    if with_fixture_odds:
        try:
            fx = footballdata.load_fixtures(refresh=refresh)
            fd = pd.concat([fd, fx], ignore_index=True)
        except RuntimeError:
            pass

    # --- enrich German league rows --------------------------------------------------
    german = fd[fd["division"].isin(["D1", "D2"])].copy()
    german["competition"] = german["division"].map({"D1": "BL1", "D2": "BL2"})
    # Prefer rows with a result over fixture rows when a pairing appears twice.
    german = german.sort_values("home_goals", na_position="first").drop_duplicates(
        ["competition", "season", "home_team", "away_team"], keep="last"
    )
    enrich = german[["competition", "season", "home_team", "away_team", *ENRICH_COLS]]
    old = old.merge(enrich, on=["competition", "season", "home_team", "away_team"], how="left")

    # --- foreign domestic leagues -----------------------------------------------------
    foreign = fd[fd["division"].isin(FOOTBALLDATA_FOREIGN)].copy()
    foreign = foreign.dropna(subset=["home_goals", "away_goals", "date"])
    foreign = foreign.drop_duplicates(["division", "season", "home_team", "away_team"], keep="first")
    foreign["competition"] = foreign["division"]
    foreign["match_id"] = (
        foreign["division"] + "-" + foreign["season"].astype(str) + "-"
        + foreign["home_team"].map(_id_part) + "-" + foreign["away_team"].map(_id_part)
    )
    foreign["kickoff_utc"] = pd.to_datetime(foreign["date"]).dt.tz_localize("UTC") + pd.Timedelta(hours=15)
    foreign["finished"] = True
    foreign["neutral"] = False
    foreign["round"] = None
    foreign["round_order"] = np.nan

    matches = pd.concat([old, foreign], ignore_index=True)
    matches["competition_name"] = matches["competition"].map(COMPETITION_NAMES)
    for col in COLUMNS:
        if col not in matches.columns:
            matches[col] = np.nan
    matches = matches[COLUMNS]
    matches["date"] = pd.to_datetime(matches["date"])
    matches["finished"] = matches["finished"].astype(bool)
    matches["neutral"] = matches["neutral"].astype(bool)
    matches = matches.sort_values(["kickoff_utc", "match_id"]).drop_duplicates("match_id")
    return matches.reset_index(drop=True)


def match_winner(row: pd.Series) -> str | None:
    """Who advanced / won, including extra time and penalties (cup ties)."""
    if not row["finished"]:
        return None
    hg, ag = row["home_goals"], row["away_goals"]
    if pd.notna(row.get("home_pens")) and pd.notna(row.get("away_pens")):
        hg, ag = row["home_pens"], row["away_pens"]
    elif pd.notna(row.get("home_goals_aet")) and pd.notna(row.get("away_goals_aet")):
        hg, ag = row["home_goals_aet"], row["away_goals_aet"]
    if hg > ag:
        return row["home_team"]
    if ag > hg:
        return row["away_team"]
    return "draw"


def outcome(home_goals: pd.Series, away_goals: pd.Series) -> pd.Series:
    """90-minute result as H / D / A."""
    return pd.Series(
        np.select([home_goals > away_goals, home_goals < away_goals], ["H", "A"], "D"),
        index=home_goals.index,
    )


def current_season(matches: pd.DataFrame) -> pd.DataFrame:
    return matches[matches["season"] == CURRENT_SEASON]
