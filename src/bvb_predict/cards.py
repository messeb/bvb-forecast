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
from .models.poisson import score_matrix, top_scores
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

    mat = score_matrix(float(match.lam_home), float(match.lam_away), float(match.rho))
    (score, p_score), = top_scores(mat, 1)
    p = {"home": float(match.p_home), "draw": float(match.p_draw), "away": float(match.p_away)}

    w, h = 800, 222
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
           f'aria-label="{escape(f"Next game: {home} v {away}", {chr(34): "&quot;"})}">',
           f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="14" fill="{CARD}" stroke="#30363D"/>',
           _text(24, 34, header_left, 12.5, MUTED, "600", "start", 1.2),
           _text(w - 24, 34, header_right, 12.5, MUTED, "600", "end", 1.2)]

    # Team blocks and the most likely score in between.
    block_w, block_y, block_h = 280, 50, 66
    for x, name, is_bvb, tag in ((24, home, bvb_home, "HOME"), (w - 24 - block_w, away, not bvb_home, "AWAY")):
        fill, ink = (YELLOW, INK) if is_bvb else (PANEL, "#FFFFFF")
        out.append(f'<rect x="{x}" y="{block_y}" width="{block_w}" height="{block_h}" rx="8" fill="{fill}"/>')
        out.append(_text(x + block_w / 2, block_y + 40, name.upper(), _name_size(name, block_w), ink, "800",
                         spacing=0.5))
        out.append(_text(x + block_w / 2, block_y + 58, tag, 9.5, ink if is_bvb else MUTED, "700", spacing=1.5))
    cx = w / 2
    out.append(_text(cx, block_y + 42, score.replace(":", " : "), 38, "#FFFFFF", "800"))
    out.append(_text(cx, block_y + 62, f"most likely score · {p_score:.1%}", 11, MUTED))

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
