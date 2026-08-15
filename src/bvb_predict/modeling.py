"""Model training, walk-forward backtest and fixture prediction."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import evaluation as ev
from .config import FOCUS_TEAM
from .features import implied_probabilities, model_features
from .models import classifiers as clf
from .models.poisson import (
    PoissonModel,
    lambdas_for_probs,
    market_probs,
    outcome_probs,
    score_matrix,
    team_leagues,
    top_scores,
)
from .transform import outcome

log = logging.getLogger(__name__)

TRAIN_START = pd.Timestamp("2024-08-01", tz="UTC")
VALID_START = pd.Timestamp("2025-07-01", tz="UTC")
TEST_START = pd.Timestamp("2026-07-01", tz="UTC")
MODEL_NAMES = ["poisson", "elo", "logreg", "forest", "gbm"]


# ---------------------------------------------------------------------------------
# Walk-forward Poisson features
# ---------------------------------------------------------------------------------
def walkforward_poisson(matches: pd.DataFrame, as_of: pd.Timestamp, start: pd.Timestamp = TRAIN_START,
                        step_days: int = 7) -> tuple[pd.DataFrame, PoissonModel]:
    """Refit the Poisson model every ``step_days`` and predict the next window only.

    Returns pre-match Poisson outputs for every match from ``start`` (finished and
    future) plus the model fitted on all data up to ``as_of``.
    """
    leagues = team_leagues(matches)
    out = []
    cut = start
    final_model = None
    while cut <= as_of:
        nxt = cut + pd.Timedelta(days=step_days)
        window = matches[(matches["kickoff_utc"] >= cut) & (matches["kickoff_utc"] < nxt) & matches["finished"]]
        if len(window):
            model = PoissonModel().fit(matches, cut, leagues)
            out.append(_poisson_rows(model, window, leagues))
        cut = nxt
    final_model = PoissonModel().fit(matches, as_of, leagues)
    future = matches[~matches["finished"] | (matches["kickoff_utc"] >= as_of)]
    if len(future):
        out.append(_poisson_rows(final_model, future, leagues))
    rows = pd.concat(out, ignore_index=True).drop_duplicates("match_id", keep="last")
    return rows, final_model


def _poisson_rows(model: PoissonModel, frame: pd.DataFrame, leagues: dict) -> pd.DataFrame:
    hl = [leagues.get((s, t), "OTHER") for s, t in zip(frame.season, frame.home_team)]
    al = [leagues.get((s, t), "OTHER") for s, t in zip(frame.season, frame.away_team)]
    lam, mu = model.predict_lambdas(frame.home_team, frame.away_team, frame.neutral, hl, al)
    probs = np.array([outcome_probs(score_matrix(a, b, model.rho)) for a, b in zip(lam, mu)])
    return pd.DataFrame({
        "match_id": frame["match_id"].to_numpy(), "pois_lam_home": lam, "pois_lam_away": mu,
        "pois_p_home": probs[:, 0], "pois_p_draw": probs[:, 1], "pois_p_away": probs[:, 2],
        "pois_rho": model.rho,
    })


# ---------------------------------------------------------------------------------
# Backtest
# ---------------------------------------------------------------------------------
@dataclass
class BacktestResult:
    metrics: pd.DataFrame
    predictions: pd.DataFrame
    calibration: pd.DataFrame
    weights: dict[str, float]
    importance: pd.DataFrame = field(default_factory=pd.DataFrame)


def _segment(frame: pd.DataFrame) -> dict[str, pd.Series]:
    bvb = (frame["home_team"] == FOCUS_TEAM) | (frame["away_team"] == FOCUS_TEAM)
    return {
        "all": pd.Series(True, index=frame.index),
        "Bundesliga": frame["competition"] == "BL1",
        "DFB-Pokal": frame["competition"] == "DFB",
        "Champions League": frame["competition"] == "UCL",
        "BVB (all comps)": bvb,
        "with market odds": frame["odds_home"].notna(),
    }


def backtest(table: pd.DataFrame) -> BacktestResult:
    """Season-level walk-forward: fit on train, tune ensemble on validation, then
    refit on train+validation and score the untouched current season (test)."""
    done = table[table["finished"] & table["pois_p_home"].notna()].copy()
    done["result"] = outcome(done["home_goals"], done["away_goals"]).to_numpy()
    train = done[(done.kickoff_utc >= TRAIN_START) & (done.kickoff_utc < VALID_START)]
    valid = done[(done.kickoff_utc >= VALID_START) & (done.kickoff_utc < TEST_START)]
    test = done[done.kickoff_utc >= TEST_START]
    feats = model_features(table.columns)

    fitted = clf.fit_all(train, train["result"], feats)
    pv = clf.predict_all(fitted, valid)
    pv["poisson"] = valid[["pois_p_home", "pois_p_draw", "pois_p_away"]].to_numpy()
    weights = ev.best_weights(valid["result"], {n: pv[n] for n in MODEL_NAMES})
    log.info("ensemble weights %s", weights)

    fitted2 = clf.fit_all(pd.concat([train, valid]), pd.concat([train["result"], valid["result"]]), feats)
    pt = clf.predict_all(fitted2, test)
    pt["poisson"] = test[["pois_p_home", "pois_p_draw", "pois_p_away"]].to_numpy()
    pv["ensemble"] = ev.blend(pv, weights)
    pt["ensemble"] = ev.blend(pt, weights)

    rows = []
    for split, frame, probs in (("validation 2025/26", valid, pv), ("test 2026/27", test, pt)):
        segs = _segment(frame)
        for seg, mask in segs.items():
            m = mask.to_numpy()
            if m.sum() == 0:
                continue
            y = frame["result"].to_numpy()[m]
            for name, p in probs.items():
                rows.append({"split": split, "segment": seg, "model": name, **ev.score(y, p[m])})
            # Baselines: always home, uniform, and the betting market where available.
            rows.append({"split": split, "segment": seg, "model": "baseline: home win",
                         **ev.score(y, np.tile([0.46, 0.25, 0.29], (m.sum(), 1)))})
            with_odds = frame[m]["odds_home"].notna().to_numpy()
            if with_odds.all() and with_odds.size:
                sub = frame[m]
                mk = implied_probabilities(sub.odds_home, sub.odds_draw, sub.odds_away)
                rows.append({"split": split, "segment": seg, "model": "market (pre-match odds)", **ev.score(y, mk)})
    metrics = pd.DataFrame(rows)

    # Market comparison on the identical subset with odds (fair head-to-head).
    pred_cols = {f"p_{n}_{c}": pt[n][:, i] for n in pt for i, c in enumerate(["home", "draw", "away"])}
    preds = test[["match_id", "date", "competition", "home_team", "away_team", "home_goals", "away_goals",
                  "result", "odds_home", "odds_draw", "odds_away"]].assign(**pred_cols)
    vcols = {f"p_{n}_{c}": pv[n][:, i] for n in pv for i, c in enumerate(["home", "draw", "away"])}
    vpreds = valid[["match_id", "date", "competition", "home_team", "away_team", "home_goals", "away_goals",
                    "result", "odds_home", "odds_draw", "odds_away"]].assign(**vcols)
    preds = pd.concat([vpreds.assign(split="validation 2025/26"), preds.assign(split="test 2026/27")])

    both = pd.concat([valid, test])
    pall = np.vstack([pv["ensemble"], pt["ensemble"]])
    calib = ev.calibration_table(both["result"].to_numpy(), pall)

    importance = _importance(fitted2, test, feats)
    return BacktestResult(metrics, preds, calib, weights, importance)


def _importance(fitted: dict, frame: pd.DataFrame, feats: list[str]) -> pd.DataFrame:
    """Permutation importance (log-loss increase) of the GBM on the test season."""
    from sklearn.inspection import permutation_importance

    model, cols = fitted["gbm"]
    sample = frame.sample(min(len(frame), 2500), random_state=0)
    res = permutation_importance(model, sample[cols], sample["result"], scoring="neg_log_loss",
                                 n_repeats=5, random_state=0, n_jobs=-1)
    imp = pd.DataFrame({"feature": cols, "importance": res.importances_mean, "std": res.importances_std})
    forest, fcols = fitted["forest"]
    rf = forest[-1]
    imp = imp.merge(pd.DataFrame({"feature": fcols, "forest_impurity": rf.feature_importances_}), on="feature",
                    how="left")
    return imp.sort_values("importance", ascending=False).reset_index(drop=True)


# ---------------------------------------------------------------------------------
# Final fit and fixture predictions
# ---------------------------------------------------------------------------------
def predict_fixtures(table: pd.DataFrame, weights: dict[str, float], final_poisson: PoissonModel,
                     competitions: tuple[str, ...] = ("BL1", "DFB", "UCL")) -> pd.DataFrame:
    """Fit classifiers on every finished match and predict all open fixtures."""
    done = table[table["finished"] & table["pois_p_home"].notna()].copy()
    done = done[done.kickoff_utc >= TRAIN_START]
    done["result"] = outcome(done["home_goals"], done["away_goals"]).to_numpy()
    fitted = clf.fit_all(done, done["result"], model_features(table.columns))
    fx = table[(~table["finished"]) & table["competition"].isin(competitions)].copy()
    if fx.empty:
        return fx
    probs = clf.predict_all(fitted, fx)
    probs["poisson"] = fx[["pois_p_home", "pois_p_draw", "pois_p_away"]].to_numpy()
    probs["ensemble"] = ev.blend(probs, weights)
    rho = final_poisson.rho
    rows = []
    for i, (_, r) in enumerate(fx.iterrows()):
        target = tuple(probs["ensemble"][i])
        lam, mu = lambdas_for_probs(target, r.pois_lam_home, r.pois_lam_away, rho)
        mat = score_matrix(lam, mu, rho)
        mk = market_probs(mat)
        row = {
            "match_id": r.match_id, "competition": r.competition, "season": r.season, "round": r.get("round"),
            "date": r.date, "kickoff_utc": r.kickoff_utc, "home_team": r.home_team, "away_team": r.away_team,
            "neutral": r.neutral, "elo_home": r.elo_home, "elo_away": r.elo_away,
            "pois_lam_home": r.pois_lam_home, "pois_lam_away": r.pois_lam_away,
            "lam_home": lam, "lam_away": mu, "rho": rho,
            "top_scores": "; ".join(f"{s} ({p:.1%})" for s, p in top_scores(mat, 5)),
            **{k: v for k, v in mk.items() if k not in ("p_home", "p_draw", "p_away")},
        }
        for name, p in probs.items():
            row[f"p_{name}_home"], row[f"p_{name}_draw"], row[f"p_{name}_away"] = p[i]
        row["p_home"], row["p_draw"], row["p_away"] = probs["ensemble"][i]
        rows.append(row)
    return pd.DataFrame(rows).sort_values("kickoff_utc").reset_index(drop=True)
