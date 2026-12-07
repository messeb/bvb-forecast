"""Player statistics, absences and scorer forecasts (no network)."""

from __future__ import annotations

from pathlib import Path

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



SHARES = pd.DataFrame({"team": ["Borussia Dortmund"] * 3, "player_key": ["s guirassy", "f nmecha", "j brandt"],
                       "player": ["S. Guirassy", "F. Nmecha", "J. Brandt"], "share": [0.3, 0.2, 0.1],
                       "goals_window": [20, 10, 5]})


def _abs(player, **kw):
    row = {"team": "Borussia Dortmund", "player": player, "status": "out", "reason": "injury", "from_date": pd.NaT,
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


def test_doubtful_counts_half():
    out = pl.team_adjustment(_abs("S. Guirassy"), SHARES)
    doubt = pl.team_adjustment(_abs("S. Guirassy", status="doubtful"), SHARES)
    assert 1 - doubt["attack"] == pytest.approx((1 - out["attack"]) / 2)
    assert "doubtful" in doubt["players"][0]
    sp = pl.scorer_probabilities(1.5, SHARES, set(), {"s guirassy"}).set_index("player_key")
    full = pl.scorer_probabilities(1.5, SHARES, set()).set_index("player_key")
    assert sp.loc["s guirassy", "exp_goals"] < full.loc["s guirassy", "exp_goals"]
    assert sp.loc["f nmecha", "exp_goals"] > full.loc["f nmecha", "exp_goals"]


def test_feed_absences_one_row_per_player():
    feed = pd.DataFrame({"team": ["Borussia Dortmund"] * 3, "player": ["S. Guirassy", "E. Can", "Serhou Guirassy"],
                         "status": ["out", "out", "doubtful"], "reason": ["injury"] * 3,
                         "detail": ["Knee", "Calf", "Knee"], "from_date": ["2026-12-05", "2026-12-06", "2026-12-06"],
                         "source": ["api-football"] * 3})
    a = pl.feed_absences(feed).set_index("player_key")
    assert set(a.index) == {"s guirassy", "e can"} and set(a.origin) == {"feed"}
    assert a.loc["s guirassy", "status"] == "doubtful"          # latest report wins
    assert pl.feed_absences(feed.iloc[0:0]).empty


def test_apifootball_parse_maps_teams_reasons_and_skips_selection():
    from bvb_predict.sources import apifootball as af
    raw = {"response": [
        {"team": {"name": "Borussia Dortmund"}, "fixture": {"id": 1, "date": "2026-12-06T14:30:00+00:00"},
         "league": {"name": "Bundesliga"}, "player": {"id": 5, "name": "E. Can", "type": "Missing Fixture",
                                                       "reason": "Knee Injury"}},
        {"team": {"name": "SV Elversberg"}, "fixture": {"id": 2, "date": "2026-12-06T12:30:00+00:00"},
         "league": {"name": "Bundesliga"}, "player": {"id": 6, "name": "X. Y", "type": "Questionable",
                                                       "reason": "Red Card"}},
        {"team": {"name": "Inter"}, "fixture": {"id": 3, "date": "2026-12-06T19:45:00+00:00"},
         "league": {"name": "Serie A"}, "player": {"id": 7, "name": "A. B", "type": "Missing Fixture",
                                                    "reason": "Coach's Decision"}},
        {"team": {"name": "Unknown FC"}, "fixture": {"id": 4, "date": "2026-12-06T19:45:00+00:00"},
         "league": {"name": "X"}, "player": {"id": 8, "name": "C. D", "type": "Missing Fixture",
                                             "reason": "Illness"}},
    ]}
    known = {"Borussia Dortmund", "SV 07 Elversberg", "Inter"}
    df = af.parse(raw, known).set_index("player")
    assert list(df.index) == ["E. Can", "X. Y"]
    assert df.loc["E. Can", "reason"] == "injury" and df.loc["E. Can", "status"] == "out"
    assert df.loc["X. Y", "team"] == "SV 07 Elversberg"
    assert df.loc["X. Y", "reason"] == "suspension" and df.loc["X. Y", "status"] == "doubtful"


def test_apifootball_keeps_each_teams_latest_report(tmp_path, monkeypatch):
    from bvb_predict.sources import apifootball as af
    import json

    def report(day, players):
        return {"response": [{"team": {"name": "Borussia Dortmund"},
                              "fixture": {"id": hash(day) % 1000, "date": f"{day}T14:30:00+00:00"},
                              "league": {"name": "Bundesliga"},
                              "player": {"id": i, "name": n, "type": "Missing Fixture", "reason": "Knee Injury"}}
                             for i, n in enumerate(players)]}

    (tmp_path / "injuries_2026-11-29.json").write_text(json.dumps(report("2026-11-29", ["E. Can", "J. Lerma"])))
    (tmp_path / "injuries_2026-12-06.json").write_text(json.dumps(report("2026-12-06", ["E. Can"])))
    (tmp_path / "injuries_2026-12-20.json").write_text(json.dumps(report("2026-12-20", ["Z. Late"])))
    monkeypatch.setattr(af, "CACHE_DIR", tmp_path)
    cur = af.load(AS_OF, {"Borussia Dortmund"}, refresh=False)
    assert list(cur.player) == ["E. Can"]          # Lerma recovered; the 20 Dec report is after as-of
    assert cur.loc[0, "from_date"] == "2026-12-06"


def test_next_game_card_is_valid_svg(tmp_path):
    import xml.dom.minidom

    from bvb_predict.cards import round_label, write_next_game_card

    preds = pd.DataFrame([{
        "match_id": "BL1-2026-1", "competition": "BL1", "round": "13. Spieltag",
        "kickoff_utc": "2026-12-12T14:30:00Z", "home_team": "Borussia Dortmund", "away_team": "FC Augsburg",
        "lam_home": 2.0, "lam_away": 1.1, "rho": -0.05, "p_home": 0.58, "p_draw": 0.22, "p_away": 0.20,
        "exp_home_goals": 2.0, "exp_away_goals": 1.09, "absences_home": "E. Can (injury); J. Lerma (injury)",
        "absences_away": ""}])
    preds.to_csv(tmp_path / "predictions.csv", index=False)
    out = write_next_game_card(tmp_path, tmp_path / "card.svg", as_of=pd.Timestamp("2026-12-06T23:00Z"))
    svg = out.read_text(encoding="utf-8")
    xml.dom.minidom.parseString(svg)  # well-formed
    assert "BVB" in svg and "AUGSBURG" in svg and "Matchday 13".upper() in svg
    assert "2 BVB absences applied" in svg and "6 Dec 2026, 23:00 UTC" in svg
    assert round_label("Achtelfinale") == "Round of 16"


def test_outlook_cards_are_valid_svg():
    import xml.dom.minidom

    from bvb_predict.cards import ordinal, write_outlook_cards
    from bvb_predict.config import CURATED_DIR

    if not (CURATED_DIR / "sim_ucl_knockout.csv").exists():
        pytest.skip("published datasets not present")
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        paths = write_outlook_cards(CURATED_DIR, Path(tmp))
        assert len(paths) == 4
        for p in paths:
            xml.dom.minidom.parse(str(p))
    assert [ordinal(n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 22)] == \
        ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd"]


def test_readme_blocks_replace_only_marked_text():
    from bvb_predict.readme import _bar, replace_block

    text = "a\n<!-- generated:x -->\nold\n<!-- /generated:x -->\nb\n"
    assert replace_block(text, "x", "new") == "a\n<!-- generated:x -->\nnew\n<!-- /generated:x -->\nb\n"
    for probs in [(0.36, 0.21, 0.43), (0.65, 0.2, 0.15), (0.333, 0.333, 0.334)]:
        assert _bar(*probs).count("🟩") + _bar(*probs).count("⬜") + _bar(*probs).count("🟥") == 10


def test_tip_maximises_expected_kicktipp_points():
    import itertools

    from bvb_predict.tips import forecast_matrix, kicktipp_points, tip

    # BVB-Inter, 6 Dec: 1:1 is the single most likely score, but an Inter win is likelier than a draw.
    args = (1.486645, 1.674652, -0.016762, 0.35585, 0.205409, 0.438741)
    h, a, p, ev = tip(*args)
    assert (h, a) == (1, 2) and 0 < p < 1
    m = forecast_matrix(*args)
    brute = {t: sum(m[i, j] * kicktipp_points(*t, i, j) for i in range(m.shape[0]) for j in range(m.shape[1]))
             for t in itertools.product(range(6), range(6))}
    assert abs(ev - max(brute.values())) < 1e-9
    assert brute[(1, 1)] < ev
    # The rescaled matrix keeps the ensemble's win / draw / loss totals.
    import numpy as np
    i, j = np.indices(m.shape)
    assert abs(m[i > j].sum() - 0.35585) < 1e-9 and abs(m[i == j].sum() - 0.205409) < 1e-9
    assert kicktipp_points(2, 1, 2, 1) == 4
    assert kicktipp_points(2, 1, 3, 2) == 3
    assert kicktipp_points(2, 0, 3, 2) == 2
    assert kicktipp_points(1, 1, 0, 0) == 2
    assert kicktipp_points(2, 1, 1, 2) == 0


def test_tip_ledger_freezes_played_matches(tmp_path):
    import pandas as pd
    from bvb_predict.config import FOCUS_TEAM
    from bvb_predict.tips import update_ledger

    def preds(lam):
        return pd.DataFrame([{"match_id": m, "kickoff_utc": k, "competition": "BL1", "round": "1. Spieltag",
                              "home_team": FOCUS_TEAM, "away_team": "X", "lam_home": lam, "lam_away": 1.0,
                              "rho": 0.0, "p_home": 0.6, "p_draw": 0.2, "p_away": 0.2,
                              "exp_home_goals": lam, "exp_away_goals": 1.0}
                             for m, k in (("a", "2026-09-01T18:00Z"), ("b", "2026-09-08T18:00Z"))])

    path = tmp_path / "tips.csv"
    update_ledger(preds(2.0), pd.Timestamp("2026-08-31T00:00Z"), path)
    led = update_ledger(preds(4.0), pd.Timestamp("2026-09-02T00:00Z"), path)
    first = led.set_index("match_id")
    assert first.loc["a", "forecast_as_of"].startswith("2026-08-31")   # frozen at kickoff
    assert first.loc["b", "forecast_as_of"].startswith("2026-09-02")   # refreshed
    # An older backfill must not overwrite the newer tip for b.
    led = update_ledger(preds(1.0), pd.Timestamp("2026-08-30T00:00Z"), path).set_index("match_id")
    assert led.loc["b", "forecast_as_of"].startswith("2026-09-02")


def test_ledger_reads_mixed_timestamp_formats(tmp_path):
    """A live run once wrote microseconds next to whole seconds; reading the ledger must not fail."""
    import pandas as pd
    from bvb_predict.config import FOCUS_TEAM
    from bvb_predict.tips import update_ledger

    preds = pd.DataFrame([{"match_id": "c", "kickoff_utc": "2026-12-09T20:00Z", "competition": "UCL",
                           "round": "6.Spieltag", "home_team": FOCUS_TEAM, "away_team": "Inter",
                           "lam_home": 1.5, "lam_away": 1.7, "rho": 0.0, "p_home": 0.36, "p_draw": 0.21,
                           "p_away": 0.43, "exp_home_goals": 1.5, "exp_away_goals": 1.7}])
    path = tmp_path / "tips.csv"
    update_ledger(preds, pd.Timestamp("2026-12-07T15:04:51.478611Z"), path)
    led = update_ledger(preds, pd.Timestamp("2026-12-08T05:17:00Z"), path)
    assert led.forecast_as_of.iloc[0].startswith("2026-12-08T05:17")


def test_api_key_is_stripped(monkeypatch):
    from bvb_predict.sources import apifootball

    monkeypatch.setenv("API_FOOTBALL_KEY", "abc123\n")
    assert apifootball._key() == "abc123"


def test_readme_absence_and_scorer_tables(tmp_path):
    from bvb_predict.readme import absence_table, scorer_table

    pd.DataFrame([{"team": "Borussia Dortmund", "player": "S. Inacio", "status": "out", "reason": "injury",
                   "note": "Knee Injury", "origin": "feed"}]).to_csv(tmp_path / "absences.csv", index=False)
    pd.DataFrame([
        {"match_id": "m1", "team": "Borussia Dortmund", "player": "S. Guirassy", "player_key": "s guirassy",
         "share": 0.24, "absent": False, "p_score": 0.32, "p_two_plus": 0.06},
        {"match_id": "m1", "team": "Borussia Dortmund", "player": "Samuele Inácio", "player_key": "s inacio",
         "share": 0.04, "absent": True, "p_score": 0.0, "p_two_plus": 0.0},
    ]).to_csv(tmp_path / "player_forecasts.csv", index=False)
    pd.DataFrame([{"team": "Borussia Dortmund", "player_key": "s inacio", "share": 0.04}]).to_csv(
        tmp_path / "scoring_shares.csv", index=False)
    match = pd.Series({"match_id": "m1", "absences_home": "S. Inacio (injury)", "absence_factor_home": 0.96})

    absences = absence_table(tmp_path, match, "home", "Inter")
    assert absences[0] == "### Absences against Inter" and "by 4%" in absences[2]
    assert "| Inacio | out | Knee Injury | 4% |" in absences
    scorers = scorer_table(tmp_path, match, "Inter")
    assert "| Guirassy | 32% | 6% | 24% |" in scorers and not any("Inacio" in line for line in scorers)

    none = absence_table(tmp_path, pd.Series({"match_id": "m1", "absences_home": None}), "home", "Inter")
    assert none[2] == "None reported by the injury feed."


def test_last_run_badge():
    from bvb_predict.readme import last_run_block

    ok = last_run_block({"as_of": "2026-12-07T16:05:53+00:00", "generated_at": "2026-12-07T16:06:58+00:00",
                         "status": "succeeded", "quality": {"checks": 287, "passed": 287, "failed": []}})
    assert "FDE100" in ok and "labelColor=111111" in ok and "16:06 UTC · 287/287 checks passed" in ok
    bad = last_run_block({"as_of": "2026-12-07T16:05:53Z", "status": "failed", "quality": {}})
    assert "DC3C3D" in bad and "failed" in bad


def test_gameday_page_from_published_data(tmp_path):
    from bvb_predict.config import CURATED_DIR
    from bvb_predict.gameday import build, gameday_context, gameday_html, release_notes, slug

    ctx = gameday_context(CURATED_DIR)
    if ctx is None:  # season over: nothing to show
        return
    assert abs(ctx["p_win"] + ctx["p_draw"] + ctx["p_loss"] - 1) < 1e-6
    assert ctx["kickoff"] > ctx["as_of"] and slug(ctx).startswith(f"gameday-{ctx['kickoff']:%Y-%m-%d}-")
    page = gameday_html(ctx)
    assert page.startswith("<!DOCTYPE html>") and f"{ctx['tip'][0]}:{ctx['tip'][1]}" in page
    assert "Tip" in release_notes(ctx)
    res = build(CURATED_DIR, tmp_path, html_only=True)
    assert res["tag"] == slug(ctx) and Path(res["file"]).exists() and Path(res["notes"]).exists()
