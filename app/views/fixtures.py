from __future__ import annotations

import pandas as pd
import streamlit as st

from common import (COMP_LABEL, FOCUS_TEAM, bvb_view, load, page_setup, pct, require_data, score_heatmap,
                    score_matrix, short, wdl_bar)

MODELS = (("ensemble", "Ensemble"), ("poisson", "Poisson (Dixon-Coles)"), ("elo", "Elo"),
          ("logreg", "Logistic regression"), ("forest", "Random forest"), ("gbm", "Gradient boosting"))


def render() -> None:
    page_setup("fixtures")
    st.title("Fixtures & forecasts")
    if not require_data():
        return
    preds = load("predictions")
    bvb = preds[(preds.home_team == FOCUS_TEAM) | (preds.away_team == FOCUS_TEAM)].sort_values("kickoff_utc")
    comps = st.multiselect("Competition", options=["BL1", "UCL", "DFB"], default=["BL1", "UCL", "DFB"],
                           format_func=lambda c: COMP_LABEL[c])
    bvb = bvb[bvb.competition.isin(comps)]
    if bvb.empty:
        st.info("No open fixtures for this selection. BVB were knocked out of the DFB-Pokal.")
        return

    rows = []
    for _, r in bvb.iterrows():
        v = bvb_view(r)
        rows.append({
            "match_id": r.match_id,
            "label": f"{r.kickoff_utc.tz_convert('Europe/Berlin'):%d %b} · {v['venue']} · {short(v['opponent'])}",
            "Date": r.kickoff_utc.tz_convert("Europe/Berlin").strftime("%a %d %b %Y %H:%M"),
            "Competition": COMP_LABEL.get(r.competition, r.competition), "Round": r["round"],
            "Venue": v["venue"], "Opponent": v["opponent"],
            "p_win": v["p_win"], "p_draw": v["p_draw"], "p_loss": v["p_loss"],
            "xG BVB": v["xg_for"], "xG opp": v["xg_against"],
            "Exp. points": 3 * v["p_win"] + v["p_draw"],
            "Over 2.5": r.p_over_2_5, "BTTS": r.p_btts, "Most likely": r.top_scores.split(" (")[0],
        })
    table = pd.DataFrame(rows)
    c = st.columns(3)
    c[0].metric("Open fixtures", len(table))
    c[1].metric("Expected points (league + UCL)", f"{table['Exp. points'].sum():.1f}")
    c[2].metric("Expected wins", f"{table.p_win.sum():.1f}")

    st.markdown("**Win / draw / loss for every open fixture** (BVB perspective, 90 minutes)")
    st.plotly_chart(wdl_bar(table, "label"), width="stretch")

    st.markdown("**Table view**")
    st.dataframe(
        table.drop(columns=["match_id", "label"]),
        hide_index=True, width="stretch",
        column_config={
            "p_win": st.column_config.ProgressColumn("Win", format="percent", min_value=0, max_value=1),
            "p_draw": st.column_config.ProgressColumn("Draw", format="percent", min_value=0, max_value=1),
            "p_loss": st.column_config.ProgressColumn("Loss", format="percent", min_value=0, max_value=1),
            "xG BVB": st.column_config.NumberColumn(format="%.2f"),
            "xG opp": st.column_config.NumberColumn(format="%.2f"),
            "Exp. points": st.column_config.NumberColumn(format="%.2f"),
            "Over 2.5": st.column_config.NumberColumn(format="percent"),
            "BTTS": st.column_config.NumberColumn(format="percent"),
        },
    )

    st.subheader("Match detail")
    choice = st.selectbox("Fixture", options=table.match_id, format_func=lambda m: table.set_index("match_id")
                          .loc[m, "label"] + " · " + table.set_index("match_id").loc[m, "Competition"])
    r = bvb.set_index("match_id").loc[choice]
    left, right = st.columns([2, 3])
    with left:
        mat = score_matrix(r.lam_home, r.lam_away, r.rho)
        st.plotly_chart(score_heatmap(mat, r.home_team, r.away_team), width="stretch")
    with right:
        home = r.home_team == FOCUS_TEAM
        models = pd.DataFrame([
            {"model": name,
             "p_win": r[f"p_{k}_home"] if home else r[f"p_{k}_away"], "p_draw": r[f"p_{k}_draw"],
             "p_loss": r[f"p_{k}_away"] if home else r[f"p_{k}_home"]}
            for k, name in MODELS
        ])
        st.plotly_chart(wdl_bar(models, "model"), width="stretch")
        st.markdown(
            f"- Elo: {short(r.home_team)} **{r.elo_home:.0f}** vs {short(r.away_team)} **{r.elo_away:.0f}**\n"
            f"- Expected goals (ensemble-consistent): **{r.lam_home:.2f} : {r.lam_away:.2f}** "
            f"(raw Poisson {r.pois_lam_home:.2f} : {r.pois_lam_away:.2f})\n"
            f"- Over 1.5 / 2.5 / 3.5: {pct(r.p_over_1_5)} / {pct(r.p_over_2_5)} / {pct(r.p_over_3_5)} · "
            f"BTTS {pct(r.p_btts)}\n"
            f"- Most likely scores: {r.top_scores}"
        )
    st.caption("Probabilities are 90-minute outcomes. The ensemble weights were fitted on the 2025/26 season; "
               "see Model performance.")
