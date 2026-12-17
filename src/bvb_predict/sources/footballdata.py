"""football-data.co.uk adapter: results with shots, xG and 1X2 odds.

German divisions enrich OpenLigaDB rows (join on date and teams); foreign
divisions contribute domestic results for European opponents.
"""

from __future__ import annotations

import io
import logging

import numpy as np
import pandas as pd

from ..config import (
    CURRENT_SEASON,
    FOOTBALLDATA_ENRICH,
    FOOTBALLDATA_FOREIGN,
    HISTORY_SEASONS,
    RAW_DIR,
)
from ..teams import canonical
from . import fetch_cached

log = logging.getLogger(__name__)

BASE = "https://football-data.co.uk/mmz4281/{code}/{div}.csv"
FIXTURES = "https://football-data.co.uk/fixtures.csv"

KEEP = {
    "HS": "home_shots", "AS": "away_shots",
    "HST": "home_sot", "AST": "away_sot",
    "HxG": "home_xg", "AxG": "away_xg",
    "HC": "home_corners", "AC": "away_corners",
}


def season_code(season: int) -> str:
    return f"{season % 100:02d}{(season + 1) % 100:02d}"


def _read_csv(path) -> pd.DataFrame:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    df = pd.read_csv(io.StringIO(text), on_bad_lines="skip")
    return df.dropna(axis=1, how="all").dropna(subset=["HomeTeam", "AwayTeam"])


def _odds(df: pd.DataFrame, prefix_sets: list[tuple[str, str, str]]) -> pd.DataFrame:
    """Pick the first available odds triple per row (average, then bet365)."""
    out = pd.DataFrame(index=df.index, columns=["odds_home", "odds_draw", "odds_away"], dtype=float)
    for h, d, a in prefix_sets:
        if {h, d, a} <= set(df.columns):
            mask = out["odds_home"].isna()
            out.loc[mask, "odds_home"] = pd.to_numeric(df.loc[mask, h], errors="coerce")
            out.loc[mask, "odds_draw"] = pd.to_numeric(df.loc[mask, d], errors="coerce")
            out.loc[mask, "odds_away"] = pd.to_numeric(df.loc[mask, a], errors="coerce")
    return out


PRE_MATCH = [("AvgH", "AvgD", "AvgA"), ("BbAvH", "BbAvD", "BbAvA"), ("B365H", "B365D", "B365A")]
CLOSING = [("AvgCH", "AvgCD", "AvgCA"), ("B365CH", "B365CD", "B365CA")]


XG_MAX = 10.0  # same bound as the matches contract


def implausible_stats(out: pd.DataFrame) -> pd.Series:
    """Rows whose match statistics contradict each other (an upstream typo or
    shifted columns), e.g. more shots on target than shots, or xG outside [0, 10]."""
    bad = pd.Series(False, index=out.index)
    for side in ("home", "away"):
        shots, sot, xg = out[f"{side}_shots"], out[f"{side}_sot"], out[f"{side}_xg"]
        bad |= (sot > shots) | (shots < 0) | (sot < 0) | (xg < 0) | (xg > XG_MAX)
    return bad


def _drop_implausible_stats(out: pd.DataFrame, division: str) -> None:
    """Blank the statistics of implausible rows; result and odds stay."""
    bad = implausible_stats(out)
    for _, row in out[bad].iterrows():
        log.warning("football-data %s %s %s v %s: implausible match statistics dropped",
                    division, row["date"], row["home_team"], row["away_team"])
    out.loc[bad, list(KEEP.values())] = np.nan


def parse(df: pd.DataFrame, division: str, season: int) -> pd.DataFrame:
    date = pd.to_datetime(df["Date"], dayfirst=True, errors="coerce")
    out = pd.DataFrame(
        {
            "source": "football-data",
            "division": division,
            "season": season,
            "date": date.dt.date,
            "kickoff_local": df.get("Time"),
            "home_team": df["HomeTeam"].map(canonical),
            "away_team": df["AwayTeam"].map(canonical),
            "home_goals": pd.to_numeric(df.get("FTHG"), errors="coerce"),
            "away_goals": pd.to_numeric(df.get("FTAG"), errors="coerce"),
        }
    )
    for src, dst in KEEP.items():
        out[dst] = pd.to_numeric(df[src], errors="coerce") if src in df.columns else np.nan
    _drop_implausible_stats(out, division)
    pre = _odds(df, PRE_MATCH)
    close = _odds(df, CLOSING).add_prefix("closing_")
    return pd.concat([out, pre, close], axis=1)


def load(refresh: bool = False, divisions: list[str] | None = None) -> pd.DataFrame:
    divisions = divisions or (FOOTBALLDATA_ENRICH + FOOTBALLDATA_FOREIGN)
    frames = []
    for div in divisions:
        for season in HISTORY_SEASONS:
            code = season_code(season)
            path = RAW_DIR / "football-data" / f"{div}_{code}.csv"
            fetch_cached(BASE.format(code=code, div=div), path, refresh=refresh or season == CURRENT_SEASON)
            frames.append(parse(_read_csv(path), div, season))
    return pd.concat(frames, ignore_index=True)


def load_fixtures(refresh: bool = True) -> pd.DataFrame:
    """Upcoming (current round) fixtures with pre-match odds."""
    path = RAW_DIR / "football-data" / "fixtures.csv"
    fetch_cached(FIXTURES, path, refresh=refresh)
    df = _read_csv(path)
    parts = []
    for div, grp in df.groupby("Div"):
        parts.append(parse(grp, div, CURRENT_SEASON))
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
