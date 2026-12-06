from __future__ import annotations

import pandas as pd
import streamlit as st

from common import (FOCUS_TEAM, load, load_json, market_probs, page_setup, pct, poisson_lambdas, require_data,
                    score_heatmap, score_matrix, short, top_scores, wdl_bar)


def render() -> None:
    page_setup("explorer")
    st.title("Match explorer")
    if not require_data():
        return
    params, ratings = load_json("model_params.json"), load("team_ratings")
    st.caption("Any pairing of this season's Bundesliga, DFB-Pokal and Champions League clubs, from the Dixon-Coles "
               "Poisson component (team + league attack/defence, home advantage, time-decayed). The fixture pages "
               "show the full ensemble.")
    teams = sorted(ratings.team)
    c = st.columns([3, 3, 1])
    home = c[0].selectbox("Home team", teams, index=teams.index(FOCUS_TEAM))
    away_default = "FC Bayern München" if home != "FC Bayern München" else FOCUS_TEAM
    away = c[1].selectbox("Away team", teams, index=teams.index(away_default))
    neutral = c[2].toggle("Neutral venue", value=False)
    if home == away:
        st.warning("Pick two different teams.")
        return
    lam, mu = poisson_lambdas(params, home, away, neutral)
    rho = params["poisson"]["rho"]
    mat = score_matrix(lam, mu, rho)
    mk = market_probs(mat)
    left, right = st.columns([3, 2])
    with left:
        k = st.columns(4)
        k[0].metric(f"{short(home)} win", pct(mk["p_home"]))
        k[1].metric("Draw", pct(mk["p_draw"]))
        k[2].metric(f"{short(away)} win", pct(mk["p_away"]))
        k[3].metric("Expected goals", f"{lam:.1f}:{mu:.1f}", help=f"{lam:.2f} : {mu:.2f}")
        k = st.columns(4)
        k[0].metric("Over 2.5", pct(mk["p_over_2_5"]))
        k[1].metric("BTTS", pct(mk["p_btts"]))
        k[2].metric(f"{short(home)} clean sheet", pct(mk["p_home_clean_sheet"]))
        k[3].metric(f"{short(away)} clean sheet", pct(mk["p_away_clean_sheet"]))
        bar = pd.DataFrame([{"label": f"{short(home)} vs {short(away)}", "p_win": mk["p_home"],
                             "p_draw": mk["p_draw"], "p_loss": mk["p_away"]}])
        fig = wdl_bar(bar, "label", height=150)
        names = {"Win": f"{short(home)} win", "Draw": "Draw", "Loss": f"{short(away)} win"}
        fig.for_each_trace(lambda t: t.update(name=names[t.name]))
        st.plotly_chart(fig, width="stretch")
        st.markdown("**Most likely scores:** " + "; ".join(f"{s} ({p:.1%})" for s, p in top_scores(mat, 6)))
        r = ratings.set_index("team")
        st.dataframe(pd.DataFrame({
            "": [short(home), short(away)],
            "League": [r.at[home, "league"], r.at[away, "league"]],
            "Elo": [r.at[home, "elo"], r.at[away, "elo"]],
            "Attack": [r.at[home, "attack"], r.at[away, "attack"]],
            "Defence": [r.at[home, "defence"], r.at[away, "defence"]],
        }), hide_index=True, width="stretch",
            column_config={"Elo": st.column_config.NumberColumn(format="%.0f"),
                           "Attack": st.column_config.NumberColumn(format="%.2f"),
                           "Defence": st.column_config.NumberColumn(format="%.2f")})
    with right:
        st.plotly_chart(score_heatmap(mat, home, away), width="stretch")
