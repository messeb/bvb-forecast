"""Player statistics, absences and scorer forecasts (no network)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from bvb_predict import players as pl
from bvb_predict.models.poisson import outcome_probs, score_matrix
from bvb_predict.sources.openligadb import parse_goals

AS_OF = pd.Timestamp("2026-12-06T23:00Z")


def test_player_key_merges_spellings():
    assert pl.player_key("Julian Brandt") == pl.player_key("J. Brandt") == "j brandt"
    assert pl.player_key("Samuele Inácio") == "s inacio"
    assert pl.player_key("Rodri") == "rodri"
    assert pl.player_key(None) is None and pl.player_key(float("nan")) is None


def _raw_match(goals, final=(2, 1), aet=None, pens=None):
    results = [{"resultTypeKind": "After90Minutes", "pointsTeam1": final[0], "pointsTeam2": final[1]}]
    if aet:
        results.append({"resultTypeKind": "AfterExtraTime", "pointsTeam1": aet[0], "pointsTeam2": aet[1]})
    if pens:
        results.append({"resultTypeKind": "AfterPenalties", "pointsTeam1": pens[0], "pointsTeam2": pens[1]})
    return {"matchID": 7, "matchIsFinished": True, "matchDateTimeUTC": "2026-11-01T14:30:00Z",
            "team1": {"teamId": 1, "teamName": "Borussia Dortmund"}, "team2": {"teamId": 2, "teamName": "Inter"},
            "matchResults": results, "goals": goals}


def _goal(s1, s2, name, own=False, minute=10):
    return {"goalID": s1 * 10 + s2, "scoreTeam1": s1, "scoreTeam2": s2, "goalGetterName": name,
            "matchMinute": minute, "isOwnGoal": own, "isPenalty": False, "isOvertime": False}


def test_parse_goals_credits_own_goals_and_drops_shootout():
    raw = [_raw_match([_goal(1, 0, "S. Guirassy"), _goal(1, 1, "N. Schlotterbeck", own=True),
                       _goal(2, 1, "Julian Brandt"), _goal(3, 1, "X"), _goal(3, 2, "Y")],
                      final=(2, 1), pens=(1, 1))]
    g = parse_goals(raw, "DFB", 2026)
    assert list(g.scoring_team) == ["Borussia Dortmund", "Inter", "Borussia Dortmund", "Borussia Dortmund", "Inter"]
    og = g[g.own_goal].iloc[0]
    assert og.player_team == "Borussia Dortmund" and og.scoring_team == "Inter"
    assert list(g.shootout) == [False, False, False, True, True]




def test_load_absences_normalises(tmp_path):
    p = tmp_path / "a.csv"
    pd.DataFrame([{"team": "Dortmund", "player": "Serhou Guirassy", "reason": "Injury", "from_date": "2026-12-01",
                   "until_date": "", "attack_impact": "", "defence_impact": "", "source": "", "note": ""}]
                 ).to_csv(p, index=False)
    a = pl.load_absences(p)
    assert a.loc[0, "team"] == "Borussia Dortmund" and a.loc[0, "reason"] == "injury"
    assert a.loc[0, "player_key"] == "s guirassy" and pd.isna(a.loc[0, "until_date"])
    assert pl.load_absences(tmp_path / "missing.csv").empty


SHARES = pd.DataFrame({"team": ["Borussia Dortmund"] * 3, "player_key": ["s guirassy", "f nmecha", "j brandt"],
                       "player": ["S. Guirassy", "F. Nmecha", "J. Brandt"], "share": [0.3, 0.2, 0.1],
                       "goals_window": [20, 10, 5]})


def _abs(player, **kw):
    row = {"team": "Borussia Dortmund", "player": player, "reason": "injury", "from_date": pd.NaT,
           "until_date": pd.NaT, "attack_impact": np.nan, "defence_impact": np.nan, "source": "", "note": "",
           "player_key": pl.player_key(player)}
    row.update(kw)
    return pd.DataFrame([row])


def test_team_adjustment_defaults_and_caps():
    adj = pl.team_adjustment(_abs("S. Guirassy"), SHARES)
    assert adj["attack"] == pytest.approx(1 - 0.5 * 0.3) and adj["defence"] == 1.0
    keeper = pl.team_adjustment(_abs("G. Kobel", defence_impact=0.08), SHARES)
    assert keeper["attack"] == 1.0 and keeper["defence"] == pytest.approx(1.08)
    many = pl.team_adjustment(_abs("S. Guirassy", attack_impact=0.25).pipe(
        lambda a: pd.concat([a, _abs("F. Nmecha", attack_impact=0.25)])), SHARES)
    assert many["attack"] == pytest.approx(1 - pl.MAX_ADJUSTMENT)


def test_active_window_and_open_ended():
    a = _abs("S. Guirassy", from_date=pd.Timestamp("2026-12-01", tz="UTC"),
             until_date=pd.Timestamp("2026-12-10", tz="UTC"))
    assert len(pl.active_absences(a, "Borussia Dortmund", pd.Timestamp("2026-12-09T20:00Z"), AS_OF)) == 1
    assert pl.active_absences(a, "Borussia Dortmund", pd.Timestamp("2026-12-19T20:00Z"), AS_OF).empty
    open_end = _abs("S. Guirassy")
    assert len(pl.active_absences(open_end, "Borussia Dortmund", AS_OF + pd.Timedelta(days=10), AS_OF)) == 1
    assert pl.active_absences(open_end, "Borussia Dortmund", AS_OF + pd.Timedelta(days=30), AS_OF).empty


def _pred():
    lam, mu, rho = 1.8, 1.1, -0.05
    h, d, a = outcome_probs(score_matrix(lam, mu, rho))
    return pd.DataFrame([{"match_id": "m1", "kickoff_utc": AS_OF + pd.Timedelta(days=3), "competition": "BL1",
                          "home_team": "Borussia Dortmund", "away_team": "FC Augsburg", "neutral": False,
                          "lam_home": lam, "lam_away": mu, "rho": rho, "p_home": h, "p_draw": d, "p_away": a,
                          "p_over_2_5": 0.5, "p_btts": 0.5, "top_scores": ""}])


def test_apply_absences_lowers_win_probability_and_keeps_distribution():
    base = _pred()
    out = pl.apply_absences(base, _abs("S. Guirassy"), SHARES, AS_OF).iloc[0]
    assert out.p_home < base.p_home[0] and out.p_away > base.p_away[0]
    assert out.p_home + out.p_draw + out.p_away == pytest.approx(1.0)
    assert out.lam_home == pytest.approx(1.8 * 0.85) and out.absence_factor_home == pytest.approx(0.85)
    assert out.p_home_no_absences == pytest.approx(base.p_home[0])
    assert "S. Guirassy (injury)" in out.absences_home
    untouched = pl.apply_absences(base, _abs("S. Guirassy").iloc[0:0], SHARES, AS_OF).iloc[0]
    assert untouched.p_home == base.p_home[0] and untouched.absence_factor_home == 1.0


def test_scorer_probabilities_redistribute_and_respect_team_lambda():
    lam = 1.53
    sp = pl.scorer_probabilities(lam, SHARES, {"s guirassy"}).set_index("player_key")
    assert sp.loc["s guirassy", "p_score"] == 0.0
    assert sp.loc["f nmecha", "exp_goals"] == pytest.approx(lam * 0.2 / 0.7)
    assert sp["exp_goals"].sum() <= lam + 1e-9
    full = pl.scorer_probabilities(lam, SHARES, set()).set_index("player_key")
    assert full.loc["s guirassy", "p_score"] == pytest.approx(1 - np.exp(-lam * 0.3))
