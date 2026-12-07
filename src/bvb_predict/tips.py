"""Tip ledger: the model's last pre-kickoff tip for every BVB match.

A *tip* is the scoreline with the most expected Kicktipp points (4 exact score, 3 goal
difference, 2 tendency). The expectation uses the Dixon-Coles score matrix, rescaled so its
win/draw/loss totals equal the ensemble forecast shown everywhere else. This is not always the
single most likely score: for BVB-Inter 1:1 is the most likely score, but an Inter win is more
likely than a draw, so 1:2 earns more points on average.

The ledger ``data/curated/bvb_tips.csv`` is stateful. Every run rewrites the tips of BVB
fixtures that kick off after ``as_of`` and leaves the rest alone, so each played match keeps
the forecast of the last run before its kickoff. It stores the inputs (lam, rho, probabilities)
so every tip can be recomputed. Results are not stored here; they come from ``bvb_matches.csv``.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .config import CURATED_DIR, FOCUS_TEAM
from .models.poisson import score_matrix

TIPS_PATH = CURATED_DIR / "bvb_tips.csv"
COLUMNS = ["match_id", "kickoff_utc", "competition", "round", "home_team", "away_team", "forecast_as_of",
           "tip_home", "tip_away", "p_tip", "exp_points", "p_win", "p_draw", "p_loss",
           "exp_goals_home", "exp_goals_away", "lam_home", "lam_away", "rho", "rule"]
MAX_TIP_GOALS = 5  # candidate tips 0:0 … 5:5

# Tip rules. v1 (published until 6 Dec 2026): the most likely score within the most likely outcome.
# v2 (from 7 Dec 2026): the score with the most expected Kicktipp points. Tips made under v1 are
# restored as published; their expected points were never recorded, so they stay empty.
TIP_RULE = "v2"
RULE_CHANGE = pd.Timestamp("2026-12-07T14:50:35Z")  # commit 0cf0695, when v2 went into the pipeline
PUBLISHED_RULE = "v1"


def kicktipp_points(tip_h: int, tip_a: int, h: int, a: int) -> int:
    """Kicktipp default: 4 exact score, 3 right goal difference (not for draws), 2 right tendency, else 0."""
    if (tip_h, tip_a) == (h, a):
        return 4
    if np.sign(tip_h - tip_a) != np.sign(h - a):
        return 0
    return 3 if h != a and tip_h - tip_a == h - a else 2


def outcome(h: int, a: int) -> int:
    return int(np.sign(h - a))


def forecast_matrix(lam_home: float, lam_away: float, rho: float,
                    p_home: float, p_draw: float, p_away: float) -> np.ndarray:
    """Score matrix whose home-win / draw / away-win totals equal the ensemble forecast."""
    m = score_matrix(lam_home, lam_away, rho)
    i, j = np.indices(m.shape)
    out = m.copy()
    for region, target in ((i > j, p_home), (i == j, p_draw), (i < j, p_away)):
        total = m[region].sum()
        if total > 0:
            out[region] = m[region] * target / total
    return out / out.sum()


def _points_tensor(shape: tuple[int, int]) -> dict[tuple[int, int], np.ndarray]:
    i, j = np.indices(shape)
    diff = i - j
    out = {}
    for th in range(MAX_TIP_GOALS + 1):
        for ta in range(MAX_TIP_GOALS + 1):
            same_tendency = np.sign(diff) == np.sign(th - ta)
            pts = np.where(same_tendency, 2, 0)
            pts = np.where(same_tendency & (diff != 0) & (diff == th - ta), 3, pts)
            pts = np.where((i == th) & (j == ta), 4, pts)
            out[(th, ta)] = pts
    return out


_POINTS: dict[tuple[int, int], dict] = {}


def tip(lam_home: float, lam_away: float, rho: float, p_home: float, p_draw: float,
        p_away: float) -> tuple[int, int, float, float]:
    """Tip with the most expected Kicktipp points: (home, away, P(exact score), expected points)."""
    m = forecast_matrix(lam_home, lam_away, rho, p_home, p_draw, p_away)
    table = _POINTS.setdefault(m.shape, _points_tensor(m.shape))
    ev = {t: float((m * pts).sum()) for t, pts in table.items()}
    h, a = max(ev, key=lambda t: (ev[t], m[t]))
    return h, a, float(m[h, a]), ev[(h, a)]


def tips_for(preds: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Tips for BVB's open fixtures that kick off after ``as_of``."""
    kick = pd.to_datetime(preds["kickoff_utc"], utc=True)
    bvb = preds[((preds.home_team == FOCUS_TEAM) | (preds.away_team == FOCUS_TEAM)) & (kick > as_of)]
    rows = []
    for r in bvb.itertuples(index=False):
        h, a, p, ev = tip(r.lam_home, r.lam_away, r.rho, r.p_home, r.p_draw, r.p_away)
        home = r.home_team == FOCUS_TEAM
        rows.append({
            "match_id": r.match_id, "kickoff_utc": pd.Timestamp(r.kickoff_utc).isoformat(),
            "competition": r.competition, "round": r.round, "home_team": r.home_team, "away_team": r.away_team,
            "forecast_as_of": as_of.isoformat(), "tip_home": h, "tip_away": a, "p_tip": round(p, 6), "exp_points": round(ev, 6),
            "p_win": r.p_home if home else r.p_away, "p_draw": r.p_draw, "p_loss": r.p_away if home else r.p_home,
            "exp_goals_home": r.exp_home_goals, "exp_goals_away": r.exp_away_goals,
            "lam_home": r.lam_home, "lam_away": r.lam_away, "rho": r.rho, "rule": TIP_RULE,
        })
    return pd.DataFrame(rows, columns=COLUMNS)


def restore_published(ledger: pd.DataFrame, published: pd.DataFrame,
                      before: pd.Timestamp = RULE_CHANGE) -> pd.DataFrame:
    """Put back the tips that were published before the rule change, as they were published.

    For every match that kicked off before ``before``, the row from ``published`` (the ledger as it
    stood before the change) replaces the row in ``ledger``. Its expected points and inputs were not
    recorded at the time, so those columns stay empty. Tips from later are kept as they are."""
    kick = pd.to_datetime(ledger["kickoff_utc"], utc=True, format="ISO8601")
    pub_kick = pd.to_datetime(published["kickoff_utc"], utc=True, format="ISO8601")
    pub = published[pub_kick < before].assign(rule=PUBLISHED_RULE)
    keep = ledger[(kick >= before) | ~ledger.match_id.isin(pub.match_id)]
    out = pd.concat([keep, pub.reindex(columns=COLUMNS)], ignore_index=True)
    out["rule"] = out["rule"].fillna(TIP_RULE)
    return out.sort_values("kickoff_utc").reset_index(drop=True)[COLUMNS]


def update_ledger(preds: pd.DataFrame, as_of: pd.Timestamp, path: Path = TIPS_PATH) -> pd.DataFrame:
    """Freeze tips of matches that kicked off by ``as_of``; replace all later ones with this run's.

    A tip made after ``as_of`` (a newer run) is kept too, so a backfill with an older ``--as-of``
    never overwrites a later forecast. To rebuild the ledger from scratch, delete the file first."""
    old = pd.read_csv(path) if path.exists() else pd.DataFrame(columns=COLUMNS)
    if len(old):
        kicked_off = pd.to_datetime(old["kickoff_utc"], utc=True, format="ISO8601") <= as_of
        newer = pd.to_datetime(old["forecast_as_of"], utc=True, format="ISO8601") > as_of
        frozen = old[kicked_off | newer]
    else:
        frozen = old
    new = tips_for(preds, as_of)
    out = pd.concat([frozen, new[~new.match_id.isin(frozen.match_id)]], ignore_index=True)
    out = out.sort_values("kickoff_utc").reset_index(drop=True)[COLUMNS]
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(path, index=False)
    return out

