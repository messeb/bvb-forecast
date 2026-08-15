from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from common import (AQUA, BLUE, COMP_LABEL, FOCUS_TEAM, INK2, LOSS, ORANGE, WIN, YELLOW, load, page_setup, pct,
                    require_data, short, style)

RIVALS = ["FC Bayern München", "Bayer 04 Leverkusen", "RB Leipzig"]
SERIES = {FOCUS_TEAM: BLUE, RIVALS[0]: ORANGE, RIVALS[1]: AQUA, RIVALS[2]: YELLOW}


def render() -> None:
    page_setup("form")
    st.title("BVB form & ratings")
    if not require_data():
        return
    bvb, elo, ratings = load("bvb_matches"), load("elo_history"), load("team_ratings")
    played = bvb[bvb.finished].sort_values("kickoff_utc")

    # --- Elo trajectory (<= 4 series, legend + direct end labels) ------------------------
    st.subheader("Elo rating since 2023/24")
    since = st.radio("Window", ["This season", "Since 2023/24"], horizontal=True, label_visibility="collapsed")
    e = elo[elo.team.isin(SERIES)].copy()
    if since == "This season":
        e = e[e.kickoff_utc >= pd.Timestamp("2026-07-01", tz="UTC")]
    fig = go.Figure()
    for team, color in SERIES.items():
        s = e[e.team == team].sort_values("kickoff_utc")
        if s.empty:
            continue
        fig.add_scatter(x=s.kickoff_utc, y=s.elo, mode="lines", name=short(team),
                        line=dict(color=color, width=2 if team != FOCUS_TEAM else 3, shape="hv"),
                        hovertemplate=short(team) + " %{y:.0f}<extra></extra>")
        fig.add_annotation(x=s.kickoff_utc.iloc[-1], y=s.elo.iloc[-1], text=f" {short(team)} {s.elo.iloc[-1]:.0f}",
                           showarrow=False, xanchor="left", font=dict(color=INK2, size=12))
    fig.update_layout(hovermode="x unified", margin=dict(r=120))
    st.plotly_chart(style(fig, 360), width="stretch")

    # --- xG and goals per Bundesliga match -------------------------------------------------
    st.subheader("Bundesliga: goals vs expected goals")
    bl = played[(played.competition == "BL1") & played.xg_for.notna()]
    if not bl.empty:
        labels = bl.date.dt.strftime("%d %b") + " " + bl.venue + " " + bl.opponent.map(short)
        a, b = st.columns(2)
        f1 = go.Figure()
        f1.add_bar(x=labels, y=bl.xg_for, name="xG for", marker=dict(color=BLUE, cornerradius=4))
        f1.add_bar(x=labels, y=bl.xg_against, name="xG against", marker=dict(color=ORANGE, cornerradius=4))
        f1.add_scatter(x=labels, y=bl.goals_for, name="Goals for", mode="markers",
                       marker=dict(color=BLUE, size=10, symbol="circle", line=dict(color="#ffffff", width=2)))
        f1.add_scatter(x=labels, y=bl.goals_against, name="Goals against", mode="markers",
                       marker=dict(color=ORANGE, size=10, symbol="diamond", line=dict(color="#ffffff", width=2)))
        f1.update_layout(barmode="group", bargap=0.3, bargroupgap=0.08)
        a.plotly_chart(style(f1, 340), width="stretch")
        cum = bl.assign(gd=bl.goals_for - bl.goals_against, xgd=bl.xg_for - bl.xg_against)
        f2 = go.Figure()
        f2.add_scatter(x=labels, y=cum.gd.cumsum(), name="Goal difference (cumulative)",
                       line=dict(color=BLUE, width=2), mode="lines+markers", marker=dict(size=8))
        f2.add_scatter(x=labels, y=cum.xgd.cumsum(), name="xG difference (cumulative)",
                       line=dict(color=ORANGE, width=2), mode="lines+markers", marker=dict(size=8))
        f2.update_layout(hovermode="x unified")
        b.plotly_chart(style(f2, 340), width="stretch")
        st.caption(f"Season totals in the Bundesliga: goals {int(bl.goals_for.sum())}:{int(bl.goals_against.sum())}, "
                   f"xG {bl.xg_for.sum():.1f}:{bl.xg_against.sum():.1f}. Goal difference above xG difference "
                   "tends to regress towards it.")

    # --- Surprise: result vs pre-match probability ------------------------------------------
    st.subheader("How surprising was each result?")
    p_actual = played.apply(lambda r: {"W": r.p_win, "D": r.p_draw, "L": r.p_loss}[r.result], axis=1)
    colors = played.result.map({"W": WIN, "D": "#9c9c9c", "L": LOSS})
    labels = played.date.dt.strftime("%d %b") + " " + played.venue + " " + played.opponent.map(short)
    f3 = go.Figure(go.Bar(
        x=labels, y=p_actual, marker=dict(color=colors, cornerradius=4),
        text=played.result + " " + played.goals_for.astype(int).astype(str) + ":" + played.goals_against.astype(int).astype(str),
        textposition="outside", textfont=dict(color=INK2, size=11),
        customdata=played.competition.map(COMP_LABEL),
        hovertemplate="%{x} (%{customdata})<br>%{text}<br>pre-match probability of this result: %{y:.0%}<extra></extra>"))
    f3.update_yaxes(tickformat=".0%", range=[0, 1.05], title="ex-ante probability of the actual result")
    st.plotly_chart(style(f3, 340, legend=False), width="stretch")
    st.caption("Bars show the out-of-sample probability the ensemble gave to what actually happened "
               "(W green, D gray, L red - label on each bar). Low bars are upsets, e.g. the 2:5 at Frankfurt.")

    # --- Ratings table ------------------------------------------------------------------
    st.subheader("Bundesliga strength ratings")
    bl_teams = ratings[ratings.league == "BL1"].copy()
    bl_teams["Team"] = bl_teams.team.map(short)
    st.dataframe(
        bl_teams[["Team", "elo", "attack", "defence", "colley", "pagerank"]].rename(columns={
            "elo": "Elo", "attack": "Attack (x avg)", "defence": "Defence (x opp. rate, lower = better)",
            "colley": "Colley", "pagerank": "PageRank"}),
        hide_index=True, width="stretch",
        column_config={c: st.column_config.NumberColumn(format="%.2f") for c in
                       ["Attack (x avg)", "Defence (x opp. rate, lower = better)", "Colley", "PageRank"]}
        | {"Elo": st.column_config.NumberColumn(format="%.0f")},
    )

    st.subheader("Season log")
    log = played.sort_values("kickoff_utc", ascending=False)
    st.dataframe(pd.DataFrame({
        "Date": log.date.dt.strftime("%d %b %Y"), "Competition": log.competition.map(COMP_LABEL),
        "Round": log["round"], "Venue": log.venue, "Opponent": log.opponent,
        "Score": log.goals_for.astype(int).astype(str) + ":" + log.goals_against.astype(int).astype(str),
        "Result": log.result, "xG": log.xg_for.round(2).astype(str) + ":" + log.xg_against.round(2).astype(str),
        "Model W/D/L": log.p_win.map(pct) + " / " + log.p_draw.map(pct) + " / " + log.p_loss.map(pct),
        "Market W/D/L": log.market_p_win.map(pct) + " / " + log.market_p_draw.map(pct) + " / " + log.market_p_loss.map(pct),
    }).replace("nan:nan", "–"), hide_index=True, width="stretch")
