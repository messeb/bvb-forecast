"""Shared data access, styling and chart helpers for the Streamlit app."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bvb_predict import metadb  # noqa: E402
from bvb_predict.config import COMPETITION_NAMES, CURATED_DIR, FOCUS_TEAM  # noqa: E402
from bvb_predict.models.poisson import market_probs, score_matrix, top_scores  # noqa: E402
from bvb_predict.teams import short  # noqa: E402

# Reference palette (dataviz skill): categorical slots, status, chrome.
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
WIN, DRAW, LOSS = "#0aac23", "#9c9c9c", "#dc3c3d"  # status good / neutral / critical
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
SEQ_BLUE = [[0, "#f4f9ff"], [0.15, "#cce3fd"], [0.35, "#84b9f3"], [0.6, "#338ced"], [0.8, "#1b64be"],
            [1, "#0e3d7e"]]
COMP_LABEL = {"BL1": "Bundesliga", "DFB": "DFB-Pokal", "UCL": "Champions League"}
FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif'


def page_setup(title: str) -> None:
    metadb.log_activity("streamlit", "page_view", title)


@st.cache_data(show_spinner=False)
def load(name: str) -> pd.DataFrame:
    path = CURATED_DIR / f"{name}.csv"
    if not path.exists():
        return pd.DataFrame()
    df = pd.read_csv(path, low_memory=False)
    for col in ("kickoff_utc",):
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
    return df


@st.cache_data(show_spinner=False)
def load_json(name: str) -> dict:
    path = CURATED_DIR / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def require_data() -> bool:
    if not (CURATED_DIR / "predictions.csv").exists():
        st.error("No published data found. Run `python -m bvb_predict.pipeline run` first.")
        return False
    return True


def style(fig: go.Figure, height: int = 320, legend: bool = True) -> go.Figure:
    fig.update_layout(
        height=height, margin=dict(l=8, r=8, t=36, b=8), font=dict(family=FONT, color=INK, size=13),
        paper_bgcolor="#ffffff", plot_bgcolor="#ffffff", showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font=dict(color=INK2)),
        hoverlabel=dict(bgcolor="#ffffff", font=dict(family=FONT, color=INK)),
    )
    fig.update_xaxes(gridcolor=GRID, linecolor=AXIS, zeroline=False, tickfont=dict(color=INK2))
    fig.update_yaxes(gridcolor=GRID, linecolor=AXIS, zeroline=False, tickfont=dict(color=INK2))
    return fig


def pct(x: float, digits: int = 0) -> str:
    return "–" if pd.isna(x) else f"{x * 100:.{digits}f}%"


def bvb_view(pred_row: pd.Series) -> dict:
    """Win/draw/loss and goals from BVB's perspective for a prediction row."""
    home = pred_row["home_team"] == FOCUS_TEAM
    return {
        "opponent": pred_row["away_team"] if home else pred_row["home_team"],
        "venue": "N" if pred_row.get("neutral", False) else ("H" if home else "A"),
        "p_win": pred_row["p_home"] if home else pred_row["p_away"],
        "p_draw": pred_row["p_draw"],
        "p_loss": pred_row["p_away"] if home else pred_row["p_home"],
        "xg_for": pred_row["lam_home"] if home else pred_row["lam_away"],
        "xg_against": pred_row["lam_away"] if home else pred_row["lam_home"],
    }


def wdl_bar(rows: pd.DataFrame, label_col: str, height: int | None = None) -> go.Figure:
    """100% horizontal bars (tall segmented bar form) for win/draw/loss."""
    fig = go.Figure()
    for col, name, color, txt in (("p_win", "Win", WIN, "#ffffff"), ("p_draw", "Draw", DRAW, "#ffffff"),
                                  ("p_loss", "Loss", LOSS, "#ffffff")):
        fig.add_bar(
            y=rows[label_col], x=rows[col], name=name, orientation="h", marker=dict(color=color,
                                                                                  line=dict(color="#ffffff", width=2)),
            text=[f"{v:.0%}" if v >= 0.08 else "" for v in rows[col]], textposition="inside",
            insidetextanchor="middle", textfont=dict(color=txt),
            hovertemplate="%{y}<br>" + name + ": %{x:.1%}<extra></extra>",
        )
    fig.update_layout(barmode="stack", xaxis=dict(tickformat=".0%", range=[0, 1]),
                      yaxis=dict(autorange="reversed"))
    return style(fig, height or max(140, 34 * len(rows) + 70))


def score_heatmap(matrix: np.ndarray, home: str, away: str, max_goals: int = 6) -> go.Figure:
    m = matrix[: max_goals + 1, : max_goals + 1]
    fig = go.Figure(go.Heatmap(
        z=m, x=list(range(max_goals + 1)), y=list(range(max_goals + 1)), colorscale=SEQ_BLUE,
        text=[[f"{v:.1%}" for v in row] for row in m], texttemplate="%{text}",
        textfont=dict(size=11), xgap=2, ygap=2, showscale=False,
        hovertemplate=f"{short(home)} %{{y}} : %{{x}} {short(away)}<br>p = %{{z:.2%}}<extra></extra>",
    ))
    fig.update_xaxes(title=f"{short(away)} goals", side="top", dtick=1)
    fig.update_yaxes(title=f"{short(home)} goals", autorange="reversed", dtick=1)
    return style(fig, 340, legend=False)


def poisson_lambdas(params: dict, home: str, away: str, neutral: bool) -> tuple[float, float]:
    p = params["poisson"]
    lg = p["team_league"]

    def rate(att_team, def_team, at_home):
        z = p["intercept"] + (p["home"] if at_home and not neutral else 0.0)
        z += p["attack"].get(att_team, 0.0) + p["defence"].get(def_team, 0.0)
        z += p["league_attack"].get(lg.get(att_team, "OTHER"), 0.0)
        z += p["league_defence"].get(lg.get(def_team, "OTHER"), 0.0)
        return float(np.exp(z))

    return rate(home, away, True), rate(away, home, False)


__all__ = [
    "COMPETITION_NAMES", "COMP_LABEL", "FOCUS_TEAM", "market_probs", "score_matrix", "top_scores", "short",
    "load", "load_json", "style", "pct", "bvb_view", "wdl_bar", "score_heatmap", "poisson_lambdas",
    "page_setup", "require_data", "metadb",
]
