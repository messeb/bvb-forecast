# Evaluation

[← Methods](README.md)

## Splits

Season-level walk-forward, never shuffled:

| Split | Season | Use |
|---|---|---|
| Train | 2024/25 (2023/24 only as history for ratings and form) | Fit the classifiers |
| Validation | 2025/26 | Tune hyperparameters and ensemble weights |
| Test | 2026/27 to date | Classifiers refit on train + validation; scored only, never used for any choice |

The Poisson component is **refit every week** and predicts only the following week, so each backtest
prediction uses only matches that were already played.

## Metrics

* **Log loss** (main metric): punishes confident mistakes.
* **Brier score** and **ranked probability score (RPS)**, which respects the order win > draw > loss.
* **Accuracy**, for reference only.
* **Calibration**: predicted vs observed frequency in ten probability bins (app: *Model performance*).

## Benchmarks

* **Base rates**: a fixed 46% / 25% / 29% home / draw / away for every match (labelled
  "baseline: home win" in `backtest_metrics.csv`).
* **Betting market**: average pre-match odds from football-data.co.uk, overround removed. This is the
  bar to reach; a public-data model without line-ups usually stays slightly behind it.

## Segments

Every metric is reported for all matches, matches with odds, Bundesliga, DFB-Pokal, Champions League
and BVB matches, per split and per model (`backtest_metrics.csv`). Per-match test predictions are
published in `backtest_predictions.csv`.

## Not evaluated

The absence adjustment and the anytime-scorer odds are heuristics without historical absence data to
backtest them; the knockout bracket simulation has no completed season in the new format to compare with.
