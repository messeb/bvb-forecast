# Methods

[← back to the README](../../README.md)

The pipeline (`uv run bvb-predict run`) runs these steps in order. Each page explains one of them.

| Step | Page | Code |
|---|---|---|
| 1. Ingest and transform | [Data sources](../data-sources.md) | `sources/`, `transform.py`, `teams.py` |
| 2. Features | [Features](features.md) | `features.py` |
| 3. Match models and ensemble | [Match models](match-models.md) | `models/poisson.py`, `models/classifiers.py`, `modeling.py` |
| 4. Walk-forward backtest | [Evaluation](evaluation.md) | `modeling.py`, `evaluation.py` |
| 5. Players and absences | [Players & absences](players-and-absences.md) | `players.py`, `sources/apifootball.py` |
| 6. Season simulation | [Season simulation](season-simulation.md) | `simulation.py` |
| 7. Publish and check | [Data product](data-product.md) | `pipeline.py`, `quality.py`, `metadb.py`, `sidecar.py` |

Principles that run through all of them:

* **No leakage.** Every feature and every prediction uses only matches before kick-off; the Poisson
  model is refit weekly in the backtest.
* **Probabilities, not picks.** Every model outputs win/draw/loss probabilities and is scored with
  proper scoring rules (log loss, Brier, RPS), with calibration checked.
* **Honest benchmarks.** Fixed base rates and the betting market.
* **Simple, explainable models first.** A Poisson team-strength model and an Elo rating carry most of
  the signal; tree ensembles add a little on top.
