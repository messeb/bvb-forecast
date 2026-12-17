"""Unit tests for the modelling core (no network)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from bvb_predict import evaluation as ev
from bvb_predict.features import colley, elo_ratings, implied_probabilities, long_format, pagerank, rolling_form
from bvb_predict.models.poisson import (
    PoissonModel,
    lambdas_for_probs,
    market_probs,
    outcome_probs,
    score_matrix,
    team_leagues,
)
from bvb_predict.simulation import simulate_table, summarise
from bvb_predict.sources.openligadb import parse
from bvb_predict.teams import canonical


def _matches(rows):
    df = pd.DataFrame(rows, columns=["home_team", "away_team", "home_goals", "away_goals", "day"])
    df["match_id"] = [f"m{i}" for i in range(len(df))]
    df["kickoff_utc"] = pd.Timestamp("2026-08-01", tz="UTC") + pd.to_timedelta(df["day"], unit="D")
    df["date"] = df["kickoff_utc"].dt.tz_localize(None).dt.normalize()
    df["competition"] = "BL1"
    df["season"] = 2026
    df["neutral"] = False
    df["finished"] = df["home_goals"].notna()
    for c in ("home_xg", "away_xg", "home_sot", "away_sot"):
        df[c] = np.nan
    return df


LEAGUE = _matches([
    ("A", "B", 2, 0, 0), ("C", "D", 1, 1, 0), ("B", "C", 0, 1, 7), ("D", "A", 0, 3, 7),
    ("A", "C", 2, 1, 14), ("B", "D", 1, 1, 14), ("C", "A", 0, 0, 21), ("D", "B", 2, 2, 21),
])


def test_canonical_names_merge_source_spellings():
    assert canonical("Dortmund") == "Borussia Dortmund"
    assert canonical("Inter Mailand") == canonical("Inter") == "Inter"
    assert canonical("SSC Napoli ") == canonical("SSC Neapel") == "Napoli"
    assert canonical("Some New Club") == "Some New Club"


def test_elo_is_zero_sum_and_favours_winner():
    pre, hist = elo_ratings(LEAGUE)
    final = hist.sort_values("kickoff_utc").groupby("team").tail(1).set_index("team")["elo"]
    assert final.sum() == pytest.approx(4 * 1550.0)
    assert final["A"] == final.max()


def test_colley_average_is_one_half_and_orders_teams():
    r = colley(LEAGUE, ["A", "B", "C", "D"])
    assert np.mean(list(r.values())) == pytest.approx(0.5)
    assert r["A"] > r["B"]


def test_pagerank_is_normalised_to_league_size():
    r = pagerank(LEAGUE, ["A", "B", "C", "D"])
    assert sum(r.values()) == pytest.approx(4.0)
    chain = _matches([("A", "B", 1, 0, 0), ("B", "C", 1, 0, 7), ("A", "C", 2, 0, 14)])
    r = pagerank(chain, ["A", "B", "C"])
    assert r["A"] > r["B"] > r["C"]


def test_rolling_form_has_no_leakage():
    form = rolling_form(long_format(LEAGUE))
    first = form[form.match_id == "m0"]
    assert first["gf_avg3"].isna().all(), "first match must not see its own goals"
    a_second = form[(form.match_id == "m3") & (form.team == "A")]
    assert a_second["gf_avg3"].iloc[0] == pytest.approx(2.0)  # only the 2:0 before it


def test_rolling_form_carries_latest_form_into_fixtures():
    fx = pd.concat([LEAGUE, _matches([("A", "D", None, None, 28)]).assign(match_id="fx")])
    form = rolling_form(long_format(fx))
    a = form[(form.match_id == "fx") & (form.team == "A")]
    assert a["points_avg3"].iloc[0] == pytest.approx((3 + 3 + 1) / 3)


def test_score_matrix_is_a_distribution_and_dc_shifts_draws():
    m0, m1 = score_matrix(1.4, 1.1, 0.0), score_matrix(1.4, 1.1, -0.1)
    assert m0.sum() == pytest.approx(1.0) and m1.sum() == pytest.approx(1.0)
    assert np.trace(m1) > np.trace(m0)  # negative rho inflates 0:0 and 1:1
    mk = market_probs(m0)
    assert mk["p_home"] + mk["p_draw"] + mk["p_away"] == pytest.approx(1.0)
    assert mk["exp_home_goals"] == pytest.approx(1.4, abs=1e-3)


def test_lambdas_for_probs_keeps_total_and_matches_home_share():
    lam, mu = lambdas_for_probs((0.6, 0.2, 0.2), 1.6, 1.2, -0.05)
    assert lam + mu == pytest.approx(2.8)
    h, _, a = outcome_probs(score_matrix(lam, mu, -0.05))
    assert h / (h + a) == pytest.approx(0.75, abs=1e-4)


def test_poisson_model_recovers_strength_order():
    rng = np.random.default_rng(0)
    rows, day = [], 0
    strength = {"Strong": 2.2, "Mid": 1.4, "Weak": 0.8}
    teams = list(strength)
    for _ in range(40):
        for h in teams:
            for a in teams:
                if h != a:
                    rows.append((h, a, rng.poisson(strength[h] * 1.1 / strength[a] ** 0.5),
                                 rng.poisson(strength[a] / strength[h] ** 0.5), day))
                    day += 1
    df = _matches(rows)
    model = PoissonModel().fit(df, df.kickoff_utc.max() + pd.Timedelta(days=1), team_leagues(df))
    lam_s, _ = model.predict_lambdas(["Strong"], ["Weak"], [False], ["BL1"], ["BL1"])
    lam_w, _ = model.predict_lambdas(["Weak"], ["Strong"], [False], ["BL1"], ["BL1"])
    assert lam_s[0] > 2 * lam_w[0]


def test_metrics_and_weights():
    y = np.array(["H", "D", "A"])
    perfect = np.eye(3)
    assert ev.log_loss(y, perfect) == pytest.approx(0.0, abs=1e-9)
    assert ev.rps(y, perfect) == 0.0 and ev.accuracy(y, perfect) == 1.0
    uniform = np.full((3, 3), 1 / 3)
    assert ev.log_loss(y, uniform) == pytest.approx(np.log(3))
    w = ev.best_weights(y, {"good": perfect * 0.9 + 0.1 / 3, "bad": uniform})
    assert w["good"] == pytest.approx(1.0)


def test_implied_probabilities_remove_overround():
    p = implied_probabilities([2.0], [3.5], [4.0])
    assert p.sum() == pytest.approx(1.0)
    assert p[0, 0] == pytest.approx(0.5 / 1.0357, abs=1e-3)


def test_simulation_with_no_open_fixtures_is_deterministic():
    sim = simulate_table(LEAGUE, LEAGUE.iloc[0:0].assign(lam_home=[], lam_away=[], rho=[]), n=50)
    s = summarise(sim, {"top": (1, 1)}).set_index("team")
    assert s.loc["A", "p_top"] == 1.0
    assert s.loc["A", "exp_points"] == 3 + 3 + 3 + 1


def test_simulation_probabilities_sum_to_one():
    fx = _matches([("A", "B", None, None, 30), ("C", "D", None, None, 30)]).assign(lam_home=1.5, lam_away=1.0, rho=-0.05)
    s = summarise(simulate_table(LEAGUE, fx, n=2000), {"top": (1, 1)})
    pos_cols = [f"pos_{k}" for k in range(1, 5)]
    assert np.allclose(s[pos_cols].sum(axis=1), 1.0)
    assert np.allclose(s[pos_cols].sum(axis=0), 1.0)


def test_openligadb_parse_handles_cup_extra_time_and_penalties():
    raw = [{
        "matchID": 1, "matchDateTimeUTC": "2025-10-28T17:30:00Z", "matchIsFinished": True,
        "group": {"groupName": "2. Runde", "groupOrderID": 2},
        "team1": {"teamName": "Eintracht Frankfurt"}, "team2": {"teamName": "Borussia Dortmund"},
        "matchResults": [
            {"resultTypeKind": "HalfTime", "pointsTeam1": 1, "pointsTeam2": 0},
            {"resultTypeKind": "After90Minutes", "pointsTeam1": 1, "pointsTeam2": 1},
            {"resultTypeKind": "AfterPenalties", "pointsTeam1": 3, "pointsTeam2": 5},
        ],
    }]
    row = parse(raw, "DFB", 2025).iloc[0]
    assert (row.home_goals, row.away_goals) == (1, 1)
    assert (row.home_pens, row.away_pens) == (3, 5)
    assert row.finished


def test_foreign_match_id_parts_are_ascii_and_stable():
    from bvb_predict.transform import _id_part
    assert _id_part("Atlético Madrid") == "AtleticoMadrid"
    assert _id_part("Fenerbahçe") == "Fenerbahce"
    assert _id_part("Paris Saint-Germain") == "ParisSaintGermain"


def test_ucl_knockout_bracket_is_consistent():
    import numpy as np

    from bvb_predict.simulation import UCL_STAGE_COLUMNS, simulate_ucl_knockout

    teams = [f"T{i:02d}" for i in range(36)]
    n = 2000
    rng = np.random.default_rng(0)
    pos = np.array([rng.permutation(36) + 1 for _ in range(n)]).T  # (teams, runs)
    strength = {t: 0.4 - 0.02 * i for i, t in enumerate(teams)}
    params = {"poisson": {"intercept": 0.2, "home": 0.2, "attack": strength,
                          "defence": {t: -v for t, v in strength.items()}, "league_attack": {},
                          "league_defence": {}, "team_league": {}}}
    out = simulate_ucl_knockout({"teams": teams, "position": pos, "n": n}, params).set_index("team")
    totals = out[UCL_STAGE_COLUMNS].sum()
    assert np.allclose(totals.to_numpy(), [24, 16, 8, 4, 2, 1])
    assert (out[UCL_STAGE_COLUMNS].diff(axis=1).iloc[:, 1:] <= 1e-12).all().all()  # stages are nested
    assert out.loc["T00", "p_winner"] > out.loc["T35", "p_winner"]


def test_hide_undrawn_rounds_keeps_only_drawn_cup_rounds():
    from bvb_predict.config import CURRENT_SEASON
    from bvb_predict.pipeline import hide_undrawn_rounds

    ts = lambda s: pd.Timestamp(s, tz="UTC")  # noqa: E731
    rows = [("DFB", "1. Runde", "2026-08-21"), ("DFB", "1. Runde", "2026-08-24"),
            ("DFB", "2. Runde", "2026-10-27"), ("DFB", "Achtelfinale", "2026-12-02"),
            ("UCL", "1.Spieltag", "2026-09-08"), ("UCL", "8.Spieltag", "2027-01-27"),
            ("UCL", "Playoffs", "2027-02-16"), ("BL1", "1. Spieltag", "2026-08-29")]
    m = pd.DataFrame(rows, columns=["competition", "round", "kickoff_utc"]).assign(season=CURRENT_SEASON)
    m["kickoff_utc"] = m.kickoff_utc.map(ts)
    early = hide_undrawn_rounds(m, ts("2026-08-22"))
    assert set(early["round"]) == {"1. Runde", "1.Spieltag", "8.Spieltag", "1. Spieltag"}
    later = hide_undrawn_rounds(m, ts("2026-09-01"))
    assert "2. Runde" in set(later["round"]) and "Achtelfinale" not in set(later["round"])
    assert len(hide_undrawn_rounds(m, ts("2027-02-01"))) == len(m)


def test_footballdata_drops_implausible_match_statistics():
    # Atromitos-AEK (G1, 16 Dec 2026) as published: shots on target above shots, xG 10/11.
    from bvb_predict.sources import footballdata as fd

    raw = pd.DataFrame({
        "Date": ["16/12/2026", "16/12/2026"], "HomeTeam": ["Atromitos", "Aris"], "AwayTeam": ["AEK", "PAOK"],
        "FTHG": [0, 1], "FTAG": [3, 1], "HS": [1, 12], "AS": [6, 9], "HST": [14, 4], "AST": [19, 3],
        "HxG": [10.0, 1.4], "AxG": [11.0, 0.9], "AvgH": [4.5, 2.6], "AvgD": [3.6, 3.2], "AvgA": [1.8, 2.8],
    })
    out = fd.parse(raw, "G1", 2026)
    stats = list(fd.KEEP.values())
    assert out.loc[0, stats].isna().all()          # bad row: statistics blanked
    assert out.loc[0, ["home_goals", "away_goals"]].tolist() == [0, 3]   # result kept
    assert out.loc[0, "odds_away"] == 1.8                                # odds kept
    assert out.loc[1, ["home_shots", "away_xg"]].tolist() == [12, 0.9]   # good row untouched
