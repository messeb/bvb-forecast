# Copilot instructions

## Project overview

BVB Forecast is a data product. It forecasts every Borussia Dortmund match of the 2026/27 season (Bundesliga,
DFB-Pokal, Champions League) and simulates the season tables. A daily pipeline publishes CSV files to
`data/curated/`, checked against data contracts in `data_product/contracts/`. A Streamlit app and a gameday PDF
read those files.

## Tech stack

- Language: Python 3.14 (`.python-version`; `requires-python >= 3.12`)
- Package and environment manager: uv (`uv sync --locked`, `uv run ...`)
- Core libraries: pandas, numpy, scipy, scikit-learn, networkx, requests, pyyaml
- App and charts: Streamlit, Plotly
- Optional: Playwright for the gameday PDF (`--group pdf`)
- Tests: pytest, in `tests/`

## Code conventions

- Source lives in `src/bvb_predict/`; the Streamlit app in `app/` (one module per page in `app/views/`).
- Paths, season numbers, feed mappings and model hyperparameters belong in `config.py`. Do not repeat them.
- Keep modules focused on one step of the pipeline (see `docs/ARCHITECTURE.md`).
- Probabilities are the output of every model. Tips are derived from probabilities, never the reverse.
- No look-ahead: a forecast may use only matches finished before its kickoff. Respect `as_of`.

## Do not edit

- `data/curated/`, `docs/HISTORY.md` and the `<!-- generated:... -->` blocks in `README.md` are written by the
  pipeline (`src/bvb_predict/readme.py`). Change the code that generates them instead.
- `uv.lock` changes only through `uv lock` or `uv add`, never by hand.

## Testing

- Framework: pytest
- Run tests with: `uv run pytest`
- Contract checks: `uv run bvb-predict quality` (offline, reads `data_product/contracts/`)

## Important context

- The daily GitHub Actions job commits generated data to `main` at 11:00 Berlin time.
- API-Football (injury feed) needs `API_FOOTBALL_KEY`; tests and the app do not.
- Upstream sources: OpenLigaDB (results and scorers), football-data.co.uk (shots, odds, foreign leagues),
  API-Football (injuries). Their terms apply to the data.
- The product is statistical and for learning. It is not betting advice.
