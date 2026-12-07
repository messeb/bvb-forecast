"""Bundesliga position by matchday: real table, expectation history and chart (no network)."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pandas as pd
import pytest

from bvb_predict import position
from bvb_predict.config import FOCUS_TEAM

SEASON = 2026
TEAMS = [FOCUS_TEAM, "Bayern", "Leipzig", "Leverkusen"]


def _match(md: int, home: str, away: str, hg: int, ag: int, kickoff: str, finished=True) -> dict:
    return {"competition": "BL1", "season": SEASON, "round": f"{md}. Spieltag", "home_team": home,
            "away_team": away, "home_goals": hg, "away_goals": ag, "finished": finished,
            "kickoff_utc": kickoff}


def _matches() -> pd.DataFrame:
    rows = [
        _match(1, FOCUS_TEAM, "Bayern", 2, 0, "2026-08-28T13:30:00Z"),
        _match(1, "Leipzig", "Leverkusen", 1, 1, "2026-08-28T13:30:00Z"),
        _match(2, "Bayern", FOCUS_TEAM, 1, 1, "2026-09-04T13:30:00Z"),
        _match(2, "Leverkusen", "Leipzig", 0, 2, "2026-09-04T13:30:00Z"),
        _match(3, "Leipzig", FOCUS_TEAM, 0, 1, "2026-09-11T13:30:00Z"),
        _match(3, "Bayern", "Leverkusen", 3, 0, "2026-09-11T13:30:00Z", finished=False),
    ]
    rows.append({**_match(2, "X", "Y", 0, 0, "2026-09-04T13:30:00Z"), "competition": "DFB"})
    return pd.DataFrame(rows)


def test_complete_matchdays_need_every_match_finished_and_read():
    m = _matches()
    assert position.complete_matchdays(m, SEASON, pd.Timestamp("2026-09-30T00:00Z")) == [1, 2]
    # matchday 1 kicked off 28 Aug 13:30; its results are read 2.5 hours later, not before
    assert position.complete_matchdays(m, SEASON, pd.Timestamp("2026-08-28T14:00Z")) == []
    # matchday 3 has an unfinished match, so it never counts as complete
    assert 3 not in position.complete_matchdays(m, SEASON, pd.Timestamp("2026-12-31T00:00Z"))


def test_real_positions_follow_points_then_goal_difference():
    real = position.real_positions(_matches(), SEASON, pd.Timestamp("2026-09-30T00:00Z"))
    assert list(real.matchday) == [1, 2]
    assert list(real.real_points) == [3, 4]
    assert list(real.real_position) == [1, 1]


def test_record_run_appends_one_row_per_run_and_dedupes_by_as_of(tmp_path):
    summary = pd.DataFrame([
        {"team": FOCUS_TEAM, "exp_position": 2.5, "exp_points": 68.0, "current_points": 3,
         "p_Champion": 0.2, "p_Top 4 (Champions League)": 0.9},
        {"team": "Bayern", "exp_position": 1.4, "exp_points": 75.0, "current_points": 6,
         "p_Champion": 0.6, "p_Top 4 (Champions League)": 0.99},
    ])
    m = _matches()
    first = position.record_run(tmp_path, pd.Timestamp("2026-09-30T00:00Z"), m, summary, SEASON)
    again = position.record_run(tmp_path, pd.Timestamp("2026-09-30T00:00Z"), m, summary, SEASON)
    later = position.record_run(tmp_path, pd.Timestamp("2026-10-07T00:00Z"), m, summary, SEASON)
    assert len(first) == 1 and len(again) == 1 and len(later) == 2
    assert later.iloc[-1].matchday_complete == 2 and later.iloc[-1].exp_position == 2.5
    assert list(later.columns) == position.HISTORY_COLUMNS


def test_expected_by_matchday_keeps_the_latest_run_of_each_matchday():
    history = pd.DataFrame({
        "as_of": ["2026-09-01T00:00:00Z", "2026-09-02T00:00:00Z", "2026-09-10T00:00:00Z"],
        "matchday_complete": [1, 1, 2],
        "exp_position": [3.2, 3.0, 2.6],
        "exp_points": [62.0, 63.0, 66.0],
    })
    exp = position.expected_by_matchday(history)
    assert list(exp.matchday) == [1, 2]
    assert list(exp.expected_position) == [3.0, 2.6]


def test_chart_is_valid_svg_with_one_point_per_matchday(tmp_path):
    m = _matches()
    curated = tmp_path / "curated"
    curated.mkdir()
    summary = pd.DataFrame([{"team": FOCUS_TEAM, "exp_position": 2.5, "exp_points": 68.0, "current_points": 3,
                             "p_Champion": 0.2, "p_Top 4 (Champions League)": 0.9}])
    position.record_run(curated, pd.Timestamp("2026-08-28T12:00Z"), m, summary, SEASON)
    position.record_run(curated, pd.Timestamp("2026-09-30T00:00Z"), m, summary, SEASON)
    svg_path = tmp_path / "chart.svg"
    assert position.write_chart(curated, svg_path, m, SEASON, pd.Timestamp("2026-09-30T00:00Z")) == svg_path
    root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
    ns = {"s": "http://www.w3.org/2000/svg"}
    polylines = root.findall(".//s:polyline", ns)
    assert len(polylines) == 4  # expected and real, each drawn with a halo
    real_points = polylines[2].attrib["points"].split()
    assert len(real_points) == 2  # matchdays 1 and 2 are complete
    assert root.attrib["viewBox"] == "0 0 1100 330"


def test_chart_is_skipped_without_history(tmp_path):
    assert position.write_chart(tmp_path, tmp_path / "x.svg", _matches(), SEASON, pd.Timestamp("2026-09-30T00:00Z")) is None


@pytest.mark.parametrize("day", [0, 1])
def test_record_run_on_day_zero_has_no_completed_matchday(tmp_path, day):
    summary = pd.DataFrame([{"team": FOCUS_TEAM, "exp_position": 3.5, "exp_points": 60.0, "current_points": 0,
                             "p_Champion": 0.02, "p_Top 4 (Champions League)": 0.78}])
    m = _matches()
    as_of = pd.Timestamp("2026-08-20T00:00Z") if day == 0 else pd.Timestamp("2026-09-30T00:00Z")
    h = position.record_run(tmp_path, as_of, m, summary, SEASON)
    assert h.iloc[-1].matchday_complete == (0 if day == 0 else 2)
