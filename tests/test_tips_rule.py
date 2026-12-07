"""Tip rules: published tips are restored after a rule change and every tip says which rule made it."""

from __future__ import annotations

import numpy as np
import pandas as pd

from bvb_predict import tips

CHANGE = pd.Timestamp("2026-12-07T14:50:35Z")


def _row(match_id: str, kickoff: str, th: int, ta: int, exp: float | None = None, rule: str = "v2") -> dict:
    return {"match_id": match_id, "kickoff_utc": kickoff, "competition": "BL1", "round": "1. Spieltag",
            "home_team": "Borussia Dortmund", "away_team": "Opp", "forecast_as_of": "2026-11-01T00:00:00+00:00",
            "tip_home": th, "tip_away": ta, "p_tip": 0.1, "exp_points": exp, "p_win": 0.5, "p_draw": 0.2,
            "p_loss": 0.3, "exp_goals_home": 1.5, "exp_goals_away": 1.0, "lam_home": 1.5, "lam_away": 1.0,
            "rho": -0.1, "rule": rule}


def test_restore_puts_back_the_published_tip_of_a_played_match():
    published = pd.DataFrame([_row("A", "2026-11-07T14:30:00+00:00", 2, 0, rule=np.nan)])[tips.COLUMNS[:-1]]
    ledger = pd.DataFrame([_row("A", "2026-11-07T14:30:00+00:00", 2, 1, exp=2.1)])  # rewritten by the new rule
    out = tips.restore_published(ledger, published, CHANGE)
    row = out.iloc[0]
    assert (row.tip_home, row.tip_away) == (2, 0)
    assert row.rule == tips.PUBLISHED_RULE
    assert pd.isna(row.exp_points)  # not recorded at the time, so not invented


def test_restore_keeps_tips_for_matches_after_the_change_as_they_are():
    published = pd.DataFrame([_row("B", "2027-01-30T14:30:00+00:00", 2, 0)])[tips.COLUMNS[:-1]]
    ledger = pd.DataFrame([_row("B", "2027-01-30T14:30:00+00:00", 2, 1, exp=2.1)])
    out = tips.restore_published(ledger, published, CHANGE)
    assert (out.iloc[0].tip_home, out.iloc[0].tip_away) == (2, 1)
    assert out.iloc[0].rule == "v2" and out.iloc[0].exp_points == 2.1


def test_restore_adds_matches_missing_from_the_ledger_only_if_they_were_published():
    published = pd.DataFrame([_row("C", "2026-10-01T14:30:00+00:00", 1, 0)])[tips.COLUMNS[:-1]]
    ledger = pd.DataFrame([_row("D", "2026-10-08T14:30:00+00:00", 1, 1, exp=1.0)])
    out = tips.restore_published(ledger, published, CHANGE)
    assert set(out.match_id) == {"C", "D"}
    assert list(out.columns) == tips.COLUMNS


def test_new_tips_carry_the_current_rule(tmp_path):
    preds = pd.DataFrame([{
        "match_id": "E", "kickoff_utc": "2026-12-20T14:30:00+00:00", "competition": "BL1", "round": "14. Spieltag",
        "home_team": "Borussia Dortmund", "away_team": "Opp", "p_home": 0.5, "p_draw": 0.25, "p_away": 0.25,
        "lam_home": 1.6, "lam_away": 1.0, "rho": -0.1, "exp_home_goals": 1.6, "exp_away_goals": 1.0,
    }])
    out = tips.update_ledger(preds, pd.Timestamp("2026-12-08T00:00Z"), path=tmp_path / "tips.csv")
    assert list(out.rule) == [tips.TIP_RULE]
    assert out.exp_points.notna().all()
