"""Gameday one-pager: an A4 PDF with the forecast for BVB's next match.

Built from the published data only (``data/curated``), so it works for the live product and for any
replay snapshot. The page is written as HTML and printed to PDF with headless Chrome (Playwright).

``bvb-predict gameday`` writes ``dist/<slug>.pdf`` and ``dist/<slug>.md`` (release notes). With
``--if-matchday`` it does nothing unless the match is on the as-of date (Berlin time); the daily
workflow uses that to publish one GitHub release per match day.
"""
from __future__ import annotations

import html
import json
import os
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

from .cards import BERLIN, DRAW, INK, LOSS, WIN, YELLOW, cup_lost, ordinal, round_label
from .config import COMPETITION_NAMES, CURATED_DIR, FOCUS_TEAM, ROOT
from .teams import short
from .tips import forecast_matrix, kicktipp_points, tip

DIST = ROOT / "dist"
GRID = 5  # score grid 0..4 goals each


def _read(curated: Path, name: str) -> pd.DataFrame | None:
    path = curated / f"{name}.csv"
    if not path.exists():
        return None
    df = pd.read_csv(path, low_memory=False)
    if "kickoff_utc" in df:
        df["kickoff_utc"] = pd.to_datetime(df["kickoff_utc"], utc=True, format="ISO8601")
    return df


def _surname(entry: str) -> str:
    name = entry.split("(")[0].strip()
    return name.split(". ", 1)[-1] if ". " in name else name


def _absences(text) -> list[dict]:
    out = []
    for part in str(text if isinstance(text, str) else "").split(";"):
        part = part.strip()
        if part:
            reason = part[part.find("(") + 1:part.rfind(")")] if "(" in part else ""
            out.append({"player": _surname(part), "reason": reason})
    return out


# ------------------------------------------------------------------------------------- context
def gameday_context(curated: Path = CURATED_DIR, tips_path: Path | None = None) -> dict | None:
    """Everything the page shows, as plain values. None if BVB has no open fixture."""
    manifest = json.loads((curated / "run_manifest.json").read_text())
    as_of = pd.Timestamp(manifest["as_of"])
    as_of = as_of.tz_localize("UTC") if as_of.tzinfo is None else as_of.tz_convert("UTC")
    preds = _read(curated, "predictions")
    if preds is None:
        return None
    bvb = preds[((preds.home_team == FOCUS_TEAM) | (preds.away_team == FOCUS_TEAM)) & (preds.kickoff_utc > as_of)]
    if bvb.empty:
        return None
    m = bvb.sort_values("kickoff_utc").iloc[0]
    home = m.home_team == FOCUS_TEAM
    side, other = ("home", "away") if home else ("away", "home")
    opponent = m.away_team if home else m.home_team
    kickoff = m.kickoff_utc.tz_convert(BERLIN)

    th, ta, p_tip, ev = tip(float(m.lam_home), float(m.lam_away), float(m.rho),
                            float(m.p_home), float(m.p_draw), float(m.p_away))
    mat = forecast_matrix(float(m.lam_home), float(m.lam_away), float(m.rho),
                          float(m.p_home), float(m.p_draw), float(m.p_away))

    ctx: dict = {
        "as_of": as_of, "kickoff": kickoff, "match_id": m.match_id, "bvb_home": bool(home),
        "home": short(m.home_team), "away": short(m.away_team), "opponent": short(opponent),
        "competition": COMPETITION_NAMES.get(m.competition, m.competition), "round": round_label(str(m["round"])),
        "p_win": float(m[f"p_{side}"]), "p_draw": float(m.p_draw), "p_loss": float(m[f"p_{other}"]),
        "p_win_before": float(m.get(f"p_{side}_no_absences", m[f"p_{side}"])),
        "xg_home": float(m.exp_home_goals), "xg_away": float(m.exp_away_goals),
        "tip": (th, ta), "p_tip": p_tip, "exp_points": ev,
        "grid": mat[:GRID, :GRID],
        "markets": {"Over 2.5 goals": m.get("p_over_2_5"), "Both teams score": m.get("p_btts"),
                    "BVB clean sheet": m.get(f"p_{side}_clean_sheet")},
        "absences": {"BVB": _absences(m.get(f"absences_{side}")),
                     short(opponent): _absences(m.get(f"absences_{other}"))},
        "absence_effect": float(m.get(f"absence_factor_{side}", 1.0) or 1.0) - 1.0,
    }

    pf = _read(curated, "player_forecasts")
    ctx["scorers"] = {}
    for team, label in ((FOCUS_TEAM, "BVB"), (opponent, short(opponent))):
        rows = pf[(pf.match_id == m.match_id) & (pf.team == team) & ~pf.absent.astype(bool)] if pf is not None else []
        top = rows.sort_values("p_score", ascending=False).head(3) if len(rows) else []
        ctx["scorers"][label] = [(_surname(r.player), float(r.p_score)) for r in top.itertuples()] if len(top) else []

    bm = _read(curated, "bvb_matches")
    done = bm[bm.finished.astype(bool) & (bm.kickoff_utc < m.kickoff_utc)].sort_values("kickoff_utc") if bm is not None else None
    ctx["form"] = []
    if done is not None:
        for r in done.tail(5).itertuples():
            gf, ga = int(r.goals_for), int(r.goals_against)
            res = "W" if gf > ga else "L" if gf < ga else "D"
            if pd.notna(getattr(r, "pens_for", np.nan)):
                res = "W" if r.pens_for > r.pens_against else "L"
            ctx["form"].append({"res": res, "opp": short(r.opponent), "score": f"{gf}:{ga}",
                                "venue": r.venue, "date": r.kickoff_utc.tz_convert(BERLIN)})

    ctx["outlook"] = _outlook(curated, bm)
    ctx["record"] = _record(done, tips_path or curated / "bvb_tips.csv")
    return ctx


def _outlook(curated: Path, bm: pd.DataFrame | None) -> list[tuple[str, str, str]]:
    out = []
    bl, ucl, ko = _read(curated, "sim_bundesliga"), _read(curated, "sim_ucl"), _read(curated, "sim_ucl_knockout")
    if bl is not None and FOCUS_TEAM in set(bl.team):
        r = bl.set_index("team").loc[FOCUS_TEAM]
        out.append(("Bundesliga", f"{ordinal(round(r.exp_position))} · {r.exp_points:.0f} pts",
                    f"top 4 {r['p_Top 4 (Champions League)']:.0%} · title {r.p_Champion:.0%}"))
    if ucl is not None and FOCUS_TEAM in set(ucl.team):
        r = ucl.set_index("team").loc[FOCUS_TEAM]
        out.append(("UCL league phase", f"{ordinal(round(r.exp_position))} · {r.exp_points:.0f} pts",
                    f"top 8 {r['p_Top 8 (direct to round of 16)']:.0%} · out {r['p_Eliminated (25-36)']:.0%}"))
    if ko is not None and FOCUS_TEAM in set(ko.team):
        r = ko.set_index("team").loc[FOCUS_TEAM]
        out.append(("UCL knockouts", f"likely exit: {str(r.most_likely_exit).lower()}",
                    f"quarter-finals {r.p_quarter_final:.0%} · title {r.p_winner:.1%}"))
    if bm is not None:
        cup = bm[bm.competition == "DFB"].sort_values("kickoff_utc")
        cup_done = cup[cup.finished.astype(bool)]
        if len(cup_done) and cup_lost(cup_done.iloc[-1]):
            last = cup_done.iloc[-1]
            out.append(("DFB-Pokal", f"out ({round_label(str(last['round'])).lower()})",
                        f"{int(last.goals_for)}:{int(last.goals_against)} v {short(last.opponent)}"))
        elif len(cup):
            out.append(("DFB-Pokal", "still in", f"{len(cup_done)} round{'s' if len(cup_done) != 1 else ''} won"))
    return out


def _record(done: pd.DataFrame | None, tips_path: Path) -> dict | None:
    """The tips' record over BVB matches played before this one."""
    if done is None or done.empty or not Path(tips_path).exists():
        return None
    led = pd.read_csv(tips_path)
    t = done.merge(led[["match_id", "tip_home", "tip_away"]], on="match_id", how="inner")
    if t.empty:
        return None
    pts = hits = exact = 0
    for r in t.itertuples():
        h, a = (r.goals_for, r.goals_against) if r.venue == "H" else (r.goals_against, r.goals_for)
        p = kicktipp_points(int(r.tip_home), int(r.tip_away), int(h), int(a))
        pts, hits, exact = pts + p, hits + (p > 0), exact + (p == 4)
    return {"n": len(t), "hits": hits, "exact": exact, "points": pts}


# ------------------------------------------------------------------------------------- page
def slug(ctx: dict) -> str:
    name = ctx["opponent"].translate(str.maketrans({"ø": "o", "Ø": "O", "æ": "ae", "ß": "ss", "ł": "l"}))
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    opp = "".join(c if c.isalnum() else "-" for c in ascii_name).strip("-")
    while "--" in opp:
        opp = opp.replace("--", "-")
    return f"gameday-{ctx['kickoff']:%Y-%m-%d}-{opp}"


def title(ctx: dict) -> str:
    return f"{ctx['home']} – {ctx['away']}"


def _pct(p) -> str:
    return "–" if p is None or pd.isna(p) else f"{p:.0%}"


def _cell_color(p: float, top: float) -> str:
    a = 0.08 + 0.85 * (p / top if top else 0)
    return f"rgba(253, 225, 0, {a:.2f})"


CSS = f"""
@page {{ size: A4; margin: 0; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; color: {INK}; font-size: 10.5pt; }}
.page {{ width: 210mm; height: 297mm; padding: 0 14mm 10mm; display: flex; flex-direction: column; }}
header {{ background: {INK}; color: #fff; margin: 0 -14mm; padding: 9mm 14mm 7mm; }}
.kicker {{ color: {YELLOW}; font-weight: 700; letter-spacing: .18em; font-size: 9pt; }}
h1 {{ font-size: 30pt; margin: 2mm 0 1mm; letter-spacing: -.01em; }}
h1 .bvb {{ color: {YELLOW}; }}
.meta {{ color: #C9CED6; font-size: 10pt; }}
h2 {{ font-size: 9pt; letter-spacing: .14em; text-transform: uppercase; margin: 0 0 2.5mm; color: #555; }}
section {{ margin-top: 5.5mm; }}
.row {{ display: flex; gap: 8mm; }}
.row > div {{ flex: 1; }}
.bar {{ display: flex; height: 11mm; border-radius: 2mm; overflow: hidden; margin: 2mm 0 1.5mm; }}
.bar div {{ display: flex; align-items: center; justify-content: center; color: #fff; font-weight: 700; font-size: 12pt; }}
.bar .d {{ color: {INK}; }}
.legend {{ display: flex; justify-content: space-between; font-size: 9pt; color: #555; }}
.big {{ display: flex; gap: 6mm; align-items: stretch; }}
.box {{ border: 0.4mm solid #E3E6EA; border-radius: 2mm; padding: 3mm 4mm; }}
.tip {{ background: {YELLOW}; border-color: {YELLOW}; text-align: center; min-width: 42mm; }}
.tip .score {{ font-size: 30pt; font-weight: 800; line-height: 1.1; }}
.small {{ font-size: 8.5pt; color: #555; }}
.xg {{ font-size: 18pt; font-weight: 700; }}
table {{ border-collapse: collapse; width: 100%; }}
td, th {{ padding: 1.2mm 1.5mm; text-align: left; font-size: 9.5pt; }}
th {{ color: #555; font-weight: 600; border-bottom: 0.3mm solid #E3E6EA; }}
.grid td {{ text-align: center; width: 13mm; height: 8mm; font-size: 9pt; border: 0.3mm solid #fff; }}
.grid th {{ text-align: center; border: none; }}
.num {{ text-align: right; }}
.form {{ display: flex; gap: 2mm; }}
.chip {{ flex: 1; border-radius: 1.5mm; padding: 2mm; text-align: center; color: #fff; font-size: 8.5pt; }}
.chip b {{ display: block; font-size: 12pt; }}
.W {{ background: {WIN}; }} .D {{ background: {DRAW}; color: {INK}; }} .L {{ background: {LOSS}; }}
.out td:first-child {{ font-weight: 600; }}
footer {{ margin-top: auto; padding-top: 4mm; border-top: 0.3mm solid #E3E6EA; font-size: 8pt; color: #666; }}
"""


def gameday_html(ctx: dict) -> str:
    e = html.escape
    home, away = e(ctx["home"]), e(ctx["away"])
    h1 = (f'<span class="bvb">{home}</span> – {away}' if ctx["bvb_home"] else f'{home} – <span class="bvb">{away}</span>')
    k = ctx["kickoff"]
    venue = "home" if ctx["bvb_home"] else "away"

    win, draw, loss = ctx["p_win"], ctx["p_draw"], ctx["p_loss"]
    bar = (f'<div class="bar"><div style="width:{win:.1%};background:{WIN}">{win:.0%}</div>'
           f'<div class="d" style="width:{draw:.1%};background:#D5D5D5">{draw:.0%}</div>'
           f'<div style="width:{loss:.1%};background:{LOSS}">{loss:.0%}</div></div>'
           f'<div class="legend"><span>BVB win</span><span>draw</span><span>BVB loss</span></div>')
    eff = ctx["absence_effect"]
    absence_note = (f"Absences lower BVB's expected goals by {abs(eff):.0%}; without them BVB win {ctx['p_win_before']:.0%}."
                    if eff < -0.005 else "No BVB absence changes the forecast.")

    g = ctx["grid"]
    top = float(g.max())
    grid_rows = "".join(
        f"<tr><th>{i}</th>" + "".join(
            f'<td style="background:{_cell_color(g[i, j], top)}">{g[i, j]:.0%}</td>' for j in range(GRID)) + "</tr>"
        for i in range(GRID))
    grid = (f'<table class="grid"><tr><th></th><th colspan="{GRID}">{away} goals →</th></tr>'
            f'<tr><th>{home} ↓</th>' + "".join(f"<th>{j}</th>" for j in range(GRID)) + "</tr>" + grid_rows + "</table>")
    markets = "".join(f"<tr><td>{e(name)}</td><td class='num'><b>{_pct(p)}</b></td></tr>" for name, p in ctx["markets"].items())

    def absent_list(rows):
        if not rows:
            return '<p class="small">None reported.</p>'
        items = ", ".join(f"<b>{e(r['player'])}</b>" + (f" <span class='small'>({e(r['reason'])})</span>"
                                                       if r["reason"] else "") for r in rows)
        return f'<p style="margin:0">{items}</p>'

    def scorer_table(rows):
        if not rows:
            return '<p class="small">No scorer data.</p>'
        return "<table>" + "".join(f"<tr><td>{e(n)}</td><td class='num'><b>{p:.0%}</b></td></tr>" for n, p in rows) + "</table>"

    teams = list(ctx["absences"])
    players = "".join(
        f"<div><h2>{e(t)}: likely scorers</h2>{scorer_table(ctx['scorers'].get(t, []))}"
        f"<h2 style='margin-top:3mm'>{e(t)}: missing</h2>{absent_list(ctx['absences'][t])}</div>"
        for t in teams)

    form = "".join(f'<div class="chip {f["res"]}"><b>{f["score"]}</b>{"v" if f["venue"] == "H" else "at"} '
                   f'{e(f["opp"])}<br>{f["date"]:%-d %b}</div>' for f in ctx["form"]) or '<p class="small">No match yet.</p>'
    outlook = "".join(f"<tr><td>{e(a)}</td><td><b>{e(b)}</b></td><td class='small'>{e(c)}</td></tr>"
                      for a, b, c in ctx["outlook"])
    rec = ctx["record"]
    record = (f"Tips so far: <b>{rec['hits']} of {rec['n']}</b> outcomes right, <b>{rec['exact']}</b> exact, "
              f"<b>{rec['points']}</b> Kicktipp points ({rec['points'] / rec['n']:.1f} per match)."
              if rec else "First tip of the season.")

    repo = f" (github.com/{e(os.environ['GITHUB_REPOSITORY'])})" if os.environ.get("GITHUB_REPOSITORY") else ""
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Gameday · {home} – {away}</title>
<style>{CSS}</style></head><body><div class="page">
<header>
  <div class="kicker">GAMEDAY · {e(ctx['competition']).upper()} · {e(ctx['round']).upper()}</div>
  <h1>{h1}</h1>
  <div class="meta">{k:%A %-d %B %Y, %H:%M} {k.tzname()} · BVB {venue}</div>
</header>

<section>
  <h2>Forecast (90 minutes)</h2>
  <div class="big">
    <div style="flex:1">{bar}<p class="small">{e(absence_note)}</p></div>
    <div class="box" style="text-align:center;min-width:36mm"><div class="small">Expected goals</div>
      <div class="xg">{ctx['xg_home']:.2f} : {ctx['xg_away']:.2f}</div><div class="small">{home} : {away}</div></div>
    <div class="box tip"><div class="small" style="color:{INK}">Model tip</div><div class="score">{ctx['tip'][0]}:{ctx['tip'][1]}</div>
      <div class="small" style="color:{INK}">{ctx['p_tip']:.0%} exact · {ctx['exp_points']:.2f} exp. points</div></div>
  </div>
</section>

<section class="row">
  <div><h2>Score chances</h2>{grid}</div>
  <div style="flex:.7"><h2>Goals</h2><table>{markets}</table>
    <p class="small" style="margin-top:4mm">The tip is the score with the most expected Kicktipp points
    (4 exact, 3 goal difference, 2 winner or draw), not always the single most likely score.</p></div>
</section>

<section class="row">{players}</section>

<section><h2>BVB form (last five)</h2><div class="form">{form}</div></section>

<section><h2>Season outlook (10,000 simulated seasons)</h2><table>{outlook}</table>
  <p class="small" style="margin-top:2mm">{record}</p></section>

<footer>Data as of {ctx['as_of'].tz_convert(BERLIN):%-d %b %Y, %H:%M} (Berlin). Results and scorers: OpenLigaDB ·
shots and odds: football-data.co.uk · injuries: API-Football. Forecasts from the BVB Match Prediction data product{repo}.
For learning and fun, not betting advice.</footer>
</div></body></html>"""


def release_notes(ctx: dict) -> str:
    t = ctx["tip"]
    lines = [f"**{ctx['competition']} · {ctx['round']}** · {ctx['kickoff']:%a %-d %b %Y, %H:%M} {ctx['kickoff'].tzname()}",
             "",
             f"| BVB win | Draw | BVB loss | Expected goals | Tip |",
             "|---:|---:|---:|:---:|:---:|",
             f"| {ctx['p_win']:.0%} | {ctx['p_draw']:.0%} | {ctx['p_loss']:.0%} | "
             f"{ctx['xg_home']:.2f} : {ctx['xg_away']:.2f} | **{t[0]}:{t[1]}** ({ctx['p_tip']:.0%}) |",
             ""]
    missing = ", ".join(a["player"] for a in ctx["absences"]["BVB"])
    if missing:
        lines.append(f"BVB missing: {missing}.")
    if ctx["scorers"].get("BVB"):
        lines.append("Likely BVB scorers: " + ", ".join(f"{n} {p:.0%}" for n, p in ctx["scorers"]["BVB"]) + ".")
    lines += ["", f"One-page PDF attached. Data as of {ctx['as_of']:%Y-%m-%d %H:%M} UTC.", ""]
    return "\n".join(lines)


# ------------------------------------------------------------------------------------- pdf
def write_pdf(page: str, path: Path) -> Path:
    """Print the page with headless Chrome. CHROME_PATH or Playwright's Chromium; channel 'chrome' on CI."""
    from playwright.sync_api import sync_playwright

    path.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        exe = os.environ.get("CHROME_PATH")
        if exe:
            browser = p.chromium.launch(executable_path=exe)
        else:
            try:
                browser = p.chromium.launch()
            except Exception:  # Playwright's own Chromium is not installed: use the system Chrome
                browser = p.chromium.launch(channel="chrome")
        pg = browser.new_page()
        pg.set_content(page, wait_until="load")
        pg.pdf(path=str(path), format="A4", print_background=True, prefer_css_page_size=True)
        browser.close()
    return path


def build(curated: Path = CURATED_DIR, out: Path = DIST, tips_path: Path | None = None,
          if_matchday: bool = False, html_only: bool = False) -> dict | None:
    """Write <slug>.pdf (or .html) and <slug>.md into ``out``; returns the paths, tag and title."""
    ctx = gameday_context(curated, tips_path)
    if ctx is None:
        return None
    if if_matchday and ctx["kickoff"].date() != ctx["as_of"].tz_convert(BERLIN).date():
        return None
    s = slug(ctx)
    out.mkdir(parents=True, exist_ok=True)
    page = gameday_html(ctx)
    doc = out / f"{s}.html"
    if html_only:
        doc.write_text(page, encoding="utf-8")
    else:
        doc = write_pdf(page, out / f"bvb-{s}.pdf")
    notes = out / f"{s}.md"
    notes.write_text(release_notes(ctx), encoding="utf-8")
    name = f"Gameday: {title(ctx)} · {ctx['kickoff']:%-d %b %Y}"
    return {"tag": s, "title": name, "file": str(doc), "notes": str(notes)}
