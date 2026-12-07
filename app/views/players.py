from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from common import (AQUA, BLUE, COMP_LABEL, FOCUS_TEAM, INK2, ORANGE, bvb_view, load, load_json, page_setup, pct,
                    require_data, short, style, wdl_bar)
from bvb_predict import players as pl

COMP_COLOR = {"BL1": BLUE, "UCL": ORANGE, "DFB": AQUA}  # fixed categorical order
REASON_ICON = {"injury": "🩹", "suspension": "🟥", "illness": "🤒", "personal": "👤", "other": "❔"}


def _scorer_bar(df: pd.DataFrame, color: str) -> go.Figure:
    df = df.sort_values("p_score", ascending=True).tail(8)
    doubt = df.doubtful if "doubtful" in df else [False] * len(df)
    labels = [f"{p} (out)" if a else f"{p} (doubtful)" if d else p for p, a, d in zip(df.player, df.absent, doubt)]
    fig = go.Figure(go.Bar(
        x=df.p_score, y=labels, orientation="h", marker=dict(color=color, cornerradius=4),
        text=[pct(v) for v in df.p_score], textposition="outside", textfont=dict(color=INK2),
        customdata=np.stack([df.exp_goals, df.share, df.goals_window], axis=1),
        hovertemplate="%{y}<br>anytime scorer %{x:.1%}<br>expected goals %{customdata[0]:.2f}"
                      "<br>share of team goals %{customdata[1]:.0%} · %{customdata[2]} goals in window"
                      "<extra></extra>",
    ))
    fig.update_xaxes(tickformat=".0%", range=[0, max(0.7, float(df.p_score.max()) * 1.25)])
    return style(fig, 34 * len(df) + 60, legend=False)


def _what_if(r: pd.Series, shares: pd.DataFrame, out_home: list[str], out_away: list[str], as_of) -> dict:
    """Recompute a fixture with extra absent players on top of the published forecast."""
    def adj(team, keys):
        sh = shares[shares.team == team]
        rows = sh[sh.player_key.isin(keys)]
        extra = pd.DataFrame({"team": team, "player": rows.player, "reason": "what-if", "player_key": rows.player_key,
                              "from_date": pd.NaT, "until_date": pd.NaT, "attack_impact": np.nan,
                              "defence_impact": np.nan})
        return pl.team_adjustment(extra, shares)

    h, a = adj(r.home_team, out_home), adj(r.away_team, out_away)
    lam2, mu2 = r.lam_home * h["attack"], r.lam_away * a["attack"]
    p = pl.adjust_probs([r.p_home, r.p_draw, r.p_away], r.lam_home, r.lam_away, lam2, mu2, r.rho)
    return {"p_home": p[0], "p_draw": p[1], "p_away": p[2], "lam_home": lam2, "lam_away": mu2,
            "keys_home": set(out_home), "keys_away": set(out_away)}


def render() -> None:
    page_setup("players")
    st.title("Players & absences")
    if not require_data():
        return
    stats, shares, fc = load("player_stats"), load("scoring_shares"), load("player_forecasts")
    preds = load("predictions")
    manifest = load_json("run_manifest.json")
    if stats.empty or fc.empty:
        st.error("No player outputs published yet. Run `uv run bvb-predict run`.")
        return
    as_of = pd.Timestamp(manifest["as_of"])
    applied = load("absences")
    st.caption(
        "Player data are goal events from OpenLigaDB (scorer, minute, penalty, own goal); there are no minutes, "
        "line-ups, assists or cards in the reachable sources, so a player's weight is his recency-weighted share "
        "of his team's goals. Absences come from API-Football's pre-match injury reports (each team's latest "
        "report) plus the manual file `data/manual/absences.csv`, which can add, correct or clear entries."
    )
    if applied.empty:
        st.warning("No absences known for this run, so the forecasts assume full squads. The injury feed only "
                   "covers fixtures from yesterday to tomorrow; run the pipeline daily, or add absences below.",
                   icon="🩹")

    # --- next match: scorers + what-if ------------------------------------------------
    bvb_fx = preds[(preds.home_team == FOCUS_TEAM) | (preds.away_team == FOCUS_TEAM)].sort_values("kickoff_utc")
    labels = {r.match_id: f"{r.kickoff_utc.tz_convert('Europe/Berlin'):%a %d %b} · {short(r.home_team)} – "
                          f"{short(r.away_team)} ({COMP_LABEL.get(r.competition, r.competition)})"
              for _, r in bvb_fx.iterrows()}
    st.subheader("Who scores?")
    mid = st.selectbox("Fixture", list(labels), format_func=labels.get)
    r = bvb_fx[bvb_fx.match_id == mid].iloc[0]
    f = fc[fc.match_id == mid]
    sides = [(r.home_team, "home"), (r.away_team, "away")]
    cols = st.columns(2)
    for col, (team, side) in zip(cols, sides):
        with col:
            ab = r.get(f"absences_{side}")
            st.markdown(f"**{team}** · expected goals {r[f'lam_{side}']:.2f}")
            if isinstance(ab, str) and ab:
                st.caption("Absent (applied): " + ab)
            ft = f[f.team == team]
            if ft.empty:
                st.caption("No scoring data for this club in the reachable sources.")
            else:
                st.plotly_chart(_scorer_bar(ft, BLUE if team == FOCUS_TEAM else ORANGE), width="stretch")
    st.caption("Anytime scorer = P(at least one goal in 90 minutes) = 1 − exp(−team expected goals × player share), "
               "with absent players' shares redistributed. Assumes each player features as often as in the last "
               "400 days; a rotated or benched player scores less.")

    with st.expander("What if … players are out?", expanded=True):
        c = st.columns(2)
        picks = []
        for col, (team, side) in zip(c, sides):
            opts = shares[(shares.team == team) & (shares.share >= pl.MIN_SHARE)]
            name = dict(zip(opts.player_key, opts.player))
            picks.append(col.multiselect(f"{short(team)} players out", list(name), format_func=name.get,
                                         key=f"out_{side}"))
        w = _what_if(r, shares, picks[0], picks[1], as_of)
        before = bvb_view(r)
        after = bvb_view(pd.Series({**r.to_dict(), **w}))
        comp = pd.DataFrame([{"label": "Published", **{k: before[k] for k in ("p_win", "p_draw", "p_loss")}},
                             {"label": "With these absences", **{k: after[k] for k in ("p_win", "p_draw", "p_loss")}}])
        k = st.columns(3)
        k[0].metric("BVB win", pct(after["p_win"]), f"{(after['p_win'] - before['p_win']) * 100:+.1f} pp")
        k[1].metric("Draw", pct(after["p_draw"]), f"{(after['p_draw'] - before['p_draw']) * 100:+.1f} pp",
                    delta_color="off")
        k[2].metric("BVB loss", pct(after["p_loss"]), f"{(after['p_loss'] - before['p_loss']) * 100:+.1f} pp",
                    delta_color="inverse")
        st.plotly_chart(wdl_bar(comp, "label"), width="stretch")
        st.caption(f"Each absent scorer costs his team {pl.REPLACEMENT_LOSS:.0%} of his scoring share in expected "
                   f"goals (capped at {pl.MAX_ADJUSTMENT:.0%}); the change in the Dixon-Coles probabilities is "
                   "added to the ensemble. A heuristic, not a fitted effect: there is no historical absence data. "
                   "Keepers and defenders need an explicit impact in the absences file.")

    # --- season scorers -----------------------------------------------------------------
    st.subheader("BVB scorers 2026/27")
    bvb = stats[stats.team == FOCUS_TEAM]
    allc = bvb[bvb.competition == "ALL"].sort_values("goals", ascending=False)
    fig = go.Figure()
    order = list(allc.player)[::-1]
    for comp in ("BL1", "UCL", "DFB"):
        d = bvb[bvb.competition == comp].set_index("player").reindex(order)
        fig.add_bar(y=order, x=d.goals.fillna(0), name=COMP_LABEL[comp], orientation="h",
                    marker=dict(color=COMP_COLOR[comp], line=dict(color="#ffffff", width=2)),
                    hovertemplate="%{y}: %{x} goals · " + COMP_LABEL[comp] + "<extra></extra>")
    fig.update_layout(barmode="stack", legend=dict(traceorder="normal"))
    fig.update_xaxes(title="goals", dtick=1)
    tot = allc.set_index("player").reindex(order)
    fig.add_scatter(y=order, x=tot.goals, mode="text", text=[f"  {int(v)}" for v in tot.goals],
                    textposition="middle right", textfont=dict(color=INK2), showlegend=False, hoverinfo="skip")
    a, b = st.columns([3, 2])
    a.plotly_chart(style(fig, 30 * len(order) + 90), width="stretch")
    with b:
        team_goals = int(allc.team_goals.iloc[0]) if len(allc) else 0
        st.metric("BVB goals (all competitions)", team_goals, f"{int(allc.goals.sum())} by named scorers",
                  delta_color="off")
        top = allc.iloc[0] if len(allc) else None
        if top is not None:
            st.metric("Top scorer", top.player, f"{int(top.goals)} goals · {pct(top.share_of_team_goals)} of team",
                      delta_color="off")
        late = int(allc.goals_after_75.sum())
        st.metric("Goals after the 75th minute", late, f"{pct(late / max(1, allc.goals.sum()))} of named goals",
                  delta_color="off")

    st.markdown("**Scoring records** (any club in this season's competitions)")
    c = st.columns([2, 1])
    clubs = sorted(stats.team.unique(), key=lambda t: (t != FOCUS_TEAM, t))
    club = c[0].selectbox("Club", clubs)
    comp = c[1].selectbox("Competition", ["ALL", "BL1", "UCL", "DFB"],
                          format_func=lambda x: "All competitions" if x == "ALL" else COMP_LABEL[x])
    t = stats[(stats.team == club) & (stats.competition == comp)].sort_values("goals", ascending=False)
    sh = shares[shares.team == club].set_index("player_key")["share"]
    t = t.assign(weight=t.player_key.map(sh))
    st.dataframe(
        t[["player", "goals", "penalties", "goals_first_half", "goals_second_half", "goals_after_75", "matches_scored",
           "share_of_team_goals", "weight", "last_goal_utc"]],
        hide_index=True, width="stretch",
        column_config={
            "player": "Player", "goals": "Goals", "penalties": "Pens", "goals_first_half": "1st half",
            "goals_second_half": "2nd half", "goals_after_75": "75'+", "matches_scored": "Games scored in",
            "share_of_team_goals": st.column_config.ProgressColumn("Share of team goals", format="percent",
                                                                   min_value=0, max_value=1),
            "weight": st.column_config.NumberColumn("Weight (400 days)", format="%.3f",
                                                    help="Recency-weighted share used to value an absence"),
            "last_goal_utc": st.column_config.DatetimeColumn("Last goal", format="DD MMM YYYY"),
        },
    )

    # --- absences ------------------------------------------------------------------------
    st.subheader("Absences applied")
    if not applied.empty:
        bvb_teams = sorted(set(bvb_fx.home_team) | set(bvb_fx.away_team), key=lambda t: (t != FOCUS_TEAM, t))
        scope = st.radio("Show", ["BVB and upcoming opponents", "All clubs"], horizontal=True)
        a = applied if scope == "All clubs" else applied[applied.team.isin(bvb_teams)]
        a = a.assign(reason=a.reason.map(lambda r: f"{REASON_ICON.get(r, '')} {r}"),
                     share=a.apply(lambda r: shares[(shares.team == r.team)
                                                    & (shares.player_key == pl.player_key(r.player))].share.sum(),
                                   axis=1))
        st.dataframe(
            a[["team", "player", "status", "reason", "note", "share", "from_date", "until_date", "origin", "source"]],
            hide_index=True, width="stretch",
            column_config={
                "team": "Club", "player": "Player", "status": "Status", "reason": "Reason", "note": "Detail",
                "share": st.column_config.NumberColumn("Scoring weight", format="%.3f",
                                                       help="Share of team goals; 0 = no effect unless an impact "
                                                            "is set in the manual file"),
                "from_date": "Reported", "until_date": "Until", "origin": "Origin", "source": "Source",
            },
        )
        st.caption("Feed entries hold for 14 days after the report unless a newer report for that club drops "
                   "the player. Players without goals (keepers, most defenders) change nothing unless you give "
                   "them an impact in the manual file.")

    st.subheader("Manual corrections")
    raw = pd.read_csv(pl.ABSENCES_PATH, dtype=str).fillna("") if pl.ABSENCES_PATH.exists() else \
        pd.DataFrame(columns=pl.ABSENCE_COLUMNS)
    raw = raw.reindex(columns=pl.ABSENCE_COLUMNS, fill_value="")
    edited = st.data_editor(
        raw, num_rows="dynamic", width="stretch", key="absences_editor",
        column_config={
            "team": st.column_config.TextColumn("Team", required=True),
            "player": st.column_config.TextColumn("Player", required=True),
            "status": st.column_config.SelectboxColumn("Status (fit clears a feed entry)", options=list(pl.STATUSES)),
            "reason": st.column_config.SelectboxColumn("Reason", options=list(pl.REASONS)),
            "from_date": st.column_config.TextColumn("From (YYYY-MM-DD)"),
            "until_date": st.column_config.TextColumn("Until (empty = next 14 days)"),
            "attack_impact": st.column_config.TextColumn("Attack impact 0–0.3 (optional)"),
            "defence_impact": st.column_config.TextColumn("Defence impact 0–0.3 (optional)"),
            "source": st.column_config.TextColumn("Source"),
            "note": st.column_config.TextColumn("Note"),
        },
    )
    if st.button("Save absences", type="primary"):
        problems = []
        for col in ("from_date", "until_date"):
            vals = edited[col].fillna("").astype(str).str.strip()
            bad = vals[(vals != "") & pd.to_datetime(vals, errors="coerce").isna()]
            problems += [f"{col}: '{v}' is not a date" for v in bad]
        for col in ("attack_impact", "defence_impact"):
            vals = pd.to_numeric(edited[col].replace("", None), errors="coerce")
            if ((vals < 0) | (vals > pl.MAX_ADJUSTMENT)).any():
                problems.append(f"{col} must be between 0 and {pl.MAX_ADJUSTMENT}")
        if problems:
            st.error("Not saved: " + "; ".join(problems))
        else:
            pl.ABSENCES_PATH.parent.mkdir(parents=True, exist_ok=True)
            edited[pl.ABSENCE_COLUMNS].to_csv(pl.ABSENCES_PATH, index=False)
            st.success("Saved. Rerun the pipeline (`uv run bvb-predict run`, or POST /pipelines on the "
                       "sidecar) to apply the absences to forecasts and season odds.")

