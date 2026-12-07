"""Tip ledger: the model's last pre-kickoff tip for every BVB match.

A *tip* is one scoreline. It is the most likely score within the most likely outcome
(win, draw or loss from the ensemble probabilities), so it never contradicts the
headline forecast: if the opponent is favoured, the tip is an opponent win even when 1:1 is
the single most likely score.

The ledger ``data/curated/bvb_tips.csv`` is stateful. Every run rewrites the tips of BVB
fixtures that kick off after ``as_of`` and leaves the rest alone, so each played match keeps
the forecast of the last run before its kickoff. Results are not stored here; they come from
``bvb_matches.csv``.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .config import CURATED_DIR, FOCUS_TEAM
from .models.poisson import score_matrix

TIPS_PATH = CURATED_DIR / "bvb_tips.csv"
COLUMNS = ["match_id", "kickoff_utc", "competition", "round", "home_team", "away_team", "forecast_as_of",
           "tip_home", "tip_away", "p_tip", "p_win", "p_draw", "p_loss", "exp_goals_home", "exp_goals_away"]


def tip(lam_home: float, lam_away: float, rho: float, p_home: float, p_draw: float, p_away: float) -> tuple[int, int, float]:
    """Most likely scoreline within the most likely outcome; returns (home, away, probability)."""
    m = score_matrix(lam_home, lam_away, rho)
    i, j = np.indices(m.shape)
    outcome = int(np.argmax([p_home, p_draw, p_away]))
    mask = [i > j, i == j, i < j][outcome]
    masked = np.where(mask, m, -1.0)
    h, a = np.unravel_index(np.argmax(masked), m.shape)
    return int(h), int(a), float(m[h, a])


def tips_for(preds: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Tips for BVB's open fixtures that kick off after ``as_of``."""
    kick = pd.to_datetime(preds["kickoff_utc"], utc=True)
    bvb = preds[((preds.home_team == FOCUS_TEAM) | (preds.away_team == FOCUS_TEAM)) & (kick > as_of)]
    rows = []
    for r in bvb.itertuples(index=False):
        h, a, p = tip(r.lam_home, r.lam_away, r.rho, r.p_home, r.p_draw, r.p_away)
        home = r.home_team == FOCUS_TEAM
        rows.append({
            "match_id": r.match_id, "kickoff_utc": pd.Timestamp(r.kickoff_utc).isoformat(),
            "competition": r.competition, "round": r.round, "home_team": r.home_team, "away_team": r.away_team,
            "forecast_as_of": as_of.isoformat(), "tip_home": h, "tip_away": a, "p_tip": round(p, 6),
            "p_win": r.p_home if home else r.p_away, "p_draw": r.p_draw, "p_loss": r.p_away if home else r.p_home,
            "exp_goals_home": r.exp_home_goals, "exp_goals_away": r.exp_away_goals,
        })
    return pd.DataFrame(rows, columns=COLUMNS)


def update_ledger(preds: pd.DataFrame, as_of: pd.Timestamp, path: Path = TIPS_PATH) -> pd.DataFrame:
    """Freeze tips of matches that kicked off by ``as_of``; replace all later ones with this run's."""
    old = pd.read_csv(path) if path.exists() else pd.DataFrame(columns=COLUMNS)
    frozen = old[pd.to_datetime(old["kickoff_utc"], utc=True) <= as_of] if len(old) else old
    new = tips_for(preds, as_of)
    out = pd.concat([frozen, new[~new.match_id.isin(frozen.match_id)]], ignore_index=True)
    out = out.sort_values("kickoff_utc").reset_index(drop=True)[COLUMNS]
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(path, index=False)
    return out


def outcome(h: int, a: int) -> int:
    return int(np.sign(h - a))


def kicktipp_points(tip_h: int, tip_a: int, h: int, a: int) -> int:
    """Kicktipp default: 4 exact score, 3 right goal difference (not for draws), 2 right tendency, else 0."""
    if (tip_h, tip_a) == (h, a):
        return 4
    if outcome(tip_h, tip_a) != outcome(h, a):
        return 0
    return 3 if h != a and tip_h - tip_a == h - a else 2
