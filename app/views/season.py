from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from common import BLUE, DRAW, FOCUS_TEAM, INK2, load, page_setup, pct, require_data, short, style


def _position_bar(row: pd.Series, n: int, title: str, highlight: tuple[int, int]) -> go.Figure:
    pos = list(range(1, n + 1))
    probs = [row[f"pos_{k}"] for k in pos]
    colors = [BLUE if highlight[0] <= k <= highlight[1] else DRAW for k in pos]
    fig = go.Figure(go.Bar(x=pos, y=probs, marker=dict(color=colors, cornerradius=4),
                           hovertemplate="Position %{x}: %{y:.1%}<extra></extra>"))
    fig.update_layout(title=dict(text=title, font=dict(size=14, color=INK2)), bargap=0.25)
    fig.update_xaxes(dtick=1 if n <= 18 else 5, tick0=1 if n <= 18 else 0, title="final position")
    fig.update_yaxes(tickformat=".0%")
    return style(fig, 300, legend=False)


def _points_hist(dist: pd.DataFrame, title: str) -> go.Figure:
    fig = go.Figure(go.Bar(x=dist.points, y=dist.probability, marker=dict(color=BLUE, cornerradius=4),
                           hovertemplate="%{x} pts: %{y:.1%}<extra></extra>"))
    fig.update_layout(title=dict(text=title, font=dict(size=14, color=INK2)), bargap=0.15)
    fig.update_xaxes(title="final points")
    fig.update_yaxes(tickformat=".0%")
    return style(fig, 300, legend=False)


def _table(sim: pd.DataFrame, zones: list[str]) -> pd.DataFrame:
    t = sim.copy()
    t.insert(0, "Team", t.team.map(short))
    out = t[["Team", "current_points", "exp_points", "points_p10", "points_p90", "exp_position", *[f"p_{z}" for z in zones]]]
    return out.rename(columns={"current_points": "Pts now", "exp_points": "Exp. pts", "points_p10": "P10",
                               "points_p90": "P90", "exp_position": "Exp. pos", **{f"p_{z}": z for z in zones}})


KO_STAGES = {"p_knockout_phase": "Knockout phase", "p_round_of_16": "Round of 16",
             "p_quarter_final": "Quarter-finals", "p_semi_final": "Semi-finals", "p_final": "Final",
             "p_winner": "Winner"}


def _knockout_bar(row: pd.Series) -> go.Figure:
    labels, probs = list(KO_STAGES.values()), [row[c] for c in KO_STAGES]
    fig = go.Figure(go.Bar(x=labels, y=probs, marker=dict(color=BLUE, cornerradius=4),
                           text=[pct(p, 1) for p in probs], textposition="outside",
                           hovertemplate="Reach %{x}: %{y:.1%}<extra></extra>"))
    fig.update_layout(title=dict(text="BVB: probability of reaching each stage", font=dict(size=14, color=INK2)),
                      bargap=0.3)
    fig.update_yaxes(tickformat=".0%", range=[0, 1.12])
    return style(fig, 300, legend=False)


def _exit_bar(row: pd.Series) -> go.Figure:
    labels = ["League phase", "Knockout play-offs", "Round of 16", "Quarter-finals", "Semi-finals", "Final", "Winner"]
    probs = [row[f"exit_{x}"] for x in labels]
    fig = go.Figure(go.Bar(x=["Wins it" if x == "Winner" else x for x in labels], y=probs,
                           marker=dict(color=BLUE, cornerradius=4), text=[pct(p, 1) for p in probs],
                           textposition="outside", hovertemplate="Out in %{x}: %{y:.1%}<extra></extra>"))
    fig.update_layout(title=dict(text="BVB: last stage played", font=dict(size=14, color=INK2)), bargap=0.3)
    fig.update_yaxes(tickformat=".0%", range=[0, max(probs) * 1.25])
    return style(fig, 300, legend=False)


def _knockout_section(ko: pd.DataFrame) -> None:
    st.markdown("**Knockout rounds**")
    st.caption("Each simulated league phase continues through the seeded bracket (9-24 play off, the winners meet "
               "the top 8; two legs, the better-ranked team at home second, extra time and a 50/50 shoot-out; "
               "neutral final). Probabilities are cumulative: reaching the quarter-finals includes going further.")
    row = ko.set_index("team").loc[FOCUS_TEAM]
    c = st.columns(4)
    c[0].metric("Most likely exit", row.most_likely_exit)
    c[1].metric("Round of 16", pct(row.p_round_of_16, 1))
    c[2].metric("Quarter-finals", pct(row.p_quarter_final, 1))
    c[3].metric("Title", pct(row.p_winner, 1))
    a, b = st.columns(2)
    a.plotly_chart(_knockout_bar(row), width="stretch")
    b.plotly_chart(_exit_bar(row), width="stretch")
    t = ko.copy()
    t.insert(0, "Team", t.team.map(short))
    t = t[["Team", *KO_STAGES]].rename(columns=KO_STAGES)
    cfg = {v: st.column_config.ProgressColumn(v, format="percent", min_value=0, max_value=1, width="small")
           for v in KO_STAGES.values()}
    st.dataframe(t, hide_index=True, width="stretch", column_config=cfg, height=400)


def render() -> None:
    page_setup("season")
    st.title("Season projection")
    if not require_data():
        return
    sim_bl, sim_ucl, dist, bvb = load("sim_bundesliga"), load("sim_ucl"), load("sim_points_distribution"), load("bvb_matches")
    manifest_sims = 10_000
    st.caption(f"Monte Carlo simulation ({manifest_sims:,} runs) of every open fixture from its ensemble-consistent "
               "Dixon-Coles score distribution. Ties broken by goal difference, goals scored, then randomly.")

    tab_bl, tab_ucl, tab_dfb = st.tabs(["Bundesliga", "Champions League", "DFB-Pokal"])
    with tab_bl:
        row = sim_bl.set_index("team").loc[FOCUS_TEAM]
        c = st.columns(5)
        c[0].metric("Expected points", f"{row.exp_points:.1f}")
        c[1].metric("Champion", pct(row["p_Champion"], 1))
        c[2].metric("Top 4", pct(row["p_Top 4 (Champions League)"], 1))
        c[3].metric("5th / 6th", f"{pct(row['p_Europa League (5)'])} / {pct(row['p_Conference League (6)'])}")
        c[4].metric("Expected position", f"{row.exp_position:.1f}")
        a, b = st.columns(2)
        a.plotly_chart(_position_bar(row, 18, "BVB final position (blue = top 4)", (1, 4)), width="stretch")
        b.plotly_chart(_points_hist(dist[dist.competition == "BL1"], "BVB final points"), width="stretch")
        zones = ["Champion", "Top 4 (Champions League)", "Europa League (5)", "Conference League (6)",
                 "Relegation play-off (16)", "Relegated (17-18)"]
        st.markdown("**Projected table**")
        cfg = {z: st.column_config.ProgressColumn(z, format="percent", min_value=0, max_value=1) for z in zones}
        cfg.update({"Exp. pts": st.column_config.NumberColumn(format="%.1f"),
                    "Exp. pos": st.column_config.NumberColumn(format="%.1f")})
        st.dataframe(_table(sim_bl, zones), hide_index=True, width="stretch", column_config=cfg, height=670)

    with tab_ucl:
        row = sim_ucl.set_index("team").loc[FOCUS_TEAM]
        c = st.columns(4)
        c[0].metric("Points now", f"{row.current_points:.0f}")
        c[1].metric("Expected points", f"{row.exp_points:.1f}")
        c[2].metric("Top 8", pct(row["p_Top 8 (direct to round of 16)"], 1))
        c[3].metric("Play-offs / out", f"{pct(row['p_Play-offs (9-24)'])} / {pct(row['p_Eliminated (25-36)'], 1)}")
        a, b = st.columns(2)
        a.plotly_chart(_position_bar(row, 36, "BVB league-phase rank (blue = top 8)", (1, 8)), width="stretch")
        b.plotly_chart(_points_hist(dist[dist.competition == "UCL"], "BVB final league-phase points"),
                       width="stretch")
        zones = ["Top 8 (direct to round of 16)", "Play-offs (9-24)", "Eliminated (25-36)"]
        cfg = {z: st.column_config.ProgressColumn(z, format="percent", min_value=0, max_value=1) for z in zones}
        cfg.update({"Exp. pts": st.column_config.NumberColumn(format="%.1f"),
                    "Exp. pos": st.column_config.NumberColumn(format="%.1f")})
        st.markdown("**Projected league phase (36 teams)**")
        st.dataframe(_table(sim_ucl, zones), hide_index=True, width="stretch", column_config=cfg, height=500)
        ko = load("sim_ucl_knockout")
        if not ko.empty and FOCUS_TEAM in set(ko.team):
            _knockout_section(ko)

    with tab_dfb:
        cup = bvb[bvb.competition == "DFB"].sort_values("kickoff_utc")
        if cup.empty:
            st.info("No DFB-Pokal matches yet.")
        for _, r in cup.iterrows():
            if not r.finished:
                st.write(f"{r['round']}: vs {r.opponent} (open)")
                continue
            score = f"{int(r.goals_for)}:{int(r.goals_against)}"
            if pd.notna(r.pens_for):
                score += f" ({int(r.pens_for)}:{int(r.pens_against)} pens)"
            elif pd.notna(r.aet_for):
                score += f" ({int(r.aet_for)}:{int(r.aet_against)} aet)"
            icon = {"W": "✅", "D": "➖", "L": "❌"}[r.result]
            st.markdown(f"{icon} **{r['round']}** · {r.date:%d %b %Y} · {'home' if r.venue == 'H' else 'away'} vs "
                        f"**{r.opponent}** · {score} · model gave BVB {pct(r.p_win)} to win in 90 min")
        if not cup.empty and cup.iloc[-1].finished and cup.iloc[-1].result == "L":
            st.error("BVB are out of the DFB-Pokal: knocked out in the round of 16. No further cup matches to forecast.")
