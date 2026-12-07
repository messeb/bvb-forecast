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


# ---------------------------------------------------------------------------------
# Champions League knockout rounds (format since 2024/25)
# ---------------------------------------------------------------------------------
UCL_STAGES = ["League phase", "Knockout play-offs", "Round of 16", "Quarter-finals", "Semi-finals", "Final",
              "Winner"]
UCL_STAGE_COLUMNS = ["p_knockout_phase", "p_round_of_16", "p_quarter_final", "p_semi_final", "p_final", "p_winner"]


def team_rate(params: dict, attacker: str, defender: str, at_home: bool) -> float:
    """Expected goals of ``attacker`` against ``defender`` from the published Poisson parameters."""
    p = params["poisson"]
    lg = p["team_league"]
    z = p["intercept"] + (p["home"] if at_home else 0.0)
    z += p["attack"].get(attacker, 0.0) + p["defence"].get(defender, 0.0)
    z += p["league_attack"].get(lg.get(attacker, "OTHER"), 0.0)
    z += p["league_defence"].get(lg.get(defender, "OTHER"), 0.0)
    return float(np.exp(z))


def _rate_matrices(params: dict, teams: list[str]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(home, away, neutral) goal rates: ``home[i, j]`` = goals of i hosting j, ``away[i, j]`` = goals of j at i."""
    nt = len(teams)
    home, away, neutral = np.empty((nt, nt)), np.empty((nt, nt)), np.empty((nt, nt))
    for i, a in enumerate(teams):
        for j, b in enumerate(teams):
            home[i, j] = team_rate(params, a, b, True)
            away[i, j] = team_rate(params, b, a, False)
            neutral[i, j] = team_rate(params, a, b, False)
    return home, away, neutral


def _decide(high, low, agg_high, agg_low, et_high, et_low, rng):
    """Winner after aggregate, extra time (30 min) and a coin-flip shoot-out."""
    agg_high, agg_low = agg_high + 0, agg_low + 0
    level = agg_high == agg_low
    agg_high = agg_high + np.where(level, et_high, 0)
    agg_low = agg_low + np.where(level, et_low, 0)
    pens = rng.random(len(high)) < 0.5
    high_wins = (agg_high > agg_low) | ((agg_high == agg_low) & pens)
    return np.where(high_wins, high, low)


def _two_legs(high, low, rates, rng):
    """Two-legged tie; ``high`` (better league-phase rank) hosts the second leg."""
    home, away, _ = rates
    low_1, high_1 = rng.poisson(home[low, high]), rng.poisson(away[low, high])
    high_2, low_2 = rng.poisson(home[high, low]), rng.poisson(away[high, low])
    et_high, et_low = rng.poisson(home[high, low] / 3), rng.poisson(away[high, low] / 3)
    return _decide(high, low, high_1 + high_2, low_1 + low_2, et_high, et_low, rng)


def _final(a, b, rates, rng):
    _, _, neutral = rates
    ga, gb = rng.poisson(neutral[a, b]), rng.poisson(neutral[b, a])
    eta, etb = rng.poisson(neutral[a, b] / 3), rng.poisson(neutral[b, a] / 3)
    return _decide(a, b, ga, gb, eta, etb, rng)


def simulate_ucl_knockout(sim: dict, params: dict, seed: int = RANDOM_SEED) -> pd.DataFrame:
    """Continue every simulated league phase through the knockout bracket.

    Seeding follows the 2024/25 format: 9-24 play off (9/10 v 23/24, 11/12 v 21/22, 13/14 v 19/20,
    15/16 v 17/18), the winners meet 7/8, 5/6, 3/4 and 1/2 in the round of 16, and the bracket is fixed
    from there (1/2 v 7/8 and 3/4 v 5/6 ties meet in the quarter-finals, 1 and 2 in opposite halves).
    Which of each seeded pair gets which opponent is drawn at random. The better-ranked team hosts the
    second leg; level ties go to 30 minutes of extra time and then a 50/50 shoot-out. The final is neutral.
    Returns, per team, the probability of reaching each stage (``p_knockout_phase`` = top 24) and the most likely last stage.
    """
    rng = np.random.default_rng(seed + 1)
    teams, pos, n = sim["teams"], sim["position"], sim["n"]
    rates = _rate_matrices(params, teams)
    ranked = np.argsort(pos, axis=0)  # ranked[k, r] = team index finishing k+1 in run r
    stage = np.zeros((len(teams), n), dtype=np.int8)
    runs = np.arange(n)

    def reach(team_idx, level):
        np.maximum.at(stage, (team_idx, runs), level)

    for k in range(8, 24):
        reach(ranked[k], 1)
    for k in range(8):
        reach(ranked[k], 2)

    def seed_of(team_idx):
        return pos[team_idx, runs]

    def flip():
        return rng.random(n) < 0.5

    # Play-offs: group g pairs seeds (9+2g, 10+2g) with (24-2g, 23-2g); the winners of group g face
    # top-8 pair 4-g (7/8, 5/6, 3/4, 1/2).
    r16 = {}
    for g in range(4):
        s_a, s_b = ranked[8 + 2 * g], ranked[9 + 2 * g]
        u_a, u_b = ranked[22 - 2 * g], ranked[23 - 2 * g]
        c = flip()
        w1 = _two_legs(s_a, np.where(c, u_a, u_b), rates, rng)
        w2 = _two_legs(s_b, np.where(c, u_b, u_a), rates, rng)
        reach(w1, 2)
        reach(w2, 2)
        top_a, top_b = ranked[6 - 2 * g], ranked[7 - 2 * g]  # g=0 -> seeds 7/8, g=3 -> seeds 1/2
        c = flip()
        x = _two_legs(top_a, np.where(c, w1, w2), rates, rng)
        y = _two_legs(top_b, np.where(c, w2, w1), rates, rng)
        side = flip() if g < 3 else np.zeros(n, dtype=bool)  # 1 and 2 always in opposite halves
        r16[g] = (np.where(side, y, x), np.where(side, x, y))
    for g in range(4):
        reach(r16[g][0], 3)
        reach(r16[g][1], 3)

    def tie(a, b):
        a_high = seed_of(a) < seed_of(b)
        return _two_legs(np.where(a_high, a, b), np.where(a_high, b, a), rates, rng)

    # Halves: half A holds the first R16 winner of each group, half B the second (1 and 2 apart).
    sf = []
    for half in (0, 1):
        qf1 = tie(r16[3][half], r16[0][half])  # 1/2 side v 7/8 side
        qf2 = tie(r16[2][half], r16[1][half])  # 3/4 side v 5/6 side
        reach(qf1, 4)
        reach(qf2, 4)
        finalist = tie(qf1, qf2)
        reach(finalist, 5)
        sf.append(finalist)
    winner = _final(sf[0], sf[1], rates, rng)
    reach(winner, 6)

    rows = []
    for i, t in enumerate(teams):
        dist = np.bincount(stage[i], minlength=len(UCL_STAGES)) / n
        row = {"team": t}
        for level, col in enumerate(UCL_STAGE_COLUMNS, start=1):
            row[col] = float(dist[level:].sum())
        for level, name in enumerate(UCL_STAGES):
            row[f"exit_{name}"] = float(dist[level])
        row["most_likely_exit"] = UCL_STAGES[int(dist.argmax())]
        row["median_stage"] = UCL_STAGES[int(np.searchsorted(np.cumsum(dist), 0.5))]
        rows.append(row)
    return pd.DataFrame(rows).sort_values(["p_winner", "p_final"], ascending=False).reset_index(drop=True)
