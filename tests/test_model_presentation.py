"""Model presentation: paired bootstrap, per-match log loss, accuracy table and blend weights (no network)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from bvb_predict import evaluation, readme


def test_paired_bootstrap_interval_covers_the_mean_and_shrinks_with_more_matches():
    rng = np.random.default_rng(1)
    small = rng.normal(0.02, 0.2, 50)
    large = rng.normal(0.02, 0.2, 5000)
    m_s, lo_s, hi_s = evaluation.paired_bootstrap(small)
    m_l, lo_l, hi_l = evaluation.paired_bootstrap(large)
    assert lo_s <= m_s <= hi_s and lo_l <= m_l <= hi_l
    assert (hi_l - lo_l) < (hi_s - lo_s)


def test_paired_bootstrap_is_reproducible_and_handles_no_matches():
    diff = np.array([0.1, -0.05, 0.02, 0.07])
    assert evaluation.paired_bootstrap(diff) == evaluation.paired_bootstrap(diff)
    mean, lo, hi = evaluation.paired_bootstrap(np.array([]))
    assert np.isnan(mean) and np.isnan(lo) and np.isnan(hi)


def test_per_match_log_loss_reads_the_probability_of_the_actual_result():
    bp = pd.DataFrame({"result": ["H", "D", "A"],
                       "p_m_home": [0.5, 0.2, 0.1], "p_m_draw": [0.3, 0.6, 0.2], "p_m_away": [0.2, 0.2, 0.7]})
    ll = readme.per_match_log_loss(bp, "m")
    np.testing.assert_allclose(ll, -np.log([0.5, 0.6, 0.7]))


def _backtest_frames(tmp_path):
    metrics = pd.DataFrame([
        {"split": "test 2026/27", "segment": "all", "model": "ensemble", "n": 4, "log_loss": 0.95,
         "brier": 0, "rps": 0, "accuracy": 0},
        {"split": "test 2026/27", "segment": "all", "model": "logreg", "n": 4, "log_loss": 0.93,
         "brier": 0, "rps": 0, "accuracy": 0},
        {"split": "test 2026/27", "segment": "all", "model": "elo", "n": 4, "log_loss": 0.97,
         "brier": 0, "rps": 0, "accuracy": 0},
        {"split": "test 2026/27", "segment": "all", "model": "baseline: home win", "n": 4, "log_loss": 1.06,
         "brier": 0, "rps": 0, "accuracy": 0},
        {"split": "test 2026/27", "segment": "all", "model": "market (pre-match odds)", "n": 4, "log_loss": 0.92,
         "brier": 0, "rps": 0, "accuracy": 0},
        {"split": "test 2026/27", "segment": "with market odds", "model": "ensemble", "n": 4, "log_loss": 0.95,
         "brier": 0, "rps": 0, "accuracy": 0},
        {"split": "test 2026/27", "segment": "with market odds", "model": "market (pre-match odds)", "n": 4,
         "log_loss": 0.92, "brier": 0, "rps": 0, "accuracy": 0},
    ])
    metrics.to_csv(tmp_path / "backtest_metrics.csv", index=False)
    rows = []
    for i, (res, pe, pl, pl2) in enumerate([("H", 0.6, 0.5, 0.55), ("D", 0.3, 0.2, 0.25),
                                            ("A", 0.1, 0.3, 0.2), ("H", 0.5, 0.6, 0.5)]):
        rows.append({"split": "test 2026/27", "result": res, "competition": "BL1",
                     "p_ensemble_home": pe, "p_ensemble_draw": 0.2, "p_ensemble_away": 0.2,
                     "p_logreg_home": pl, "p_logreg_draw": 0.2, "p_logreg_away": 0.2,
                     "p_elo_home": pl2, "p_elo_draw": 0.2, "p_elo_away": 0.2,
                     "p_forest_home": 0.4, "p_forest_draw": 0.3, "p_forest_away": 0.3,
                     "p_gbm_home": 0.4, "p_gbm_draw": 0.3, "p_gbm_away": 0.3,
                     "p_poisson_home": 0.4, "p_poisson_draw": 0.3, "p_poisson_away": 0.3})
    pd.DataFrame(rows).to_csv(tmp_path / "backtest_predictions.csv", index=False)
    return tmp_path


def test_accuracy_table_has_blend_bookmakers_base_and_single_models(tmp_path):
    curated = _backtest_frames(tmp_path)
    text = "\n".join(readme.backtest_lines(curated))
    header = [line for line in text.splitlines() if line.startswith("| Segment")][0]
    for col in ("Blend", "Bookmakers", "Base rates", "Elo", "Logistic reg.", "Random forest", "Gradient boost.",
                "Goals model"):
        assert col in header
    all_row = [line for line in text.splitlines() if line.startswith("| All matches")][0]
    assert "**0.920**" in all_row and "**0.930**" not in all_row  # best value of the row is the one in bold
    assert "On the 4 Bundesliga" in text  # the interval names the set of matches it uses


def test_weights_line_names_models_and_flags_zero_weight(tmp_path):
    (tmp_path / "model_params.json").write_text(json.dumps({"ensemble_weights": {
        "poisson": 0.2, "elo": 0.1, "logreg": 0.0, "forest": 0.5, "gbm": 0.2}}), encoding="utf-8")
    line = readme.weights_line(tmp_path)
    assert "goals model 0.20" in line and "logistic regression 0.00" in line
    assert "Logistic regression gets no weight in this run." in line


def test_weights_line_is_empty_without_params(tmp_path):
    assert readme.weights_line(tmp_path) == ""
