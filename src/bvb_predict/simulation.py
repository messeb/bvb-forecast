"""Monte Carlo season simulation.

Every open fixture is sampled from its ensemble-consistent Dixon-Coles score
matrix; finished results are fixed. Tables are ranked by points, goal
difference, goals scored, then a random draw (head-to-head is not modelled).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import RANDOM_SEED, SIMULATIONS
from .models.poisson import score_matrix

BL_ZONES = {
    "Champion": (1, 1),
    "Top 4 (Champions League)": (1, 4),
    "Europa League (5)": (5, 5),
    "Conference League (6)": (6, 6),
    "Relegation play-off (16)": (16, 16),
    "Relegated (17-18)": (17, 18),
}
UCL_ZONES = {
    "Top 8 (direct to round of 16)": (1, 8),
    "Play-offs (9-24)": (9, 24),
    "Eliminated (25-36)": (25, 36),
}


def _sample_scores(fixtures: pd.DataFrame, n: int, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Return (home_goals, away_goals) arrays of shape (n_fixtures, n)."""
    hg = np.empty((len(fixtures), n), dtype=np.int16)
    ag = np.empty((len(fixtures), n), dtype=np.int16)
    for i, r in enumerate(fixtures.itertuples(index=False)):
        mat = score_matrix(r.lam_home, r.lam_away, r.rho)
        cdf = np.cumsum(mat.ravel())
        idx = np.searchsorted(cdf, rng.random(n) * cdf[-1])
        hg[i], ag[i] = np.divmod(idx, mat.shape[1])
    return hg, ag


def simulate_table(results: pd.DataFrame, fixtures: pd.DataFrame, n: int = SIMULATIONS,
                   seed: int = RANDOM_SEED) -> dict:
    """Simulate a round-robin style table.

    ``results``: finished matches (home_team, away_team, home_goals, away_goals).
    ``fixtures``: open matches with lam_home, lam_away, rho.
    """
    rng = np.random.default_rng(seed)
    teams = sorted(set(results.home_team) | set(results.away_team) | set(fixtures.home_team)
                   | set(fixtures.away_team))
    idx = {t: i for i, t in enumerate(teams)}
    nt = len(teams)
    pts0, gd0, gf0 = np.zeros(nt), np.zeros(nt), np.zeros(nt)
    for r in results.itertuples(index=False):
        h, a = idx[r.home_team], idx[r.away_team]
        hg, ag = r.home_goals, r.away_goals
        gf0[h] += hg
        gf0[a] += ag
        gd0[h] += hg - ag
        gd0[a] += ag - hg
        pts0[h] += 3 if hg > ag else 1 if hg == ag else 0
        pts0[a] += 3 if ag > hg else 1 if hg == ag else 0

    pts = np.tile(pts0[:, None], (1, n))
    gd = np.tile(gd0[:, None], (1, n))
    gf = np.tile(gf0[:, None], (1, n))
    if len(fixtures):
        hg, ag = _sample_scores(fixtures, n, rng)
        hi = fixtures.home_team.map(idx).to_numpy()
        ai = fixtures.away_team.map(idx).to_numpy()
        hp = np.where(hg > ag, 3, np.where(hg == ag, 1, 0))
        ap = np.where(ag > hg, 3, np.where(hg == ag, 1, 0))
        np.add.at(pts, hi, hp)
        np.add.at(pts, ai, ap)
        np.add.at(gd, hi, hg - ag)
        np.add.at(gd, ai, ag - hg)
        np.add.at(gf, hi, hg)
        np.add.at(gf, ai, ag)
    key = pts * 1e6 + (gd + 500) * 1e3 + gf + rng.random((nt, n))
    order = np.argsort(-key, axis=0)
    pos = np.empty_like(order)
    pos[order, np.arange(n)] = np.arange(1, nt + 1)[:, None]
    return {"teams": teams, "points": pts, "goal_diff": gd, "goals_for": gf, "position": pos,
            "current_points": pts0, "current_gd": gd0, "current_gf": gf0, "n": n}


def summarise(sim: dict, zones: dict[str, tuple[int, int]]) -> pd.DataFrame:
    teams, pos, pts = sim["teams"], sim["position"], sim["points"]
    nt = len(teams)
    rows = []
    for i, t in enumerate(teams):
        row = {
            "team": t,
            "current_points": sim["current_points"][i],
            "current_goal_diff": sim["current_gd"][i],
            "exp_points": pts[i].mean(),
            "points_p10": np.percentile(pts[i], 10),
            "points_p90": np.percentile(pts[i], 90),
            "exp_goal_diff": sim["goal_diff"][i].mean(),
            "exp_position": pos[i].mean(),
            "median_position": float(np.median(pos[i])),
        }
        for zone, (lo, hi) in zones.items():
            row[f"p_{zone}"] = float(((pos[i] >= lo) & (pos[i] <= hi)).mean())
        for k in range(1, nt + 1):
            row[f"pos_{k}"] = float((pos[i] == k).mean())
        rows.append(row)
    return pd.DataFrame(rows).sort_values("exp_points", ascending=False).reset_index(drop=True)


def points_distribution(sim: dict, team: str) -> pd.DataFrame:
    i = sim["teams"].index(team)
    vals, counts = np.unique(sim["points"][i], return_counts=True)
    return pd.DataFrame({"team": team, "points": vals.astype(int), "probability": counts / sim["n"]})
