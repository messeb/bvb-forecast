from __future__ import annotations

import pandas as pd
import streamlit as st

from common import (COMP_LABEL, FOCUS_TEAM, bvb_view, load, load_json, page_setup, pct, require_data,
                    score_heatmap, score_matrix, short, wdl_bar)


def render() -> None:
    page_setup("overview")
    st.title("Borussia Dortmund · season forecast")
    if not require_data():
        return
    manifest = load_json("run_manifest.json")
    preds, bvb = load("predictions"), load("bvb_matches")
    sim_bl, sim_ucl = load("sim_bundesliga"), load("sim_ucl")
    as_of = pd.Timestamp(manifest.get("as_of")).tz_convert("Europe/Berlin") if manifest else None
    st.caption(f"Data as of {as_of:%d %b %Y, %H:%M} (Berlin) · Bundesliga, DFB-Pokal and Champions League · "
               "results from OpenLigaDB, shots/xG/odds from football-data.co.uk" if as_of is not None else "")

    # --- headline numbers -------------------------------------------------------------
    played = bvb[bvb.finished]
    bl = played[played.competition == "BL1"]
    bl_row = sim_bl.set_index("team").loc[FOCUS_TEAM]
    ucl_row = sim_ucl.set_index("team").loc[FOCUS_TEAM]
    standing = sim_bl.sort_values(["current_points", "current_goal_diff"], ascending=False).reset_index(drop=True)
    cur_rank = int(standing.index[standing.team == FOCUS_TEAM][0]) + 1
    pokal = played[played.competition == "DFB"].iloc[-1] if (played.competition == "DFB").any() else None
    pokal_out = pokal is not None and pokal.result == "L"

    c = st.columns(5)
    c[0].metric("Bundesliga now", f"{cur_rank}. place", f"{int(bl.points.sum())} pts from {len(bl)} games",
                delta_color="off")
    c[1].metric("Projected final points", f"{bl_row.exp_points:.0f}",
                f"80% range {bl_row.points_p10:.0f}–{bl_row.points_p90:.0f}", delta_color="off")
    c[2].metric("Top 4 (UCL spot)", pct(bl_row["p_Top 4 (Champions League)"]),
                f"title {pct(bl_row['p_Champion'])}", delta_color="off")
    ko = load("sim_ucl_knockout")
    ko_row = ko.set_index("team").loc[FOCUS_TEAM] if FOCUS_TEAM in set(ko.get("team", [])) else None
    stage_short = {"League phase": "league phase", "Knockout play-offs": "play-offs", "Round of 16": "R16",
                   "Quarter-finals": "QF", "Semi-finals": "SF", "Final": "final", "Winner": "title"}
    ucl_delta = (f"likely exit {stage_short[ko_row.most_likely_exit]} · QF {pct(ko_row.p_quarter_final)}"
                 if ko_row is not None
                 else f"play-offs {pct(ucl_row['p_Play-offs (9-24)'])} · out {pct(ucl_row['p_Eliminated (25-36)'], 1)}")
    c[3].metric("UCL top 8", pct(ucl_row["p_Top 8 (direct to round of 16)"]), ucl_delta, delta_color="off")
    if pokal is not None:
        c[4].metric("DFB-Pokal", "Eliminated" if pokal_out else "Still in",
                    f"{'lost' if pokal_out else 'won'} {int(pokal.goals_for)}:{int(pokal.goals_against)} vs "
                    f"{short(pokal.opponent)}",
                    delta_color="off")

    # --- next match -------------------------------------------------------------------
    upcoming = preds[(preds.home_team == FOCUS_TEAM) | (preds.away_team == FOCUS_TEAM)].sort_values("kickoff_utc")
    if upcoming.empty:
        st.info("No open BVB fixtures.")
        return
    nxt = upcoming.iloc[0]
    v = bvb_view(nxt)
    kick = nxt.kickoff_utc.tz_convert("Europe/Berlin")
    st.subheader(f"Next: {short(nxt.home_team)} – {short(nxt.away_team)}")
    st.caption(f"{COMP_LABEL.get(nxt.competition, nxt.competition)} · {nxt['round']} · {kick:%a %d %b %Y, %H:%M}")
    left, right = st.columns([3, 2])
    with left:
        k = st.columns(4)
        k[0].metric("BVB win", pct(v["p_win"]))
        k[1].metric("Draw", pct(v["p_draw"]))
        k[2].metric("BVB loss", pct(v["p_loss"]))
        k[3].metric("Expected goals", f"{v['xg_for']:.1f}:{v['xg_against']:.1f}",
                    help=f"BVB {v['xg_for']:.2f} : {v['xg_against']:.2f} opponent")
        k2 = st.columns(4)
        k2[0].metric("Over 2.5 goals", pct(nxt.p_over_2_5))
        k2[1].metric("Both teams score", pct(nxt.p_btts))
        bvb_cs = nxt.p_home_clean_sheet if nxt.home_team == FOCUS_TEAM else nxt.p_away_clean_sheet
        k2[2].metric("BVB clean sheet", pct(bvb_cs))
        k2[3].metric("Most likely score", nxt.top_scores.split(" (")[0])
        st.markdown("**Most likely scores** (home first): " + nxt.top_scores)
        fc = load("player_forecasts")
        if not fc.empty:
            mine = fc[(fc.match_id == nxt.match_id) & (fc.team == FOCUS_TEAM) & ~fc.absent].head(3)
            if len(mine):
                st.markdown("**Most likely BVB scorers:** " + "; ".join(
                    f"{p} ({pct(q)})" for p, q in zip(mine.player, mine.p_score)))
        ab = [f"{short(t)}: {x}" for t, x in ((nxt.home_team, nxt.get("absences_home")),
                                               (nxt.away_team, nxt.get("absences_away"))) if isinstance(x, str) and x]
        st.caption("Absences applied: " + (" · ".join(ab) if ab else "none on file (see Players & absences)"))
        final = {"model": "Final (with absences)",
                 "p_win": nxt.p_home if nxt.home_team == FOCUS_TEAM else nxt.p_away, "p_draw": nxt.p_draw,
                 "p_loss": nxt.p_away if nxt.home_team == FOCUS_TEAM else nxt.p_home}
        models = pd.DataFrame([final] + [
            {"model": name, "p_win": nxt[f"p_{key}_home"] if nxt.home_team == FOCUS_TEAM else nxt[f"p_{key}_away"],
             "p_draw": nxt[f"p_{key}_draw"],
             "p_loss": nxt[f"p_{key}_away"] if nxt.home_team == FOCUS_TEAM else nxt[f"p_{key}_home"]}
            for key, name in (("ensemble", "Ensemble (before absences)"), ("poisson", "Poisson (Dixon-Coles)"), ("elo", "Elo"),
                              ("logreg", "Logistic regression"), ("forest", "Random forest"),
                              ("gbm", "Gradient boosting"))
        ])
        st.markdown("**What each model says** (BVB perspective)")
        st.plotly_chart(wdl_bar(models, "model"), width="stretch")
    with right:
        mat = score_matrix(nxt.lam_home, nxt.lam_away, nxt.rho)
        st.markdown("**Scoreline probabilities**")
        st.plotly_chart(score_heatmap(mat, nxt.home_team, nxt.away_team), width="stretch")

    # --- next fixtures + recent results ------------------------------------------------
    a, b = st.columns(2)
    with a:
        st.markdown("**Next fixtures**")
        rows = []
        for _, r in upcoming.head(6).iterrows():
            vv = bvb_view(r)
            rows.append({"label": f"{r.kickoff_utc.tz_convert('Europe/Berlin'):%d %b} · {vv['venue']} · "
                                  f"{short(vv['opponent'])} ({COMP_LABEL.get(r.competition, r.competition)})",
                         **{k: vv[k] for k in ("p_win", "p_draw", "p_loss")}})
        st.plotly_chart(wdl_bar(pd.DataFrame(rows), "label"), width="stretch")
    with b:
        st.markdown("**Recent results**")
        recent = played.sort_values("kickoff_utc", ascending=False).head(8)
        icons = {"W": "✅ W", "D": "➖ D", "L": "❌ L"}
        st.dataframe(pd.DataFrame({
            "Date": recent.date.dt.strftime("%d %b"),
            "Comp": recent.competition.map(COMP_LABEL),
            "": recent.venue,
            "Opponent": recent.opponent.map(short),
            "Score": recent.goals_for.astype(int).astype(str) + ":" + recent.goals_against.astype(int).astype(str),
            "Result": recent.result.map(icons),
            "Model p(win) before": recent.p_win.map(pct),
        }), hide_index=True, width="stretch")
