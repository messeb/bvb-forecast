from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from common import AQUA, BLUE, DRAW, GRID, INK2, ORANGE, load, load_json, page_setup, require_data, style

NAMES = {"ensemble": "Ensemble", "poisson": "Poisson (Dixon-Coles)", "elo": "Elo", "logreg": "Logistic regression",
         "forest": "Random forest", "gbm": "Gradient boosting", "market (pre-match odds)": "Betting market",
         "baseline: home win": "Baseline (base rates)"}


def render() -> None:
    page_setup("performance")
    st.title("Model performance")
    if not require_data():
        return
    metrics, calib, imp = load("backtest_metrics"), load("calibration"), load("feature_importance")
    weights = load_json("run_manifest.json").get("ensemble_weights", {})
    st.markdown(
        "Season-level walk-forward evaluation, following the playbook's rule that honest evaluation matters more "
        "than model complexity: models are trained on **2024/25**, the ensemble weights are tuned on **2025/26** "
        "(validation), and the **2026/27** season to date is the untouched test set. Poisson features are refit "
        "weekly, so every prediction only uses matches played before it. Lower is better for log loss, Brier "
        "score and RPS.")
    c = st.columns(3)
    splits = sorted(metrics.split.unique(), key=lambda x: (not x.startswith("test"), x))
    split = c[0].selectbox("Split", splits)
    segment = c[1].selectbox("Segment", list(dict.fromkeys(metrics.segment)))
    metric = c[2].selectbox("Metric", ["log_loss", "rps", "brier", "accuracy"],
                            format_func=lambda m: {"log_loss": "Log loss", "rps": "Ranked probability score",
                                                   "brier": "Brier score", "accuracy": "Accuracy"}[m])
    m = metrics[(metrics.split == split) & (metrics.segment == segment)].copy()
    m["Model"] = m.model.map(NAMES).fillna(m.model)
    asc = metric != "accuracy"
    m = m.sort_values(metric, ascending=asc)
    colors = [ORANGE if x == "Betting market" else BLUE if x == "Ensemble" else DRAW for x in m.Model]
    fig = go.Figure(go.Bar(x=m[metric], y=m.Model, orientation="h", marker=dict(color=colors, cornerradius=4),
                           text=m[metric].map(lambda v: f"{v:.3f}"), textposition="outside",
                           textfont=dict(color=INK2), hovertemplate="%{y}: %{x:.4f}<extra></extra>"))
    lo, hi = m[metric].min(), m[metric].max()
    pad = (hi - lo) * 0.6 + 1e-3
    fig.update_xaxes(range=[max(0, lo - pad), hi + pad / 2])
    fig.update_yaxes(autorange="reversed")
    st.plotly_chart(style(fig, 60 + 36 * len(m), legend=False), width="stretch")
    st.caption(f"n = {int(m.n.iloc[0])} matches. Blue = ensemble, orange = betting market (only where odds exist), "
               "gray = components and baseline. The x-axis is zoomed to the range of the scores.")
    st.dataframe(m[["Model", "n", "log_loss", "brier", "rps", "accuracy"]], hide_index=True, width="stretch",
                 column_config={k: st.column_config.NumberColumn(format="%.4f") for k in
                                ("log_loss", "brier", "rps", "accuracy")})

    a, b = st.columns(2)
    with a:
        st.subheader("Calibration")
        fig = go.Figure()
        fig.add_scatter(x=[0, 1], y=[0, 1], mode="lines", line=dict(color=GRID, width=2), name="perfect",
                        hoverinfo="skip")
        for out, name, color in (("H", "Home win", BLUE), ("D", "Draw", DRAW), ("A", "Away win", ORANGE)):
            c_ = calib[(calib.outcome == out) & (calib.n >= 20)]
            fig.add_scatter(x=c_.predicted, y=c_.observed, mode="lines+markers", name=name,
                            line=dict(color=color, width=2), marker=dict(size=9, line=dict(color="#ffffff", width=2)),
                            customdata=c_.n, hovertemplate=name + ": predicted %{x:.0%}, observed %{y:.0%} "
                                                                  "(n=%{customdata})<extra></extra>")
        fig.update_xaxes(title="predicted probability", tickformat=".0%", range=[0, 0.9])
        fig.update_yaxes(title="observed frequency", tickformat=".0%", range=[0, 0.9])
        st.plotly_chart(style(fig, 380), width="stretch")
        st.caption("Ensemble, validation + test seasons, all competitions (bins with ≥ 20 matches). "
                   "Points on the diagonal mean a 40% forecast wins 40% of the time.")
    with b:
        st.subheader("What drives the forecast")
        top = imp.head(15).iloc[::-1]
        fig = go.Figure(go.Bar(x=top.importance, y=top.feature, orientation="h",
                               marker=dict(color=AQUA, cornerradius=4),
                               error_x=dict(type="data", array=top["std"], color=INK2, thickness=1),
                               hovertemplate="%{y}: +%{x:.4f} log loss when shuffled<extra></extra>"))
        fig.update_xaxes(title="log-loss increase when the feature is shuffled")
        st.plotly_chart(style(fig, 380, legend=False), width="stretch")
        st.caption("Permutation importance of the gradient-boosting model on the test season. Rating differences "
                   "(Poisson, Elo) dominate, as the playbook predicts; shots-on-target form adds signal.")

    st.subheader("Ensemble weights")
    if weights:
        w = pd.DataFrame({"Model": [NAMES.get(k, k) for k in weights], "Weight": list(weights.values())})
        st.dataframe(w, hide_index=True, column_config={"Weight": st.column_config.ProgressColumn(
            format="%.2f", min_value=0, max_value=1)})
    st.info("Reading the numbers: draws are hard to predict, so even a good model rarely exceeds ~55% accuracy. "
            "The betting market is the strongest benchmark - it already prices in information the model lacks "
            "(line-ups, injuries). Beating the market is not the goal here; being close to it with transparent, "
            "explainable inputs is.")
