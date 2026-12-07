"""Scoreboard-style SVG card for BVB's next match, embedded in the README.

The card is rebuilt from the published output ports (``predictions.csv`` and
``player_forecasts.csv``) on every pipeline run, so the README image never goes stale.
"""

from __future__ import annotations

import re
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

import pandas as pd

from .config import COMPETITION_NAMES, CURATED_DIR, FOCUS_TEAM, ROOT
from .teams import short

CARD_PATH = ROOT / "docs" / "images" / "next-game.svg"
BERLIN = ZoneInfo("Europe/Berlin")

# Palette shared with the app (common.py): BVB yellow and the win/draw/loss colours.
YELLOW, INK, MUTED, PANEL, CARD = "#FDE100", "#111418", "#9AA4B2", "#2A3038", "#161B22"
WIN, DRAW, LOSS = "#0AAC23", "#9C9C9C", "#DC3C3D"
FONT = "-apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"

_ROUNDS = {"1. Runde": "Round 1", "2. Runde": "Round 2", "Achtelfinale": "Round of 16",
           "Viertelfinale": "Quarter-final", "Halbfinale": "Semi-final", "Finale": "Final"}


def round_label(raw: str) -> str:
    raw = str(raw or "").strip()
    m = re.match(r"(\d+)\.\s*Spieltag", raw)
    if m:
        return f"Matchday {m.group(1)}"
    return _ROUNDS.get(raw, raw)


def _text(x, y, s, size, fill, weight="normal", anchor="middle", spacing=0.0) -> str:
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size:.1f}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}" letter-spacing="{spacing}">{escape(s)}</text>')


def _name_size(name: str, width: float, base: float = 30.0) -> float:
    """Shrink long names so they fit their block (bold caps are ~0.68 em wide)."""
    return min(base, 0.9 * width / max(1, 0.68 * len(name)))


def next_game_svg(match: pd.Series, scorer: pd.Series | None, as_of: pd.Timestamp | None) -> str:
    home, away = short(match.home_team), short(match.away_team)
    bvb_home = match.home_team == FOCUS_TEAM
    kickoff = pd.Timestamp(match.kickoff_utc).tz_convert(BERLIN)
    comp = COMPETITION_NAMES.get(match.competition, match.competition)
    header_left = f"{comp} · {round_label(match['round'])}".upper()
    header_right = f"{kickoff:%a %-d %b %Y · %H:%M} {kickoff.tzname()}".upper()

    from .tips import tip

    th, ta, p_score = tip(float(match.lam_home), float(match.lam_away), float(match.rho),
                          float(match.p_home), float(match.p_draw), float(match.p_away))
    score = f"{th}:{ta}"
    p = {"home": float(match.p_home), "draw": float(match.p_draw), "away": float(match.p_away)}

    w, h = 800, 222
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
           f'aria-label="{escape(f"Next game: {home} v {away}", {chr(34): "&quot;"})}">',
           f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="14" fill="{CARD}" stroke="#30363D"/>',
           _text(24, 34, header_left, 12.5, MUTED, "600", "start", 1.2),
           _text(w - 24, 34, header_right, 12.5, MUTED, "600", "end", 1.2)]

    # Team blocks and the tip (most likely score of the most likely outcome) in between.
    block_w, block_y, block_h = 280, 50, 66
    for x, name, is_bvb, tag in ((24, home, bvb_home, "HOME"), (w - 24 - block_w, away, not bvb_home, "AWAY")):
        fill, ink = (YELLOW, INK) if is_bvb else (PANEL, "#FFFFFF")
        out.append(f'<rect x="{x}" y="{block_y}" width="{block_w}" height="{block_h}" rx="8" fill="{fill}"/>')
        out.append(_text(x + block_w / 2, block_y + 40, name.upper(), _name_size(name, block_w), ink, "800",
                         spacing=0.5))
        out.append(_text(x + block_w / 2, block_y + 58, tag, 9.5, ink if is_bvb else MUTED, "700", spacing=1.5))
    cx = w / 2
    out.append(_text(cx, block_y + 42, score.replace(":", " : "), 38, "#FFFFFF", "800"))
    out.append(_text(cx, block_y + 62, f"model tip · {p_score:.1%}", 11, MUTED))

    # Win / draw / loss strip (home perspective, left to right).
    bar_x, bar_y, bar_w, bar_h, gap = 24, 134, w - 48, 30, 3
    segs = [(f"{home} {p['home']:.0%}", p["home"], WIN if bvb_home else LOSS),
            (f"Draw {p['draw']:.0%}", p["draw"], DRAW),
            (f"{away} {p['away']:.0%}", p["away"], LOSS if bvb_home else WIN)]
    usable, x = bar_w - gap * (len(segs) - 1), bar_x
    out.append(f'<clipPath id="bar"><rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="6"/></clipPath>')
    out.append('<g clip-path="url(#bar)">')
    labels = []
    for label, prob, color in segs:
        seg_w = usable * prob / sum(s[1] for s in segs)
        out.append(f'<rect x="{x:.1f}" y="{bar_y}" width="{seg_w:.1f}" height="{bar_h}" fill="{color}"/>')
        if seg_w >= 7.5 * len(label):
            labels.append(_text(x + seg_w / 2, bar_y + 20, label, 13, INK if color == DRAW else "#FFFFFF", "700"))
        x += seg_w + gap
    out.append("</g>")
    out.extend(labels)

    # Footer: expected goals, likely scorer, absences and the as-of stamp.
    parts = [f"Expected goals {match.exp_home_goals:.2f} : {match.exp_away_goals:.2f}"]
    if scorer is not None:
        parts.append(f"likely BVB scorer {scorer.player} {scorer.p_score:.0%}")
    side = "home" if bvb_home else "away"
    absent = str(match.get(f"absences_{side}") or "")
    n_out = len([a for a in absent.split(";") if a.strip()]) if absent and absent != "nan" else 0
    if n_out:
        parts.append(f"{n_out} BVB absences applied")
    out.append(_text(24, 196, " · ".join(parts), 12, "#C9D1D9", anchor="start"))
    if as_of is not None:
        out.append(_text(w - 24, 196, f"data as of {pd.Timestamp(as_of).tz_convert('UTC'):%-d %b %Y, %H:%M} UTC", 12,
                         MUTED, anchor="end"))
    out.append("</svg>")
    return "\n".join(out) + "\n"


def write_next_game_card(curated: Path = CURATED_DIR, path: Path = CARD_PATH,
                         as_of: pd.Timestamp | None = None) -> Path | None:
    """Write the card for BVB's next open fixture; returns None when there is none."""
    preds = pd.read_csv(curated / "predictions.csv")
    preds["kickoff_utc"] = pd.to_datetime(preds["kickoff_utc"], utc=True)
    bvb = preds[(preds.home_team == FOCUS_TEAM) | (preds.away_team == FOCUS_TEAM)].sort_values("kickoff_utc")
    if bvb.empty:
        return None
    match = bvb.iloc[0]
    scorer = None
    pf_path = curated / "player_forecasts.csv"
    if pf_path.exists():
        pf = pd.read_csv(pf_path)
        pf = pf[(pf.match_id == match.match_id) & (pf.team == FOCUS_TEAM) & ~pf.absent.astype(bool)]
        if len(pf):
            scorer = pf.sort_values("p_score", ascending=False).iloc[0]
    if as_of is None:
        manifest = curated / "run_manifest.json"
        if manifest.exists():
            as_of = pd.Timestamp(pd.read_json(manifest, typ="series")["as_of"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(next_game_svg(match, scorer, as_of), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------------
# Season outlook cards (README "Expected outcome")
# ---------------------------------------------------------------------------------
OUTLOOK_DIR = ROOT / "docs" / "images"
TRACK, MID_GREY, DARK_GREY = "#2A3038", "#8B949E", "#4B5563"
CW, CH = 400, 250  # card size


def ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _pct(p: float) -> str:
    """Whole percent, one decimal below 10% (but never '0%' for a non-zero chance)."""
    if p >= 0.995 and p < 1:
        return ">99%"
    if p < 0.1 and p > 0:
        return f"{p:.1%}"
    return f"{p:.0%}"


def _card(title: str, right: str, body: list[str], accent: str = YELLOW, right_fill: str = MUTED) -> str:
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{CW}" height="{CH}" viewBox="0 0 {CW} {CH}" role="img" '
        f'aria-label="{escape(title.title())} outlook">',
        f'<rect x="0.5" y="0.5" width="{CW - 1}" height="{CH - 1}" rx="14" fill="{CARD}" stroke="#30363D"/>',
        f'<rect x="20" y="19" width="4" height="15" rx="2" fill="{accent}"/>',
        _text(32, 31, title.upper(), 12, "#FFFFFF", "700", "start", 1.2),
        _text(CW - 20, 31, right.upper(), 11, right_fill, "600", "end", 1.0),
        *body, "</svg>"]) + "\n"


def _stat(x: float, value: str, label: str, fill: str = "#FFFFFF", size: float = 32) -> list[str]:
    return [_text(x, 80, value, size, fill, "800", "start"), _text(x, 100, label, 11, MUTED, anchor="start")]


def _histogram(probs: list[float], colors: list[str], ticks: list[int], y0: float = 138, height: float = 66) -> list[str]:
    n, x0, width = len(probs), 20, CW - 40
    step = width / n
    gap = 2 if n <= 20 else 1.2
    top = max(probs) or 1
    out = [f'<line x1="{x0}" y1="{y0 + height + 0.5}" x2="{x0 + width}" y2="{y0 + height + 0.5}" stroke="{TRACK}"/>']
    for i, (p, c) in enumerate(zip(probs, colors)):
        h = max(height * p / top, 1.5 if p > 0 else 0)
        out.append(f'<rect x="{x0 + i * step + gap / 2:.1f}" y="{y0 + height - h:.1f}" width="{step - gap:.1f}" '
                   f'height="{h:.1f}" rx="{min(2.5, (step - gap) / 2):.1f}" fill="{c}"/>')
    for t in ticks:
        out.append(_text(x0 + (t - 0.5) * step, y0 + height + 15, str(t), 10, MUTED))
    return out


def _legend(items: list[tuple[str, str]], y: float = 238) -> list[str]:
    out, x = [], 20
    for label, color in items:
        out.append(f'<rect x="{x}" y="{y - 8}" width="9" height="9" rx="2" fill="{color}"/>')
        out.append(_text(x + 14, y, label, 10.5, MUTED, anchor="start"))
        x += 30 + 5.4 * len(label)
    return out


def bundesliga_card(sim: pd.DataFrame, bvb: pd.DataFrame) -> str:
    row = sim.set_index("team").loc[FOCUS_TEAM]
    table = sim.sort_values(["current_points", "current_goal_diff"], ascending=False).reset_index(drop=True)
    now = int(table.index[table.team == FOCUS_TEAM][0]) + 1
    played = int(((bvb.competition == "BL1") & bvb.finished.astype(bool)).sum())
    n = len(sim)
    probs = [float(row[f"pos_{k}"]) for k in range(1, n + 1)]
    mode = probs.index(max(probs)) + 1
    body = [*_stat(20, ordinal(round(row.exp_position)), "expected position"),
            *_stat(150, f"{row.exp_points:.0f}", f"expected points ({row.points_p10:.0f}–{row.points_p90:.0f})"),
            *_stat(290, _pct(row["p_Top 4 (Champions League)"]), "top 4", YELLOW),
            _text(20, 124, f"Title {_pct(row.p_Champion)} · most likely finish {ordinal(mode)} ({_pct(max(probs))})",
                  11.5, "#C9D1D9", anchor="start"),
            *_histogram(probs, [YELLOW if k <= 4 else DARK_GREY for k in range(1, n + 1)], [1, 4, 8, 12, 16, 18]),
            *_legend([("final position: top 4", YELLOW), ("5th–18th", DARK_GREY)])]
    right = f"now {ordinal(now)} · {int(row.current_points)} pts · {played} played" if played else "before matchday 1"
    return _card("Bundesliga", right, body)


def ucl_league_card(sim: pd.DataFrame, bvb: pd.DataFrame) -> str:
    row = sim.set_index("team").loc[FOCUS_TEAM]
    played = int(((bvb.competition == "UCL") & bvb.finished.astype(bool)
                  & bvb["round"].astype(str).str.contains("Spieltag")).sum())
    n = len(sim)
    probs = [float(row[f"pos_{k}"]) for k in range(1, n + 1)]
    colors = [YELLOW if k <= 8 else MID_GREY if k <= 24 else LOSS for k in range(1, n + 1)]
    body = [*_stat(20, ordinal(round(row.exp_position)), "expected position"),
            *_stat(150, f"{row.exp_points:.0f}", f"expected points ({row.points_p10:.0f}–{row.points_p90:.0f})"),
            *_stat(290, _pct(row["p_Top 8 (direct to round of 16)"]), "top 8", YELLOW),
            _text(20, 124, f"Now {int(row.current_points)} pts · play-offs {_pct(row['p_Play-offs (9-24)'])} · out "
                           f"{_pct(row['p_Eliminated (25-36)'])}", 11.5, "#C9D1D9", anchor="start"),
            *_histogram(probs, colors, [1, 8, 24, 36]),
            *_legend([("top 8", YELLOW), ("play-offs 9–24", MID_GREY), ("out 25–36", LOSS)])]
    return _card("Champions League", f"league phase · {played}/8", body,
                 accent="#1F4E9C")


def ucl_knockout_card(ko: pd.DataFrame) -> str:
    from .simulation import UCL_STAGE_COLUMNS, UCL_STAGES

    row = ko.set_index("team").loc[FOCUS_TEAM]
    exit_stage = row.most_likely_exit
    body = [_text(20, 80, exit_stage, 30, "#FFFFFF", "800", "start"),
            _text(20, 100, f"most likely exit ({_pct(row[f'exit_{exit_stage}'])}) · median stage "
                           f"{row.median_stage.lower()}", 11, MUTED, anchor="start")]
    body.append(_text(20, 124, "CHANCE TO REACH EACH STAGE", 10, MUTED, "700", "start", 1.2))
    labels = ["Knockout phase", *UCL_STAGES[2:]]
    x_bar, w_bar, y, step = 132, 200, 134, 18.5
    for label, col in zip(labels, UCL_STAGE_COLUMNS):
        p = float(row[col])
        body += [_text(20, y + 10, label, 11.5, "#C9D1D9", anchor="start"),
                 f'<rect x="{x_bar}" y="{y}" width="{w_bar}" height="13" rx="4" fill="{TRACK}"/>',
                 f'<rect x="{x_bar}" y="{y}" width="{max(w_bar * p, 2):.1f}" height="13" rx="4" fill="{YELLOW}"/>',
                 _text(CW - 20, y + 11, _pct(p), 12, "#FFFFFF", "700", "end")]
        y += step
    return _card("Champions League", "knockout rounds", body, accent="#1F4E9C")


def cup_lost(r) -> bool:
    """True if BVB went out in this knockout tie (after 90 minutes, extra time or penalties)."""
    if pd.notna(r.pens_for):
        return r.pens_for < r.pens_against
    if pd.notna(r.aet_for):
        return r.aet_for < r.aet_against
    return r.result == "L"


def dfb_card(bvb: pd.DataFrame) -> str:
    cup = bvb[bvb.competition == "DFB"].sort_values("kickoff_utc")
    done = cup[cup.finished.astype(bool)]
    out_now = bool(len(done)) and cup_lost(done.iloc[-1])
    body: list[str] = []
    if out_now:
        last = done.iloc[-1]
        when = pd.Timestamp(last.kickoff_utc).tz_convert(BERLIN)
        body += [_text(20, 80, "OUT", 32, LOSS, "800", "start"),
                 _text(20, 100, f"{round_label(last['round'])} · {when:%a %-d %b %Y}", 11, MUTED, anchor="start")]
        right, right_fill = "eliminated", LOSS
    elif len(cup) and done.empty:
        nxt = cup.iloc[0]
        when = pd.Timestamp(nxt.kickoff_utc).tz_convert(BERLIN)
        body += [_text(20, 80, round_label(nxt["round"]).upper(), 32, "#FFFFFF", "800", "start"),
                 _text(20, 100, f"first match: v {short(nxt.opponent)} · {when:%a %-d %b}", 11, MUTED,
                       anchor="start")]
        right, right_fill = "in the draw", WIN
    elif len(cup) > len(done):
        nxt = cup[~cup.finished.astype(bool)].iloc[0]
        body += [_text(20, 80, "STILL IN", 32, WIN, "800", "start"),
                 _text(20, 100, f"next: {round_label(nxt['round'])} v {short(nxt.opponent)}", 11, MUTED,
                       anchor="start")]
        right, right_fill = "in the draw", WIN
    elif len(done):
        body += [_text(20, 80, "STILL IN", 32, WIN, "800", "start"),
                 _text(20, 100, "next round not drawn yet", 11, MUTED, anchor="start")]
        right, right_fill = "awaiting the draw", WIN
    else:
        body += [_text(20, 80, "–", 32, "#FFFFFF", "800", "start")]
        right, right_fill = "no matches yet", MUTED
    y = 128
    if len(done):
        body.append(_text(20, y, "CUP RUN", 10, MUTED, "700", "start", 1.2))
    for r in done.itertuples(index=False):
        y += 24
        home, away = ("BVB", short(r.opponent)) if r.venue == "H" else (short(r.opponent), "BVB")
        gh, ga = (r.goals_for, r.goals_against) if r.venue == "H" else (r.goals_against, r.goals_for)
        extra = ""
        if pd.notna(r.pens_for):
            extra = f" ({int(r.pens_for)}:{int(r.pens_against)} pens)"
        elif pd.notna(r.aet_for):
            extra = " (aet)"
        res = "L" if cup_lost(r) else "W"
        color = {"W": WIN, "L": LOSS}[res]
        body += [f'<rect x="20" y="{y - 13}" width="18" height="18" rx="4" fill="{color}"/>',
                 _text(29, y, res, 11, "#FFFFFF", "800"),
                 _text(48, y, round_label(r.round), 11.5, MUTED, anchor="start"),
                 _text(150, y, f"{home} {int(gh)}:{int(ga)} {away}{extra}", 12, "#FFFFFF", "600", "start")]
    return _card("DFB-Pokal", right, body, accent=LOSS if out_now else WIN, right_fill=right_fill)


def write_outlook_cards(curated: Path = CURATED_DIR, outdir: Path = OUTLOOK_DIR) -> list[Path]:
    """Write the four season-outlook cards; skips a card whose dataset is missing."""
    def read(name):
        path = curated / f"{name}.csv"
        return pd.read_csv(path) if path.exists() else None

    bvb = read("bvb_matches")
    if bvb is not None:
        bvb["kickoff_utc"] = pd.to_datetime(bvb["kickoff_utc"], utc=True)
    sim_bl, sim_ucl, ko = read("sim_bundesliga"), read("sim_ucl"), read("sim_ucl_knockout")
    cards = {
        "outlook-bundesliga.svg": (lambda: bundesliga_card(sim_bl, bvb)) if sim_bl is not None and bvb is not None else None,
        "outlook-ucl-league.svg": (lambda: ucl_league_card(sim_ucl, bvb)) if sim_ucl is not None and bvb is not None else None,
        "outlook-ucl-knockout.svg": (lambda: ucl_knockout_card(ko)) if ko is not None else None,
        "outlook-dfb.svg": (lambda: dfb_card(bvb)) if bvb is not None else None,
    }
    outdir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, make in cards.items():
        if make is None:
            continue
        path = outdir / name
        path.write_text(make(), encoding="utf-8")
        written.append(path)
    return written
