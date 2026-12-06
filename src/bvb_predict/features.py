"""Leakage-free pre-match features (playbook ch. 8 "Feature Engineering").

Every feature for a match is computed only from matches that kicked off strictly
before it: Elo is updated sequentially, rolling windows use ``shift(1)``, Colley
and PageRank are solved on results before the match date.

Feature families
  * ranking:     Elo (cross competition, home advantage, margin of victory),
                 Colley matrix and PageRank within the domestic league season
  * performance: rolling goals for/against/points over 3/5/10 matches, rolling
                 std, rolling xG and shots on target, venue (home/away) splits
  * contextual:  days of rest, matches in the last 14 days, cup/European flags
"""

from __future__ import annotations

import math
from collections import defaultdict

import networkx as nx
import numpy as np
import pandas as pd

from .config import ELO, EloParams

DOMESTIC = {"BL1", "BL2", "E0", "SP1", "I1", "F1", "N1", "P1", "B1", "T1", "G1", "SC0"}


# ---------------------------------------------------------------------------------
# Elo
# ---------------------------------------------------------------------------------
def _mov_multiplier(goal_diff: int) -> float:
    gd = abs(goal_diff)
    if gd <= 1:
        return 1.0
    if gd == 2:
        return 1.5
    return (11 + gd) / 8


def elo_ratings(matches: pd.DataFrame, params: EloParams = ELO) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Sequential Elo over all competitions.

    Returns (pre-match ratings per match, rating history per team and match).
    Unfinished matches get the latest rating of each team.
    """
    m = matches.sort_values(["kickoff_utc", "match_id"])
    rating: dict[str, float] = {}
    prior: dict[str, float] = {}
    last_season: dict[str, int] = {}
    pre_rows, hist_rows = [], []

    def init(team: str, comp: str) -> float:
        if team not in rating:
            prior[team] = params.start_by_competition.get(comp, params.start)
            rating[team] = prior[team]
        return rating[team]

    for row in m.itertuples(index=False):
        h, a, comp, season = row.home_team, row.away_team, row.competition, row.season
        for t in (h, a):
            init(t, comp)
            if comp in DOMESTIC and t in last_season and last_season[t] != season:
                rating[t] = rating[t] + params.season_regression * (prior[t] - rating[t])
            if comp in DOMESTIC:
                last_season[t] = season
        # A domestic match is better evidence of a team's tier than its first cup tie.
        if comp in DOMESTIC:
            for t in (h, a):
                prior[t] = 0.8 * prior[t] + 0.2 * params.start_by_competition.get(comp, params.start)
        hfa = 0.0 if row.neutral else params.home_advantage
        rh, ra = rating[h], rating[a]
        pre_rows.append((row.match_id, rh, ra, hfa))
        if not row.finished or pd.isna(row.home_goals):
            continue
        exp_h = 1.0 / (1.0 + 10 ** ((ra - rh - hfa) / 400))
        gd = int(row.home_goals - row.away_goals)
        score_h = 1.0 if gd > 0 else 0.0 if gd < 0 else 0.5
        k = params.k_by_competition.get(comp, params.k) * _mov_multiplier(gd)
        delta = k * (score_h - exp_h)
        rating[h] = rh + delta
        rating[a] = ra - delta
        hist_rows.append((row.match_id, row.kickoff_utc, h, rating[h], comp))
        hist_rows.append((row.match_id, row.kickoff_utc, a, rating[a], comp))

    pre = pd.DataFrame(pre_rows, columns=["match_id", "elo_home", "elo_away", "elo_hfa"])
    # Future matches must use the latest rating, not the rating at insertion time.
    unfinished = set(m.loc[~m["finished"], "match_id"])
    if unfinished:
        lookup = m.set_index("match_id")
        mask = pre["match_id"].isin(unfinished)
        pre.loc[mask, "elo_home"] = pre.loc[mask, "match_id"].map(lambda i: rating[lookup.at[i, "home_team"]])
        pre.loc[mask, "elo_away"] = pre.loc[mask, "match_id"].map(lambda i: rating[lookup.at[i, "away_team"]])
    hist = pd.DataFrame(hist_rows, columns=["match_id", "kickoff_utc", "team", "elo", "competition"])
    return pre, hist


def elo_expectation(elo_home, elo_away, hfa) -> np.ndarray:
    return 1.0 / (1.0 + 10 ** ((np.asarray(elo_away) - np.asarray(elo_home) - np.asarray(hfa)) / 400))


# ---------------------------------------------------------------------------------
# Long format and rolling form
# ---------------------------------------------------------------------------------
def long_format(matches: pd.DataFrame) -> pd.DataFrame:
    """One row per team per match (the reshaping step from the playbook)."""
    base = ["match_id", "kickoff_utc", "date", "competition", "season", "neutral", "finished"]
    home = matches[base].copy()
    home["team"], home["opponent"], home["is_home"] = matches["home_team"], matches["away_team"], True
    home["gf"], home["ga"] = matches["home_goals"], matches["away_goals"]
    home["xgf"], home["xga"] = matches["home_xg"], matches["away_xg"]
    home["sotf"], home["sota"] = matches["home_sot"], matches["away_sot"]
    away = matches[base].copy()
    away["team"], away["opponent"], away["is_home"] = matches["away_team"], matches["home_team"], False
    away["gf"], away["ga"] = matches["away_goals"], matches["home_goals"]
    away["xgf"], away["xga"] = matches["away_xg"], matches["home_xg"]
    away["sotf"], away["sota"] = matches["away_sot"], matches["home_sot"]
    long = pd.concat([home, away], ignore_index=True)
    long["points"] = np.select([long.gf > long.ga, long.gf == long.ga], [3, 1], 0).astype(float)
    long.loc[long.gf.isna(), "points"] = np.nan
    long["gd"] = long["gf"] - long["ga"]
    return long.sort_values(["team", "kickoff_utc", "match_id"]).reset_index(drop=True)


WINDOWS = (3, 5, 10)


def _form_values(fin: pd.DataFrame, shift: int) -> pd.DataFrame:
    """Rolling form over finished matches; ``shift=1`` gives pre-match values,
    ``shift=0`` the values after the match (used to carry form into fixtures)."""
    out = pd.DataFrame(index=fin.index)
    team = fin["team"]
    g = fin.groupby("team", sort=False)

    def roll(col: str, w: int, key: pd.Series, grp, stat: str = "mean", min_periods: int = 1) -> pd.Series:
        base = grp[col].shift(shift) if shift else fin[col]
        r = base.groupby(key, sort=False).rolling(w, min_periods=min_periods)
        res = r.std() if stat == "std" else r.mean()
        return res.reset_index(level=0, drop=True).reindex(fin.index)

    for col in ("gf", "ga", "points", "gd"):
        for w in WINDOWS:
            out[f"{col}_avg{w}"] = roll(col, w, team, g)
    out["gf_std10"] = roll("gf", 10, team, g, stat="std", min_periods=3)
    for col in ("xgf", "xga", "sotf", "sota"):
        out[f"{col}_avg5"] = roll(col, 5, team, g)
    # Venue splits: same-venue history only (last 10 home or last 10 away games).
    venue_key = fin["team"] + "|" + fin["is_home"].astype(str)
    gv = fin.groupby(venue_key, sort=False)
    for col in ("gf", "ga"):
        out[f"{col}_venue10"] = roll(col, 10, venue_key, gv)
    return out


def rolling_form(long: pd.DataFrame) -> pd.DataFrame:
    """Rolling pre-match form per team. ``shift(1)`` keeps the current match out;
    fixtures inherit the form after each team's last finished match."""
    out = long[["match_id", "team", "is_home"]].copy()
    fin_mask = long["finished"] & long["gf"].notna()
    fin = long[fin_mask]
    pre = _form_values(fin, shift=1)
    post = _form_values(fin, shift=0)
    for c in pre.columns:
        out[c] = np.nan
        out.loc[fin.index, c] = pre[c]
    # Carry the post-match form of the latest finished match forward to fixtures.
    venue_cols = [c for c in pre.columns if c.endswith("_venue10")]
    plain_cols = [c for c in pre.columns if c not in venue_cols]
    carry = long[["team", "is_home"]].copy()
    for c in pre.columns:
        carry[c] = np.nan
        carry.loc[fin.index, c] = post[c]
    carried = carry.groupby("team", sort=False)[plain_cols].ffill()
    venue_key = long["team"] + "|" + long["is_home"].astype(str)
    carried_venue = carry[venue_cols].groupby(venue_key, sort=False).ffill()
    fix = long.index[~fin_mask]
    for c in plain_cols:
        out.loc[fix, c] = carried.loc[fix, c]
    for c in venue_cols:
        out.loc[fix, c] = carried_venue.loc[fix, c]
    g = long.groupby("team", sort=False)
    # Contextual: rest and congestion (any competition).
    prev_kick = g["kickoff_utc"].shift(1)
    out["days_rest"] = (long["kickoff_utc"] - prev_kick).dt.total_seconds() / 86400
    out["days_rest"] = out["days_rest"].clip(upper=21)
    ts = long[["team", "kickoff_utc"]].copy()
    ts["one"] = 1.0
    counts = []
    for _, grp in ts.groupby("team", sort=False):
        s = grp.set_index("kickoff_utc")["one"].rolling("14D").sum() - 1  # exclude current
        counts.append(pd.Series(s.to_numpy(), index=grp.index))
    out["matches_last14"] = pd.concat(counts).reindex(long.index)
    out["matches_played"] = g.cumcount()
    return out


# ---------------------------------------------------------------------------------
# Colley and PageRank (per domestic league season, as of each match date)
# ---------------------------------------------------------------------------------
def colley(results: pd.DataFrame, teams: list[str]) -> dict[str, float]:
    idx = {t: i for i, t in enumerate(teams)}
    n = len(teams)
    c = 2.0 * np.eye(n)
    b = np.ones(n)
    for r in results.itertuples(index=False):
        i, j = idx[r.home_team], idx[r.away_team]
        c[i, i] += 1
        c[j, j] += 1
        c[i, j] -= 1
        c[j, i] -= 1
        if r.home_goals > r.away_goals:
            b[i] += 0.5
            b[j] -= 0.5
        elif r.home_goals < r.away_goals:
            b[i] -= 0.5
            b[j] += 0.5
    sol = np.linalg.solve(c, b)
    return {t: float(sol[idx[t]]) for t in teams}


def pagerank(results: pd.DataFrame, teams: list[str], damping: float = 0.85) -> dict[str, float]:
    g = nx.DiGraph()
    g.add_nodes_from(teams)
    for r in results.itertuples(index=False):
        gd = r.home_goals - r.away_goals
        if gd > 0:
            edges = [(r.away_team, r.home_team, float(gd))]
        elif gd < 0:
            edges = [(r.home_team, r.away_team, float(-gd))]
        else:
            edges = [(r.home_team, r.away_team, 0.5), (r.away_team, r.home_team, 0.5)]
        for u, v, w in edges:
            if g.has_edge(u, v):
                g[u][v]["weight"] += w
            else:
                g.add_edge(u, v, weight=w)
    if g.number_of_edges() == 0:
        return {t: 1.0 / len(teams) for t in teams}
    pr = nx.pagerank(g, alpha=damping, weight="weight")
    # Scale so the average team is 1.0 regardless of league size.
    return {t: pr[t] * len(teams) for t in teams}


def league_ratings(matches: pd.DataFrame) -> pd.DataFrame:
    """Colley and PageRank per team as of every match date of its domestic league."""
    rows = []
    league = matches[matches["competition"].isin(DOMESTIC)]
    for (comp, season), grp in league.groupby(["competition", "season"]):
        teams = sorted(set(grp.home_team) | set(grp.away_team))
        done = grp[grp["finished"]].sort_values("date")
        dates = sorted(grp["date"].unique())
        cache: dict = {}
        for d in dates:
            prior = done[done["date"] < d]
            key = len(prior)
            if key not in cache:
                cache[key] = (colley(prior, teams), pagerank(prior, teams))
            col, pr = cache[key]
            for t in teams:
                rows.append((comp, season, d, t, col[t], pr[t]))
    return pd.DataFrame(rows, columns=["competition", "season", "date", "team", "colley", "pagerank"])


# ---------------------------------------------------------------------------------
# Assemble the match-level feature table
# ---------------------------------------------------------------------------------
FEATURE_COLUMNS: list[str] = []  # filled by build_features

# xG is only published from 2026/27 on, so it cannot be learned from history; it is
# kept in the feature table for display but excluded from model inputs.
_DISPLAY_ONLY = ("xgf", "xga")


def model_features(columns) -> list[str]:
    """Model input columns derived from a feature table's columns."""
    cols = list(columns)
    base = ["elo_diff", "elo_exp_home", "hfa", "same_league", "colley_diff", "pagerank_diff",
            "is_cup", "is_ucl", "is_bl"]
    form = [c for c in cols if c.startswith(("home_", "away_", "diff_"))
            and any(k in c for k in ("_avg", "_std", "_venue", "days_rest", "matches_last14"))
            and not any(k in c for k in _DISPLAY_ONLY)]
    return [c for c in base if c in cols] + form


def _team_domestic_league(matches: pd.DataFrame) -> pd.DataFrame:
    dom = matches[matches["competition"].isin(DOMESTIC)]
    pairs = pd.concat([
        dom[["season", "home_team", "competition"]].rename(columns={"home_team": "team"}),
        dom[["season", "away_team", "competition"]].rename(columns={"away_team": "team"}),
    ])
    return pairs.drop_duplicates(["season", "team"], keep="last").rename(columns={"competition": "league"})


def build_features(matches: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (features per match, Elo history)."""
    elo_pre, elo_hist = elo_ratings(matches)
    long = long_format(matches)
    form = rolling_form(long)
    form_cols = [c for c in form.columns if c not in ("match_id", "team", "is_home")]

    home_form = form[form["is_home"]].drop(columns=["team", "is_home"]).add_prefix("home_")
    away_form = form[~form["is_home"]].drop(columns=["team", "is_home"]).add_prefix("away_")
    feats = matches[[
        "match_id", "competition", "season", "round", "date", "kickoff_utc", "home_team", "away_team",
        "neutral", "finished", "home_goals", "away_goals",
        "odds_home", "odds_draw", "odds_away",
    ]].merge(elo_pre, on="match_id", how="left")
    feats = feats.merge(home_form.rename(columns={"home_match_id": "match_id"}), on="match_id", how="left")
    feats = feats.merge(away_form.rename(columns={"away_match_id": "match_id"}), on="match_id", how="left")

    # League ratings: use the team's domestic league table as of the match date.
    lr = league_ratings(matches)
    dom = _team_domestic_league(matches)
    for side in ("home", "away"):
        feats = feats.merge(
            dom.rename(columns={"team": f"{side}_team", "league": f"{side}_league"}),
            on=["season", f"{side}_team"], how="left",
        )
    feats = feats.sort_values("date")
    lr = lr.sort_values("date")
    for side in ("home", "away"):
        part = feats[["match_id", "date", f"{side}_team", f"{side}_league", "season"]].dropna(
            subset=[f"{side}_league"])
        merged = pd.merge_asof(
            part.sort_values("date"),
            lr.rename(columns={"team": f"{side}_team", "competition": f"{side}_league"}).sort_values("date"),
            on="date", by=[f"{side}_team", f"{side}_league", "season"], direction="backward",
            allow_exact_matches=True,
        )
        feats = feats.merge(
            merged[["match_id", "colley", "pagerank"]].rename(
                columns={"colley": f"{side}_colley", "pagerank": f"{side}_pagerank"}),
            on="match_id", how="left",
        )

    # Differences and flags (rating differences are the strongest match features).
    feats["hfa"] = np.where(feats["neutral"], 0.0, 1.0)
    feats["elo_diff"] = feats["elo_home"] - feats["elo_away"] + feats["elo_hfa"]
    feats["elo_exp_home"] = elo_expectation(feats["elo_home"], feats["elo_away"], feats["elo_hfa"])
    same_league = feats["home_league"] == feats["away_league"]
    feats["same_league"] = same_league.astype(float)
    feats["colley_diff"] = np.where(same_league, feats["home_colley"] - feats["away_colley"], np.nan)
    feats["pagerank_diff"] = np.where(same_league, feats["home_pagerank"] - feats["away_pagerank"], np.nan)
    for c in form_cols:
        if c in ("matches_played",):
            continue
        feats[f"diff_{c}"] = feats[f"home_{c}"] - feats[f"away_{c}"]
    feats["is_cup"] = (feats["competition"] == "DFB").astype(float)
    feats["is_ucl"] = (feats["competition"] == "UCL").astype(float)
    feats["is_bl"] = feats["competition"].isin(["BL1", "BL2"]).astype(float)

    FEATURE_COLUMNS.clear()
    FEATURE_COLUMNS.extend(model_features(feats.columns))
    feats = feats.sort_values(["kickoff_utc", "match_id"]).reset_index(drop=True)
    return feats, elo_hist


def implied_probabilities(odds_home, odds_draw, odds_away) -> np.ndarray:
    """Normalised (overround removed) implied probabilities from decimal odds."""
    inv = np.column_stack([1 / np.asarray(odds_home, float), 1 / np.asarray(odds_draw, float),
                           1 / np.asarray(odds_away, float)])
    return inv / inv.sum(axis=1, keepdims=True)


def overround(odds_home, odds_draw, odds_away) -> np.ndarray:
    return 1 / np.asarray(odds_home, float) + 1 / np.asarray(odds_draw, float) + 1 / np.asarray(odds_away, float) - 1


__all__ = [
    "build_features", "elo_ratings", "long_format", "rolling_form", "colley", "pagerank",
    "implied_probabilities", "overround", "FEATURE_COLUMNS", "model_features", "DOMESTIC", "math", "defaultdict",
]
