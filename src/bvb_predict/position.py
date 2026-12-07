"""BVB's Bundesliga position by matchday: the real table and the model's expected finish.

Every pipeline run appends one row to ``bundesliga_expectation.csv``: the model's expected final
position and points as they stood after the matchdays complete at that run time. The chart
(``docs/images/bvb-matchday-position.svg``) joins that history with the real table computed from the
finished results, so it refreshes after every run. Results are read at kickoff plus
``RESULT_DELAY_HOURS``, the same rule the rest of the pipeline uses.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .config import FOCUS_TEAM, RESULT_DELAY_HOURS

HISTORY = "bundesliga_expectation.csv"
HISTORY_COLUMNS = ["as_of", "matchday_complete", "exp_position", "exp_points", "points", "p_title", "p_top4"]
LEAGUE = "BL1"

BLACK, YELLOW, WHITE = "#111111", "#F2C200", "#ffffff"
GRASS_A, GRASS_B = "#3f8f3f", "#368636"
W, H = 1100, 330
L, R, T, B = 90, 60, 34, 58


def _league(matches: pd.DataFrame, season: int) -> pd.DataFrame:
    m = matches[(matches.competition == LEAGUE) & (matches.season == season)].copy()
    m["matchday"] = m["round"].astype(str).str.extract(r"^(\d+)\.")[0]
    m = m.dropna(subset=["matchday"])
    m["matchday"] = m["matchday"].astype(int)
    m["kickoff_utc"] = pd.to_datetime(m["kickoff_utc"], utc=True)
    m["done_at"] = m["kickoff_utc"] + pd.Timedelta(hours=RESULT_DELAY_HOURS)
    m["finished"] = m["finished"].astype(bool)
    return m


def complete_matchdays(matches: pd.DataFrame, season: int, as_of: pd.Timestamp) -> list[int]:
    """Matchdays whose every match had finished and been read by ``as_of``."""
    m = _league(matches, season)
    days = []
    for day, games in m.groupby("matchday"):
        if games.finished.all() and (games.done_at <= as_of).all():
            days.append(int(day))
    return sorted(days)


def _table(played: pd.DataFrame, teams: list[str]) -> pd.DataFrame:
    rows = {t: {"pts": 0, "gf": 0, "ga": 0} for t in teams}
    for _, g in played.iterrows():
        h, a = int(g.home_goals), int(g.away_goals)
        rows[g.home_team]["gf"] += h
        rows[g.home_team]["ga"] += a
        rows[g.away_team]["gf"] += a
        rows[g.away_team]["ga"] += h
        if h > a:
            rows[g.home_team]["pts"] += 3
        elif h < a:
            rows[g.away_team]["pts"] += 3
        else:
            rows[g.home_team]["pts"] += 1
            rows[g.away_team]["pts"] += 1
    t = pd.DataFrame(rows).T
    t["gd"] = t.gf - t.ga
    t = t.sort_values(["pts", "gd", "gf"], ascending=False)
    t["position"] = range(1, len(t) + 1)
    return t


def real_positions(matches: pd.DataFrame, season: int, as_of: pd.Timestamp) -> pd.DataFrame:
    """BVB's place in the table after each complete matchday."""
    m = _league(matches, season)
    teams = sorted(set(m.home_team) | set(m.away_team))
    rows = []
    for day in complete_matchdays(matches, season, as_of):
        t = _table(m[(m.matchday <= day) & m.finished], teams)
        rows.append({"matchday": day, "real_position": int(t.loc[FOCUS_TEAM, "position"]),
                     "real_points": int(t.loc[FOCUS_TEAM, "pts"])})
    return pd.DataFrame(rows, columns=["matchday", "real_position", "real_points"])


def record_run(curated: Path, as_of: pd.Timestamp, matches: pd.DataFrame, summary: pd.DataFrame,
               season: int) -> pd.DataFrame:
    """Append this run's expectation to the history (one row per run time)."""
    row = summary[summary.team == FOCUS_TEAM].iloc[0]
    days = complete_matchdays(matches, season, as_of)
    new = pd.DataFrame([{
        "as_of": pd.Timestamp(as_of).isoformat(),
        "matchday_complete": max(days, default=0),
        "exp_position": round(float(row.exp_position), 4),
        "exp_points": round(float(row.exp_points), 2),
        "points": int(row.current_points),
        "p_title": round(float(row["p_Champion"]), 5),
        "p_top4": round(float(row["p_Top 4 (Champions League)"]), 5),
    }], columns=HISTORY_COLUMNS)
    path = curated / HISTORY
    old = pd.read_csv(path) if path.exists() else pd.DataFrame(columns=HISTORY_COLUMNS)
    history = pd.concat([old, new], ignore_index=True)
    history["as_of"] = pd.to_datetime(history["as_of"], utc=True)
    history = history.sort_values("as_of").drop_duplicates("as_of", keep="last").reset_index(drop=True)
    history["as_of"] = history["as_of"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    curated.mkdir(parents=True, exist_ok=True)
    history.to_csv(path, index=False)
    return history


def expected_by_matchday(history: pd.DataFrame) -> pd.DataFrame:
    """The expectation to show for each matchday: the latest run made once that matchday was complete."""
    h = history.sort_values("as_of")
    last = h.groupby("matchday_complete", as_index=False).last()
    return last.rename(columns={"matchday_complete": "matchday", "exp_position": "expected_position",
                                "exp_points": "expected_points"})[["matchday", "expected_position", "expected_points"]]


def _svg(real: pd.DataFrame, expected: pd.DataFrame, total: int, final: float, played: int) -> str:
    step = (W - L - R) / (total - 1)
    def X(md: float) -> float: return L + (W - L - R) * (md - 1) / (total - 1)
    def Y(p: float) -> float: return T + (H - T - B) * (p - 1.0) / 4.0

    def poly(pts: list[tuple[float, float]]) -> str:
        return " ".join(f"{X(m):.1f},{Y(p):.1f}" for m, p in pts)

    exp_pts = list(zip(expected.matchday, expected.expected_position))
    real_pts = list(zip(real.matchday, real.real_position))
    last_exp = float(exp_pts[-1][1]) if exp_pts else final
    stripes = "".join(
        f'<rect x="{X(md)-step/2:.1f}" y="{T}" width="{step:.1f}" height="{H-T-B}" fill="{GRASS_A if md % 2 else GRASS_B}"/>'
        for md in range(1, total + 1))
    grid = "".join(
        f'<line x1="{L}" x2="{W-R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="{WHITE}" stroke-opacity="0.35"/>'
        f'<text x="{L-14}" y="{Y(v)+5:.1f}" text-anchor="end" font-size="14" fill="{WHITE}">{v}</text>'
        for v in range(1, 6))
    ticks = "".join(
        f'<line x1="{X(md):.1f}" x2="{X(md):.1f}" y1="{H-B}" y2="{H-B+4}" stroke="{WHITE}" stroke-opacity="0.8"/>'
        + (f'<text x="{X(md):.1f}" y="{H-B+16}" text-anchor="middle" font-size="13" fill="{WHITE}">{md}</text>'
           if md % 2 == 0 or md in (1, total) else "")
        for md in range(1, total + 1))
    future = (f'<rect x="{X(played)+step/2:.1f}" y="{T}" width="{X(total)-X(played)+step/2:.1f}" height="{H-T-B}" '
              f'fill="#000000" fill-opacity="0.22"/>'
              f'<text x="{(X(played)+X(total))/2+step/4:.1f}" y="{T+20}" text-anchor="middle" font-size="13" '
              f'fill="{WHITE}" fill-opacity="0.85">still to play</text>')
    fx, fy = X(total), Y(final)
    start = (X(played), Y(last_exp))
    final_marker = (
        f'<line x1="{start[0]:.1f}" x2="{fx:.1f}" y1="{start[1]:.1f}" y2="{fy:.1f}" stroke="{WHITE}" '
        f'stroke-width="6" stroke-opacity="0.5"/>'
        f'<line x1="{start[0]:.1f}" x2="{fx:.1f}" y1="{start[1]:.1f}" y2="{fy:.1f}" stroke="{YELLOW}" '
        f'stroke-width="3" stroke-dasharray="7 6"/>'
        f'<circle cx="{fx:.1f}" cy="{fy:.1f}" r="7" fill="{BLACK}" stroke="{YELLOW}" stroke-width="4"/>')
    exp_dots = "".join(
        f'<circle cx="{X(m):.1f}" cy="{Y(p):.1f}" r="4.5" fill="{YELLOW}" stroke="{BLACK}" stroke-width="1"/>'
        for m, p in exp_pts)
    real_dots = "".join(
        f'<circle cx="{X(m):.1f}" cy="{Y(p):.1f}" r="5" fill="{BLACK}" stroke="{WHITE}" stroke-width="1.5"/>'
        for m, p in real_pts)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Helvetica, Arial, sans-serif">
<defs><clipPath id="pitch"><rect x="{L}" y="{T}" width="{W-R-L}" height="{H-T-B}"/></clipPath></defs>
<rect width="{W}" height="{H}" rx="22" ry="22" fill="{GRASS_B}"/>
<rect x="10" y="10" width="{W-20}" height="{H-20}" rx="14" ry="14" fill="none" stroke="{WHITE}" stroke-width="2.5" stroke-opacity="0.9"/>
<g clip-path="url(#pitch)">{stripes}{future}</g>
{grid}
<rect x="{L}" y="{T}" width="{W-R-L}" height="{H-T-B}" fill="none" stroke="{WHITE}" stroke-width="2" stroke-opacity="0.85"/>
<text x="{L-56}" y="{(T+H-B)/2:.1f}" transform="rotate(-90 {L-56} {(T+H-B)/2:.1f})" text-anchor="middle" font-size="14" fill="{WHITE}">league position</text>
<text x="{(L+W-R)/2:.1f}" y="{H-20}" text-anchor="middle" font-size="14" fill="{WHITE}">matchday</text>
{ticks}
<polyline points="{poly(exp_pts)}" fill="none" stroke="{WHITE}" stroke-width="6" stroke-opacity="0.5" stroke-linejoin="round"/>
<polyline points="{poly(exp_pts)}" fill="none" stroke="{YELLOW}" stroke-width="3" stroke-dasharray="7 5"/>
<polyline points="{poly(real_pts)}" fill="none" stroke="{WHITE}" stroke-width="6" stroke-opacity="0.5" stroke-linejoin="round"/>
<polyline points="{poly(real_pts)}" fill="none" stroke="{BLACK}" stroke-width="3" stroke-linejoin="round"/>
{exp_dots}{real_dots}{final_marker}
</svg>
'''


def write_chart(curated: Path, svg_path: Path, matches: pd.DataFrame, season: int, as_of: pd.Timestamp) -> Path | None:
    """Render the Bundesliga position chart from the real table and the expectation history."""
    path = curated / HISTORY
    if not path.exists():
        return None
    history = pd.read_csv(path)
    real = real_positions(matches, season, as_of)
    expected = expected_by_matchday(history)
    expected = expected[expected.matchday >= 1]  # the chart starts at matchday 1
    total = int(_league(matches, season).matchday.max())
    played = int(real.matchday.max()) if not real.empty else 0
    final = float(history.sort_values("as_of").exp_position.iloc[-1])
    svg_path.parent.mkdir(parents=True, exist_ok=True)
    svg_path.write_text(_svg(real, expected, total, final, played), encoding="utf-8")
    return svg_path
