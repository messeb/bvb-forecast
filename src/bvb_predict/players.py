"""Player statistics, absences and anytime-scorer forecasts.

Player data comes from the goal events in OpenLigaDB (scorer, minute, penalty, own
goal). That is the only player-level information the reachable sources publish:
there are no minutes, line-ups, assists or cards, so a player's importance is
measured by his share of his team's goals.

Absences (injuries, suspensions, illness) come from a manual input port,
``data/manual/absences.csv``, until an injury feed is connected. Each active
absence lowers the team's expected goals by ``REPLACEMENT_LOSS`` times the player's
scoring share (the rest is assumed to be covered by his replacement), capped at
``MAX_ADJUSTMENT``. For players whose value is not in their goals (keepers,
defenders) the file takes an explicit ``attack_impact`` and ``defence_impact``.
These are transparent heuristics, not fitted parameters: there is no historical
absence data to fit them on.
"""

from __future__ import annotations

import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

from .config import CURRENT_SEASON, DATA_DIR, FOCUS_TEAM
from .models.poisson import market_probs, outcome_probs, score_matrix, top_scores
from .teams import canonical

ABSENCES_PATH = DATA_DIR / "manual" / "absences.csv"
ABSENCE_COLUMNS = ["team", "player", "status", "reason", "from_date", "until_date", "attack_impact", "defence_impact",
                   "source", "note"]
REASONS = ("injury", "suspension", "illness", "personal", "other")
STATUSES = ("out", "doubtful", "fit")  # 'fit' in the manual file clears a feed entry
DOUBTFUL_WEIGHT = 0.5       # a doubtful player counts half

REPLACEMENT_LOSS = 0.5      # share of an absent scorer's goals the team loses
MAX_ADJUSTMENT = 0.30       # cap on the attack loss / defence gain per team and match
SHARE_HALF_LIFE_DAYS = 180  # recency weighting of scoring shares
SHARE_WINDOW_DAYS = 400
OPEN_ENDED_DAYS = 14        # an absence without an end date counts for the next two weeks
MIN_SHARE = 0.02            # players below this share are left out of scorer forecasts
PLAYER_COMPETITIONS = ("BL1", "BL2", "DFB", "UCL")


# --------------------------------------------------------------------------- names

def _ascii(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


def player_key(name: str | None) -> str | None:
    """Match key for the spellings one source uses for the same player:
    'Julian Brandt' and 'J. Brandt' -> 'j brandt'; 'Samuele Inácio' -> 's inacio'."""
    if not isinstance(name, str) or not name.strip():
        return None
    tokens = [t for t in _ascii(str(name)).replace(".", " ").replace("-", " ").split() if t]
    if not tokens:
        return None
    if len(tokens) == 1:
        return tokens[0]
    return f"{tokens[0][0]} {tokens[-1]}"


def _display_names(goals: pd.DataFrame) -> dict[tuple[str, str], str]:
    """Longest spelling per (team, key): 'Julian Brandt' rather than 'J. Brandt'."""
    named = goals.dropna(subset=["player_key"])
    out = {}
    for (team, key), grp in named.groupby(["player_team", "player_key"]):
        out[(team, key)] = max(grp["player"].unique(), key=lambda n: (len(n), n))
    return out


def prepare_goals(goals: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    g = goals[(goals["kickoff_utc"] < as_of) & ~goals["shootout"]].copy()
    g["player_key"] = g["player"].map(player_key)
    names = _display_names(g[~g["own_goal"]])
    g["player_name"] = [names.get((t, k), p) for t, k, p in zip(g["player_team"], g["player_key"], g["player"])]
    return g


# --------------------------------------------------------------------------- statistics

def _team_goals(matches: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    fin = matches[matches["finished"] & (matches["kickoff_utc"] < as_of)
                  & matches["competition"].isin(PLAYER_COMPETITIONS)]
    fin = fin.assign(hg=fin["home_goals_aet"].fillna(fin["home_goals"]),
                     ag=fin["away_goals_aet"].fillna(fin["away_goals"]))
    home = fin[["match_id", "competition", "season", "kickoff_utc", "home_team", "hg"]]
    away = fin[["match_id", "competition", "season", "kickoff_utc", "away_team", "ag"]]
    cols = ["match_id", "competition", "season", "kickoff_utc", "team", "goals"]
    return pd.concat([home.set_axis(cols, axis=1), away.set_axis(cols, axis=1)], ignore_index=True)


def player_stats(goals: pd.DataFrame, matches: pd.DataFrame, as_of: pd.Timestamp,
                 season: int = CURRENT_SEASON) -> pd.DataFrame:
    """Season scoring record per team, player and competition (plus 'ALL')."""
    g = prepare_goals(goals, as_of)
    g = g[(g["season"] == season) & ~g["own_goal"] & g["player_key"].notna()]
    g = g[g["competition"].isin(("BL1", "DFB", "UCL"))]
    tg = _team_goals(matches, as_of)
    tg = tg[(tg["season"] == season) & tg["competition"].isin(("BL1", "DFB", "UCL"))]
    frames = []
    for comp in ("BL1", "DFB", "UCL", "ALL"):
        gc = g if comp == "ALL" else g[g["competition"] == comp]
        if gc.empty:
            continue
        minute = pd.to_numeric(gc["minute"], errors="coerce")
        gc = gc.assign(first_half=minute <= 45, after_75=minute > 75)
        agg = gc.groupby(["player_team", "player_key"]).agg(
            player=("player_name", "first"), goals=("match_id", "size"), penalties=("penalty", "sum"),
            goals_first_half=("first_half", "sum"), goals_after_75=("after_75", "sum"),
            matches_scored=("match_id", "nunique"), last_goal_utc=("kickoff_utc", "max"),
        ).reset_index().rename(columns={"player_team": "team"})
        tgc = tg if comp == "ALL" else tg[tg["competition"] == comp]
        totals = tgc.groupby("team").agg(team_goals=("goals", "sum"), team_matches=("match_id", "nunique"))
        agg = agg.merge(totals, left_on="team", right_index=True, how="left")
        agg["goals_second_half"] = agg["goals"] - agg["goals_first_half"]
        agg["share_of_team_goals"] = (agg["goals"] / agg["team_goals"]).clip(upper=1.0)
        agg["goals_per_team_match"] = agg["goals"] / agg["team_matches"]
        agg.insert(0, "competition", comp)
        frames.append(agg)
    cols = ["season", "competition", "team", "player", "player_key", "goals", "penalties", "goals_first_half",
            "goals_second_half", "goals_after_75", "matches_scored", "last_goal_utc", "team_goals", "team_matches",
            "share_of_team_goals", "goals_per_team_match"]
    if not frames:  # no goal of the season before as_of (e.g. a run on day one)
        return pd.DataFrame(columns=cols)
    out = pd.concat(frames, ignore_index=True).assign(season=season)
    out[["team_goals", "team_matches"]] = out[["team_goals", "team_matches"]].fillna(0).astype(int)
    return out[cols].sort_values(["competition", "team", "goals"], ascending=[True, True, False]).reset_index(
        drop=True)


def scoring_shares(goals: pd.DataFrame, matches: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Recency-weighted share of each team's goals per player (all OpenLigaDB competitions).

    A player whose latest goal is for another club is treated as having left."""
    g = prepare_goals(goals, as_of)
    start = as_of - pd.Timedelta(days=SHARE_WINDOW_DAYS)
    g = g[(g["kickoff_utc"] >= start) & g["player_key"].notna() & ~g["own_goal"]]
    tg = _team_goals(matches, as_of)
    tg = tg[tg["kickoff_utc"] >= start]
    decay = np.log(2) / SHARE_HALF_LIFE_DAYS

    def weight(ts):
        return np.exp(-decay * (as_of - ts).dt.total_seconds() / 86400)

    g = g.assign(w=weight(g["kickoff_utc"]))
    tg = tg.assign(w=weight(tg["kickoff_utc"]) * tg["goals"])
    team_w = tg.groupby("team")["w"].sum()
    last_club = g.sort_values("kickoff_utc").groupby("player_key")["player_team"].last()
    agg = g.groupby(["player_team", "player_key"]).agg(
        player=("player_name", "first"), w=("w", "sum"), goals_window=("match_id", "size"),
        last_goal_utc=("kickoff_utc", "max")).reset_index().rename(columns={"player_team": "team"})
    # 'player_key' is not unique across clubs (two 'j müller's), so only drop a player when his
    # most recent goal came for another club *and* he has not scored for this one since.
    latest = g.groupby("player_key")["kickoff_utc"].max()
    moved = agg.apply(lambda r: last_club.get(r.player_key) != r.team
                      and latest.get(r.player_key) > r.last_goal_utc + pd.Timedelta(days=60), axis=1)
    agg = agg[~moved]
    agg["share"] = (agg["w"] / agg["team"].map(team_w)).clip(upper=0.9)
    return agg.drop(columns="w").dropna(subset=["share"]).sort_values(["team", "share"], ascending=[True, False])


# --------------------------------------------------------------------------- absences

def load_absences(path: Path = ABSENCES_PATH) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=ABSENCE_COLUMNS)
    df = pd.read_csv(path, dtype=str, comment="#").fillna("")
    for col in ABSENCE_COLUMNS:
        if col not in df.columns:
            df[col] = ""
    df = df[ABSENCE_COLUMNS]
    df = df[df["team"].str.strip().ne("") & df["player"].str.strip().ne("")].copy()
    df["team"] = df["team"].map(lambda t: canonical(t.strip()))
    df["player"] = df["player"].str.strip()
    df["reason"] = df["reason"].str.strip().str.lower().replace("", "other")
    df["status"] = df["status"].str.strip().str.lower().replace("", "out")
    for col in ("from_date", "until_date"):
        df[col] = pd.to_datetime(df[col].replace("", None), errors="coerce", utc=True)
    for col in ("attack_impact", "defence_impact"):
        df[col] = pd.to_numeric(df[col].replace("", None), errors="coerce")
    df["player_key"] = df["player"].map(player_key)
    return df.reset_index(drop=True)


def combine_absences(manual: pd.DataFrame, feed: pd.DataFrame) -> pd.DataFrame:
    """Feed absences plus the manual file. A manual row for the same team and player
    replaces the feed row (to set an impact, an end date, or 'fit' to clear it)."""
    rows = []
    if feed is not None and not feed.empty:
        f = pd.DataFrame({
            "team": feed["team"], "player": feed["player"], "status": feed["status"], "reason": feed["reason"],
            "from_date": pd.to_datetime(feed["from_date"], utc=True, errors="coerce"), "until_date": pd.NaT,
            "attack_impact": np.nan, "defence_impact": np.nan, "source": feed["source"],
            "note": feed.get("detail", ""), "origin": "feed",
        })
        f["player_key"] = f["player"].map(player_key)
        rows.append(f)
    if manual is not None and not manual.empty:
        rows.append(manual.assign(origin="manual"))
    if not rows:
        return pd.DataFrame(columns=ABSENCE_COLUMNS + ["player_key", "origin"])
    allr = pd.concat(rows, ignore_index=True)
    allr["until_date"] = pd.to_datetime(allr["until_date"], utc=True, errors="coerce")
    allr["_pri"] = (allr["origin"] == "manual").astype(int)
    allr["_k"] = allr["player_key"].fillna(allr["player"].str.lower())
    allr = allr.sort_values("_pri").drop_duplicates(["team", "_k"], keep="last")
    allr = allr[allr["status"] != "fit"]
    return allr.drop(columns=["_pri", "_k"]).sort_values(["team", "player"]).reset_index(drop=True)


def active_absences(absences: pd.DataFrame, team: str, when: pd.Timestamp, as_of: pd.Timestamp) -> pd.DataFrame:
    if absences.empty:
        return absences
    a = absences[absences["team"] == team]
    start, end = pd.to_datetime(a["from_date"], utc=True), pd.to_datetime(a["until_date"], utc=True)
    starts_ok = start.isna() | (start <= when)
    open_end = as_of + pd.Timedelta(days=OPEN_ENDED_DAYS)
    ends_ok = (end.notna() & (when <= end + pd.Timedelta(days=1))) | (end.isna() & (when <= open_end))
    return a[starts_ok & ends_ok]


def team_adjustment(active: pd.DataFrame, shares: pd.DataFrame) -> dict:
    """Attack multiplier for the team and defence multiplier applied to its opponent."""
    if active.empty:
        return {"attack": 1.0, "defence": 1.0, "players": [], "keys": set(), "absent_share": 0.0}
    sh = shares[shares["team"].isin(active["team"])].set_index("player_key")["share"]
    attack = defence = absent_share = 0.0
    labels = []
    for _, a in active.iterrows():
        w = DOUBTFUL_WEIGHT if a.get("status") == "doubtful" else 1.0
        share = float(sh.get(a.player_key, 0.0)) if isinstance(a.player_key, str) else 0.0
        absent_share += w * share
        attack += w * (a.attack_impact if pd.notna(a.attack_impact) else REPLACEMENT_LOSS * share)
        defence += w * (a.defence_impact if pd.notna(a.defence_impact) else 0.0)
        labels.append(f"{a.player} ({a.reason}{', doubtful' if w < 1 else ''})")
    return {"attack": 1.0 - min(MAX_ADJUSTMENT, max(0.0, attack)),
            "defence": 1.0 + min(MAX_ADJUSTMENT, max(0.0, defence)),
            "players": labels,
            "keys": set(active["player_key"].dropna()), "absent_share": min(absent_share, 0.95)}


def adjust_probs(p_ens: np.ndarray, lam: float, mu: float, lam2: float, mu2: float, rho: float) -> np.ndarray:
    """Shift ensemble probabilities by the change the absences cause in the score model."""
    before = np.array(outcome_probs(score_matrix(lam, mu, rho)))
    after = np.array(outcome_probs(score_matrix(lam2, mu2, rho)))
    p = np.clip(np.asarray(p_ens, dtype=float) + after - before, 1e-4, None)
    return p / p.sum()


def apply_absences(preds: pd.DataFrame, absences: pd.DataFrame, shares: pd.DataFrame,
                   as_of: pd.Timestamp) -> pd.DataFrame:
    """Absence-adjusted fixture forecasts. Keeps the unadjusted ensemble in *_no_absences."""
    out = preds.copy()
    for side in ("home", "away"):
        out[f"p_{side}_no_absences"] = out[f"p_{side}"]
        out[f"absences_{side}"] = ""
        out[f"absence_factor_{side}"] = 1.0
    out["p_draw_no_absences"] = out["p_draw"]
    if absences.empty or out.empty:
        return out
    for i, r in out.iterrows():
        h = team_adjustment(active_absences(absences, r.home_team, r.kickoff_utc, as_of), shares)
        a = team_adjustment(active_absences(absences, r.away_team, r.kickoff_utc, as_of), shares)
        f_home, f_away = h["attack"] * a["defence"], a["attack"] * h["defence"]
        out.at[i, "absences_home"] = "; ".join(h["players"])
        out.at[i, "absences_away"] = "; ".join(a["players"])
        if f_home == 1.0 and f_away == 1.0:
            continue
        lam2, mu2 = r.lam_home * f_home, r.lam_away * f_away
        p = adjust_probs([r.p_home, r.p_draw, r.p_away], r.lam_home, r.lam_away, lam2, mu2, r.rho)
        mat = score_matrix(lam2, mu2, r.rho)
        for k, v in market_probs(mat).items():
            if k not in ("p_home", "p_draw", "p_away") and k in out.columns:
                out.at[i, k] = v
        out.at[i, "top_scores"] = "; ".join(f"{s} ({q:.1%})" for s, q in top_scores(mat, 5))
        out.loc[i, ["lam_home", "lam_away", "absence_factor_home", "absence_factor_away"]] = [lam2, mu2, f_home,
                                                                                             f_away]
        out.loc[i, ["p_home", "p_draw", "p_away"]] = p
    return out


# --------------------------------------------------------------------------- scorer forecasts

def scorer_probabilities(team_lambda: float, shares: pd.DataFrame, absent_keys: set[str],
                         doubtful_keys: set[str] = frozenset()) -> pd.DataFrame:
    """Anytime / 2+ goal probabilities for a team's scorers in one match.

    Expected goals per player = team lambda x his share, rescaled over the available
    players so the absent players' goals are redistributed (the team lambda already
    carries the loss). Assumes each player plays as often as in the share window."""
    s = shares.copy()
    s["share"] = pd.to_numeric(s["share"], errors="coerce").fillna(0.0).astype(float)
    team_lambda = float(team_lambda)
    s["absent"] = s["player_key"].isin(absent_keys)
    s["doubtful"] = s["player_key"].isin(doubtful_keys) & ~s["absent"]
    avail = np.where(s["absent"], 0.0, np.where(s["doubtful"], DOUBTFUL_WEIGHT, 1.0))
    missing_share = min(float((s["share"] * (1.0 - avail)).sum()), 0.95)
    s["exp_goals"] = team_lambda * s["share"].to_numpy() * avail / (1.0 - missing_share)
    s["p_score"] = 1.0 - np.exp(-s["exp_goals"])
    s["p_two_plus"] = 1.0 - np.exp(-s["exp_goals"]) * (1.0 + s["exp_goals"])
    return s


def player_forecasts(preds: pd.DataFrame, shares: pd.DataFrame, absences: pd.DataFrame, as_of: pd.Timestamp,
                     team: str = FOCUS_TEAM) -> pd.DataFrame:
    """Scorer forecasts for both sides of every open fixture of ``team``."""
    rows = []
    fx = preds[(preds["home_team"] == team) | (preds["away_team"] == team)]
    for _, r in fx.iterrows():
        for side, club, opp, lam in (("home", r.home_team, r.away_team, r.lam_home),
                                     ("away", r.away_team, r.home_team, r.lam_away)):
            sh = shares[(shares["team"] == club) & (shares["share"] >= MIN_SHARE)]
            if sh.empty:
                continue
            act = active_absences(absences, club, r.kickoff_utc, as_of) if not absences.empty else absences
            absent = set(act.loc[act.get("status", "out") != "doubtful", "player_key"].dropna()) if len(act) else set()
            doubtful = set(act.loc[act["status"] == "doubtful", "player_key"].dropna()) if len(act) else set()
            sp = scorer_probabilities(lam, shares[shares["team"] == club], absent, doubtful)
            sp = sp[sp["player_key"].isin(sh["player_key"])]
            for _, p in sp.iterrows():
                rows.append({
                    "match_id": r.match_id, "kickoff_utc": r.kickoff_utc, "competition": r.competition,
                    "team": club, "opponent": opp, "venue": "N" if r.neutral else ("H" if side == "home" else "A"),
                    "player": p.player, "player_key": p.player_key, "share": p.share,
                    "goals_window": int(p.goals_window), "absent": bool(p.absent), "doubtful": bool(p.doubtful),
                    "team_lambda": lam,
                    "exp_goals": p.exp_goals, "p_score": p.p_score, "p_two_plus": p.p_two_plus,
                })
    cols = ["match_id", "kickoff_utc", "competition", "team", "opponent", "venue", "player", "player_key", "share",
            "goals_window", "absent", "doubtful", "team_lambda", "exp_goals", "p_score", "p_two_plus"]
    out = pd.DataFrame(rows, columns=cols)
    return out.sort_values(["kickoff_utc", "team", "p_score"], ascending=[True, True, False]).reset_index(drop=True)
