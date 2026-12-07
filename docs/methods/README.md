# Methods

[← back to the README](../../README.md)

`uv run bvb-predict run` runs seven steps. Each page explains one step in plain words, with the formulas
and the settings used.

```mermaid
flowchart LR
  S[Sources] --> I[1 Ingest] --> F[2 Features] --> M[3 Match models] --> A[5 Absences]
  M --> E[4 Backtest]
  A --> T[Tips]
  A --> SIM[6 Season simulation]
  T --> P[7 Publish and check]
  SIM --> P
  E --> P
```

| Step | What it does | Page | Code |
|---|---|---|---|
| 1. Ingest | Download results, fixtures, odds and injuries; one name per club | [Data sources](../data-sources.md) | `sources/`, `transform.py`, `teams.py` |
| 2. Features | Describe each team before kickoff: ratings, form, rest | [Features](features.md) | `features.py` |
| 3. Match models | Five models give win / draw / loss; blended into one forecast | [Match models](match-models.md) | `models/`, `modeling.py`, `tips.py` |
| 4. Backtest | Score past forecasts against results and the betting market | [Evaluation](evaluation.md) | `modeling.py`, `evaluation.py` |
| 5. Players & absences | Who scores, who is missing, and what that changes | [Players & absences](players-and-absences.md) | `players.py`, `sources/apifootball.py` |
| 6. Season simulation | Play the rest of the season 10,000 times | [Season simulation](season-simulation.md) | `simulation.py` |
| 7. Publish & check | Write the outputs and check them against their contracts | [Data product](data-product.md) | `pipeline.py`, `quality.py`, `metadb.py`, `sidecar.py` |

## Ground rules

* **No look-ahead.** A forecast uses only matches played before its kickoff.
* **Probabilities, not picks.** Every model gives win / draw / loss chances. They are scored with log loss,
  which punishes confident mistakes.
* **Fair benchmarks.** Fixed base rates (the floor) and the bookmakers' odds (the bar).
* **Simple first.** A goals model and Elo carry most of the signal. Tree models add a little on top.
