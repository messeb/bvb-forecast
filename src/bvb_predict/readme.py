"""Generated README sections.

The README keeps hand-written prose around blocks fenced by marker comments::

    <!-- generated:name -->
    ...replaced on every run...
    <!-- /generated:name -->

Each block is rebuilt from the published data in ``data/curated`` so the README always matches the
cards and the app for the run's as-of date.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import quote

import numpy as np
import pandas as pd

from . import evaluation
from .cards import BERLIN, _pct, cup_lost, ordinal, round_label
from .config import CURATED_DIR, FOCUS_TEAM, ROOT
from .teams import short

README = ROOT / "README.md"
COMP_NAME = {"BL1": "Bundesliga", "UCL": "Champions League", "DFB": "DFB-Pokal"}
COMP_ICON = {"BL1": "🇩🇪", "UCL": "⭐", "DFB": "🏆"}
WJ = "⁠"  # word joiner: keeps the emoji bar on one line on GitHub


# ---------------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------------
def _read(curated: Path, name: str) -> pd.DataFrame | None:
    path = curated / f"{name}.csv"
    if not path.exists():
        return None
    df = pd.read_csv(path, low_memory=False)
    if "kickoff_utc" in df:
        df["kickoff_utc"] = pd.to_datetime(df["kickoff_utc"], utc=True)
    return df


def _badge(label: str, message: str, color: str, href: str = "#expected-outcome") -> str:
    def esc(s: str) -> str:
        return quote(s.replace("-", "--").replace("_", "__"), safe="")
    url = f"https://img.shields.io/badge/{esc(label)}-{esc(message)}-{color}?style=for-the-badge&labelColor=111111"
    alt = f"{label}: {message}".replace('"', "&quot;")
    return f'<a href="{href}"><img src="{url}" alt="{alt}"></a>'


RUNS_URL = "../../actions/workflows/update.yml"  # relative to README.md on GitHub: the workflow's runs


def last_run_block(manifest: dict) -> str:
    """Black-and-yellow badge with the time and result of the last pipeline run (red if it failed)."""
    at = pd.Timestamp(manifest.get("generated_at") or manifest["as_of"])
    at = at.tz_localize("UTC") if at.tzinfo is None else at.tz_convert("UTC")
    q = manifest.get("quality", {})
    ok = manifest.get("status") == "succeeded" and not q.get("failed")
    result = f"{q.get('passed', 0)}/{q.get('checks', 0)} checks passed" if ok else "failed"
    badge = _badge("last pipeline run", f"{at:%-d %b %Y, %H:%M} UTC · {result}", "FDE100" if ok else "DC3C3D", RUNS_URL)
    return f'<p align="center">{badge}</p>'


def _bar(win: float, draw: float, loss: float, squares: int = 10) -> str:
    """Ten emoji squares split by largest remainder, so they always add up to ten."""
    raw = [win * squares, draw * squares, loss * squares]
    n = [int(x) for x in raw]
    for i in sorted(range(3), key=lambda i: raw[i] - n[i], reverse=True)[: squares - sum(n)]:
        n[i] += 1
    return WJ.join(["🟩"] * n[0] + ["⬜"] * n[1] + ["🟥"] * n[2])


def _when(ts: pd.Timestamp, nbsp: bool = False) -> str:
    s = f"{ts.tz_convert(BERLIN):%a %-d %b}"
    return s.replace(" ", "&nbsp;") if nbsp else s


def _surname(entry: str) -> str:
    name = entry.split("(")[0].strip()
    return name.split(". ", 1)[-1] if ". " in name else name


def _and(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _as_of_text(as_of: pd.Timestamp) -> str:
    return f"{as_of.tz_convert('UTC'):%-d %b %Y, %H:%M} UTC"


# ---------------------------------------------------------------------------------
# blocks
# ---------------------------------------------------------------------------------
def expected_block(curated: Path, as_of: pd.Timestamp, sims: int) -> str:
    bvb = _read(curated, "bvb_matches")
    done = bvb[bvb.finished.astype(bool)] if bvb is not None else pd.DataFrame()
    md = int((done.competition == "BL1").sum()) if len(done) else 0
    where = f"after Bundesliga matchday {md}" if md else "before the first Bundesliga matchday"
    caption = f"<sub>As of {_as_of_text(as_of)} ({where}) · {sims:,} simulated seasons</sub>"

    badges = []
    sim_bl, sim_ucl, ko = _read(curated, "sim_bundesliga"), _read(curated, "sim_ucl"), _read(curated, "sim_ucl_knockout")
    if sim_bl is not None:
        r = sim_bl.set_index("team").loc[FOCUS_TEAM]
        badges.append(_badge("Bundesliga", f"expected {ordinal(round(r.exp_position))} · {r.exp_points:.0f} pts", "FDE100"))
    if sim_ucl is not None:
        r = sim_ucl.set_index("team").loc[FOCUS_TEAM]
        badges.append(_badge("UCL league phase", f"expected {ordinal(round(r.exp_position))} · {r.exp_points:.0f} pts",
                             "1F4E9C"))
    if ko is not None:
        stage = ko.set_index("team").loc[FOCUS_TEAM].most_likely_exit
        badges.append(_badge("UCL knockouts", f"likely exit {stage.lower()}", "1F4E9C"))
    if bvb is not None:
        cup = bvb[bvb.competition == "DFB"].sort_values("kickoff_utc")
        cup_done = cup[cup.finished.astype(bool)]
        if len(cup) and cup_done.empty:
            badges.append(_badge("DFB-Pokal", f"in the draw · {round_label(cup.iloc[0]['round']).lower()} next", "0AAC23"))
        elif len(cup_done) and cup_lost(cup_done.iloc[-1]):
            badges.append(_badge("DFB-Pokal", f"out ({round_label(cup_done.iloc[-1]['round']).lower()})", "DC3C3D"))
        elif len(cup) > len(cup_done):
            nxt = cup[~cup.finished.astype(bool)].iloc[0]
            badges.append(_badge("DFB-Pokal", f"still in · next {round_label(nxt['round']).lower()}", "0AAC23"))
        elif len(cup_done):
            badges.append(_badge("DFB-Pokal", "still in · awaiting the draw", "0AAC23"))
    # Same 2 x 2 order as the outlook cards below: Bundesliga, UCL league phase / UCL knockouts, DFB-Pokal.
    cells = [f'    <td align="center">{b}</td>' for b in badges]
    rows = ["  <tr>\n" + "\n".join(cells[k:k + 2]) + "\n  </tr>" for k in range(0, len(cells), 2)]
    return "\n".join(["<table>", f'  <tr><td colspan="2" align="center">{caption}</td></tr>', *rows, "</table>"])


def snapshot_block(curated: Path) -> str:
    out: list[str] = []
    bvb = _read(curated, "bvb_matches")
    done = bvb[bvb.finished.astype(bool)].sort_values("kickoff_utc", ascending=False) if bvb is not None else None

    out.append("### Recent form")
    out.append("")
    out.append("Last five competitive matches.")
    out.append("")
    if done is None or done.empty:
        out.append("No competitive match played yet this season.")
    else:
        out += ["| | Date | Competition | Match | Score |", "|---|---|---|---|---|"]
        for r in done.head(5).itertuples(index=False):
            icon = {"W": "✅", "D": "➖", "L": "❌"}.get(r.result, "➖")
            opp = short(r.opponent)
            match = f"**BVB** – {opp}" if r.venue == "H" else f"{opp} – **BVB**"
            gh, ga = (r.goals_for, r.goals_against) if r.venue == "H" else (r.goals_against, r.goals_for)
            score = f"{int(gh)}:{int(ga)}"
            if pd.notna(r.pens_for):
                ph, pa = (r.pens_for, r.pens_against) if r.venue == "H" else (r.pens_against, r.pens_for)
                score += f" ({int(ph)}:{int(pa)} pens)"
            elif pd.notna(r.aet_for):
                score += " (aet)"
            out.append(f"| {icon} | {_when(r.kickoff_utc)} | {COMP_NAME.get(r.competition, r.competition)} | {match} | {score} |")
    out.append("")

    preds = _read(curated, "predictions")
    nxt = pd.DataFrame()
    if preds is not None:
        nxt = preds[(preds.home_team == FOCUS_TEAM) | (preds.away_team == FOCUS_TEAM)].sort_values("kickoff_utc").head(3)
    out.append("### Next three matches")
    out.append("")
    out.append("BVB's chances after 90 minutes: 🟩 win · ⬜ draw · 🟥 loss, one square = 10%. "
               "**Tip** = the score with the most expected Kicktipp points; the % is the chance of exactly that score.")
    out.append("")
    if nxt.empty:
        out.append("No open BVB fixture.")
    else:
        tips = _read(curated, "bvb_tips")
        tips = tips.set_index("match_id") if tips is not None else pd.DataFrame()
        out += ["| Date | Match | BVB win · draw · loss | Expected goals | Tip |", "|---|---|---|---|---|"]
        for r in nxt.itertuples(index=False):
            if r.match_id in tips.index:
                t = tips.loc[r.match_id]
                tip = f"**{int(t.tip_home)}:{int(t.tip_away)}**<br>{t.p_tip:.0%}"
            else:
                tip = "–"
            home = r.home_team == FOCUS_TEAM
            win, draw, loss = (r.p_home, r.p_draw, r.p_away) if home else (r.p_away, r.p_draw, r.p_home)
            match = f"**BVB** – {short(r.away_team)}" if home else f"{short(r.home_team)} – **BVB**"
            out.append(f"| {_when(r.kickoff_utc, nbsp=True)} | {COMP_ICON.get(r.competition, '')} {match} | "
                       f"{_bar(win, draw, loss)}<br>{win:.0%} · {draw:.0%} · {loss:.0%} | "
                       f"{r.exp_home_goals:.2f}&nbsp;:&nbsp;{r.exp_away_goals:.2f} | {tip} |")
        out.append("")
        first = nxt.iloc[0]
        side = "home" if first.home_team == FOCUS_TEAM else "away"
        opp = short(first.away_team if side == "home" else first.home_team)
        out += absence_table(curated, first, side, opp)
        out += scorer_table(curated, first, opp)
    return "\n".join(out).rstrip() + "\n"


def absence_table(curated: Path, match: pd.Series, side: str, opp: str) -> list[str]:
    """BVB players the injury feed lists for the next match, with what they mean for the forecast."""
    from .players import player_key

    absent = str(match.get(f"absences_{side}") or "")
    entries = [a.strip() for a in absent.split(";") if a.strip()] if absent != "nan" else []
    if not entries:
        return [f"### Absences against {opp}", "", "None reported by the injury feed.", ""]
    factor = float(match.get(f"absence_factor_{side}") or 1)
    effect = f"{factor - 1:+.0%}".replace("-", "−")
    feed = _read(curated, "absences")
    feed = feed[feed.team == FOCUS_TEAM].assign(_k=lambda d: d.player.map(player_key)) if feed is not None else None
    sh = _read(curated, "scoring_shares")
    shares = {}
    if sh is not None:
        shares = dict(zip(sh[sh.team == FOCUS_TEAM].player_key, sh[sh.team == FOCUS_TEAM].share))
    out = [f"### Absences against {opp}", "",
           f"From the injury feed. Together they lower BVB's expected goals by {effect.lstrip('−+')} "
           "(half of their share of BVB's goals).", "",
           "| Player | Status | Injury | Share of BVB goals |", "|---|---|---|---:|"]
    for entry in entries:
        name = entry.split("(")[0].strip()
        key = player_key(name)
        info = feed[feed._k == key].iloc[-1] if feed is not None and (feed._k == key).any() else None
        status = str(info.status) if info is not None else "out"
        detail = info.note if info is not None and pd.notna(info.note) else (
            info.reason if info is not None else entry[len(name):].strip(" ()"))
        share = shares.get(key)
        out.append(f"| {_surname(name)} | {status} | {detail} | {f'{share:.0%}' if share else '–'} |")
    return out + [""]


def scorer_table(curated: Path, match: pd.Series, opp: str, n: int = 3) -> list[str]:
    """The BVB players most likely to score in the next match (absent players excluded)."""
    pf = _read(curated, "player_forecasts")
    if pf is None:
        return []
    pf = pf[(pf.match_id == match.match_id) & (pf.team == FOCUS_TEAM) & ~pf.absent.astype(bool)]
    top = pf.sort_values("p_score", ascending=False).head(n)
    if top.empty:
        return []
    out = [f"### Likely BVB scorers against {opp}", "",
           "| Player | Scores | Scores twice or more | Share of BVB goals |", "|---|---:|---:|---:|"]
    for r in top.itertuples(index=False):
        out.append(f"| {_surname(r.player)} | {r.p_score:.0%} | {r.p_two_plus:.0%} | {r.share:.0%} |")
    return out


SEGMENTS = [("all", "All matches (incl. 10 foreign leagues)"), ("with market odds", "Matches with odds"),
            ("Bundesliga", "🇩🇪 Bundesliga"), ("Champions League", "⭐ Champions League"),
            ("DFB-Pokal", "🏆 DFB-Pokal"), ("BVB (all comps)", "BVB matches")]
BASE, MARKET = "baseline: home win", "market (pre-match odds)"


SINGLE_MODELS = [("elo", "Elo"), ("logreg", "Logistic reg."), ("forest", "Random forest"), ("gbm", "Gradient boost."),
                 ("poisson", "Goals model")]
MODEL_NAMES = {"poisson": "goals model", "elo": "Elo", "logreg": "logistic regression",
               "forest": "random forest", "gbm": "gradient boosting"}


def per_match_log_loss(bp: pd.DataFrame, model: str) -> np.ndarray:
    """Log loss of each match under one model: -ln of the probability it gave the actual result."""
    col = {"H": "home", "D": "draw", "A": "away"}
    p = np.array([bp.iloc[i][f"p_{model}_{col[r]}"] for i, r in enumerate(bp.result)], dtype=float)
    return -np.log(np.clip(p, 1e-12, 1))


def weights_line(curated: Path) -> str:
    """The blend weights of the latest run, from model_params.json."""
    path = curated / "model_params.json"
    if not path.exists():
        return ""
    weights = json.loads(path.read_text(encoding="utf-8")).get("ensemble_weights", {})
    parts = [f"{MODEL_NAMES[m]} {w:.2f}" for m, w in weights.items() if m in MODEL_NAMES]
    zero = [MODEL_NAMES[m] for m, w in weights.items() if m in MODEL_NAMES and w < 0.005]
    text = "Current weights: " + ", ".join(parts) + "."
    if zero:
        text += f" {_and(zero).capitalize()} gets no weight in this run."
    return text


def backtest_lines(curated: Path) -> list[str]:
    bt = _read(curated, "backtest_metrics")
    test = bt[bt.split.str.startswith("test")] if bt is not None else pd.DataFrame()
    if test.empty:
        return ["No match of the 2026/27 test season has been played yet, so there is no test score so far. "
                "The models were tuned on 2025/26 ([evaluation](docs/methods/evaluation.md))."]
    season = test.split.iloc[0].split()[-1]
    shown = [("ensemble", "Blend"), (MARKET, "Bookmakers"), (BASE, "Base rates")] + SINGLE_MODELS
    lines = [f"Log loss on the {season} season so far: lower is better, and these matches were never used for "
             "training or tuning. The blend is the forecast shown everywhere else; the other columns are the "
             "single models it is made from, the bookmakers and the base rate. Best value per row in bold.", "",
             "| Segment | Matches | " + " | ".join(label for _, label in shown) + " |",
             "|---|---:|" + "---:|" * len(shown)]
    piv = test.pivot_table(index="segment", columns="model", values="log_loss")
    n = test.groupby("segment").n.max()
    for key, label in SEGMENTS:
        if key not in piv.index or n.get(key, 0) == 0:
            continue
        row = piv.loc[key]
        vals = {m: row.get(m) for m, _ in shown}
        best = min((v for v in vals.values() if pd.notna(v)), default=None)
        cells = ["–" if pd.isna(v) else (f"**{v:.3f}**" if v == best else f"{v:.3f}") for v in vals.values()]
        lines.append(f"| {label} | {int(n[key]):,} | " + " | ".join(cells) + " |")
    lines.append("")

    bp = _read(curated, "backtest_predictions")
    sent = []
    if bp is not None and {"result", "split"} <= set(bp.columns):
        bp = bp[bp.split.str.startswith("test")].reset_index(drop=True)
        if not bp.empty and all(f"p_{m}_home" in bp for m in ("ensemble", "logreg")):
            n_all = len(bp)
            means = {m: float(per_match_log_loss(bp, m).mean()) for m, _ in SINGLE_MODELS}
            best_m = min(means, key=means.get)
            mean, lo, hi = evaluation.paired_bootstrap(per_match_log_loss(bp, "ensemble") - per_match_log_loss(bp, best_m))
            noise = ", within the noise" if lo <= 0 <= hi else ""
            sent.append(f"On the {n_all} Bundesliga, DFB-Pokal and Champions League matches of the test season, the best "
                        f"single model is the {MODEL_NAMES[best_m]} ({means[best_m]:.3f}) and the blend is {mean:+.3f} "
                        f"against it (95% interval {lo:+.3f} to {hi:+.3f}){noise}")
    ens = piv.get("ensemble", pd.Series(dtype=float))
    base = piv.get(BASE, pd.Series(dtype=float))
    mkt = piv.get(MARKET, pd.Series(dtype=float))
    if pd.notna(ens.get("all")) and pd.notna(base.get("all")):
        gap = base["all"] - ens["all"]
        sent.insert(0, ("The model clearly beats the base rates" if gap > 0.05 else "The model beats the base rates")
                    if gap > 0 else "The model does not beat the base rates yet")
    if pd.notna(ens.get("with market odds")) and pd.notna(mkt.get("with market odds")):
        d = ens["with market odds"] - mkt["with market odds"]
        if d > 0:
            sent.append(f"it is {d:.3f} behind the bookmakers on matches with odds, as expected for a model without line-ups")
        else:
            sent.append(f"it is {-d:.3f} ahead of the bookmakers on matches with odds, which is unlikely to last on so few matches")
    if sent:
        parts = [x[0].upper() + x[1:] for x in sent]
        text = ". ".join(parts) + "."
        if int(n.get("all", 0)) < 300:
            text += f" Only {int(n.get('all', 0))} test matches so far, so these numbers are still noisy."
        lines.append(text)
    return lines


STALE_TIP = pd.Timedelta(hours=24)


def tips_table(curated: Path) -> tuple[list[str], str]:
    """Tips-vs-results table rows (newest first) and a summary paragraph.

    Every played BVB match gets a row, also one without a recorded tip (the pipeline did not run
    before it). Tips made more than a day before kickoff are marked, since they could not see the
    latest results and injury news."""
    from .tips import kicktipp_points, outcome

    bvb = _read(curated, "bvb_matches")
    led = _read(curated, "bvb_tips")
    if bvb is None:
        return [], "No tips recorded yet."
    done = bvb[bvb.finished.astype(bool)][["match_id", "kickoff_utc", "competition", "venue", "opponent",
                                           "goals_for", "goals_against", "aet_for", "pens_for"]]
    if led is not None:
        led = led.drop(columns=["kickoff_utc", "competition"]).assign(
            forecast_as_of=lambda d: pd.to_datetime(d.forecast_as_of, utc=True, format="ISO8601"))
        done = done.merge(led, on="match_id", how="left")
    t = done.sort_values("kickoff_utc", ascending=False)
    if t.empty:
        return [], "No BVB match played yet this season, so no tip can be checked."
    lines = ["| Date | Match | Tip | Result | Forecast: BVB win · draw · loss | Points |",
             "|---|---|:---:|:---:|---|:---:|"]
    pts = hits = exact = naive = n = stale = exp_n = 0
    exp_pts = 0.0
    rules = set()
    for r in t.itertuples(index=False):
        home = r.venue == "H"
        opp = short(r.opponent)
        match = f"**BVB** – {opp}" if home else f"{opp} – **BVB**"
        gh, ga = (int(r.goals_for), int(r.goals_against)) if home else (int(r.goals_against), int(r.goals_for))
        result = f"{gh}:{ga}" + (" (pens)" if pd.notna(r.pens_for) else " (aet)" if pd.notna(r.aet_for) else "")
        when = f"{_when(r.kickoff_utc, nbsp=True)} | {COMP_ICON.get(r.competition, '')} {match}"
        if pd.isna(getattr(r, "tip_home", np.nan)):
            lines.append(f"| {when} | – | {result} | no tip recorded | – |")
            continue
        th, ta = int(r.tip_home), int(r.tip_away)
        p = kicktipp_points(th, ta, gh, ga)
        n += 1
        pts += p
        hits += p > 0
        exact += p == 4
        naive += outcome(gh, ga) == (1 if home else -1)
        if pd.notna(getattr(r, "exp_points", np.nan)):
            exp_pts += float(r.exp_points)
            exp_n += 1
        rules.add(getattr(r, "rule", None))
        mark = ""
        if r.kickoff_utc - r.forecast_as_of > STALE_TIP:
            mark, stale = " ⏱", stale + 1
        icon = {4: "🎯", 3: "✅", 2: "✅", 0: "❌"}[p]
        lines.append(f"| {when} | {th}:{ta}{mark} | {result} | {_bar(r.p_win, r.p_draw, r.p_loss)}<br>"
                     f"{r.p_win:.0%} · {r.p_draw:.0%} · {r.p_loss:.0%} | {icon} {p} |")
    if not n:
        return lines, "No tip was recorded for the matches played so far."
    summary = (f"**{hits} of {n} outcomes right ({hits / n:.0%}), {exact} exact score{'s' if exact != 1 else ''}, "
               f"{pts} points**: {pts / n:.1f} per match. "
               + (f"Where expected points were recorded ({exp_n} tips), the model expected {exp_pts / exp_n:.1f} per match. "
                  if exp_n else "")
               + f"Always tipping a BVB win would have got {naive} of {n} outcomes right.")
    if "v1" in rules:
        summary += (" Tips up to 6 Dec 2026 are the ones published at the time (rule v1: the most likely score within "
                    "the most likely outcome). From 7 Dec the tip maximises expected points (rule v2).")
    if stale:
        summary += f" ⏱ marks {stale} tip{'s' if stale != 1 else ''} made more than a day before kickoff."
    return lines, summary


HISTORY = ROOT / "docs" / "HISTORY.md"


def history_page(curated: Path, as_of: pd.Timestamp) -> str:
    lines, summary = tips_table(curated)
    return "\n".join([
        "# Tips vs results",
        "",
        "[← back to the README](../README.md)",
        "",
        "<!-- Generated by src/bvb_predict/readme.py on every pipeline run; edits here are overwritten. -->",
        "",
        "The model's tip for every BVB match so far, made before kickoff, next to the real result after",
        "90 minutes (extra time and penalties are only marked).",
        "",
        "**Points** (Kicktipp): 🎯 4 exact score · ✅ 3 right goal difference (not for draws) · ✅ 2 right",
        "winner or draw · ❌ 0 otherwise.",
        "",
        "**The tip** is the score that earns the most points *on average*, not always the most likely score.",
        "1:1 is often the most likely single score, but if one side is more likely to win than the match is to",
        "end level, a win tip earns more ([formula](methods/match-models.md#6-the-tip)).",
        "",
        summary,
        "",
        *lines,
        "",
        f"<sub>As of {_as_of_text(as_of)}.</sub>",
        "",
        "## Where the tips come from",
        "",
        "* Tips up to 6 Dec 2026 (rule v1) are the tips published at the time, made by the season replay: one run",
        "  per match, two hours before kickoff (`--as-of`). They were committed on `main` at the time",
        "  (`git log -- data/curated/bvb_tips.csv`).",
        "* On 7 Dec 2026 the tip rule changed to v2 (most expected Kicktipp points). The v2 rule was then applied to",
        "  past matches in the ledger, which changed four published tips. Those tips were restored to the published",
        "  version, so the points above are the points of the tips that were published.",
        "* Since then the [daily run](../.github/workflows/update.yml) makes the tips at 11:00 (Berlin) on match day.",
        "* All tips are stored in [`data/curated/bvb_tips.csv`](../data/curated/bvb_tips.csv) with the rule that made",
        "  each one (`rule`). A tip is rewritten on every run until kickoff, then it is frozen.",
        "",
    ])


def quickstart_block(as_of: pd.Timestamp) -> str:
    iso = as_of.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
    return (f"The repository contains published outputs as of {_as_of_text(as_of)}, so the app runs without a pipeline "
            f"run.\n`uv run bvb-predict run --as-of {iso}` reproduces them; without `--as-of` the run uses the\n"
            "current time.")


# ---------------------------------------------------------------------------------
# writer
# ---------------------------------------------------------------------------------
def replace_block(text: str, name: str, body: str) -> str:
    pattern = re.compile(rf"(<!-- generated:{name} -->\n).*?(\n<!-- /generated:{name} -->)", re.S)
    if not pattern.search(text):
        raise ValueError(f"README has no generated:{name} block")
    return pattern.sub(lambda m: m.group(1) + body + m.group(2), text)


def write_readme(curated: Path = CURATED_DIR, path: Path = README) -> Path | None:
    """Rebuild the generated README blocks from the published data; None if there is no README."""
    if not path.exists():
        return None
    manifest = json.loads((curated / "run_manifest.json").read_text())
    as_of = pd.Timestamp(manifest["as_of"])
    as_of = as_of.tz_localize("UTC") if as_of.tzinfo is None else as_of
    text = path.read_text(encoding="utf-8")
    text = replace_block(text, "lastrun", last_run_block(manifest))
    text = replace_block(text, "expected", expected_block(curated, as_of, int(manifest.get("simulations", 0))))
    text = replace_block(text, "snapshot", snapshot_block(curated))
    text = replace_block(text, "accuracy", "\n".join(backtest_lines(curated)))
    text = replace_block(text, "weights", weights_line(curated))
    _, summary = tips_table(curated)
    text = replace_block(text, "tips", f"{summary}\n\nAll matches with tip, result and points: **[docs/HISTORY.md](docs/HISTORY.md)**")
    text = replace_block(text, "quickstart", quickstart_block(as_of))
    path.write_text(text, encoding="utf-8")
    HISTORY.write_text(history_page(curated, as_of), encoding="utf-8")
    return path
