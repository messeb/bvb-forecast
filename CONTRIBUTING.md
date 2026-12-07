# Contributing to BVB Forecast

Thanks for looking at the project. Bug reports, data-quality findings, model ideas and documentation fixes are
all welcome.

Before you start, read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for how the pipeline fits together and
[docs/methods](docs/methods/README.md) for what each model does and why.

## Development setup

Requirements: [uv](https://docs.astral.sh/uv/) (it installs the Python version from `.python-version`).

```bash
uv sync                    # create .venv and install the locked dependencies
uv run pytest              # run the test suite (a few seconds)
uv run streamlit run app/streamlit_app.py   # the app, on the published data
```

The gameday PDF needs the optional `pdf` group: `uv sync --group pdf`, then `uv run --group pdf bvb-predict gameday`.

The injury feed needs an API-Football key in the environment variable `API_FOOTBALL_KEY` (see
[data sources](docs/data-sources.md#api-key-setup)). Tests and the app do not need it.

## Project layout

See the [layout section of the README](README.md#project-layout) and the [architecture overview](docs/ARCHITECTURE.md).

## Before you open a pull request

1. `uv run pytest` passes.
2. New behaviour has a test in `tests/`. Bug fixes get a regression test that fails without the fix.
3. Changed outputs still satisfy their contracts: `uv run bvb-predict quality` must report no new failures.
4. Documentation that describes a method, a column or a contract is updated in the same pull request.
5. If you changed data or the code that writes the README, run `uv run bvb-predict card` and commit the
   regenerated README and `docs/` together with the data. CI fails when they disagree.

## Things to know before changing data or generated files

* **`data/curated/`, `docs/HISTORY.md` and the generated blocks of `README.md`** (between
  `<!-- generated:… -->` markers) are written by the pipeline. Do not hand-edit them: changes are overwritten on
  the next run. Change the code in `src/bvb_predict/readme.py` or the pipeline, then regenerate with
  `uv run bvb-predict run` (or `uv run bvb-predict card` for the README and history only).
* **The daily workflow commits to `main`.** [Update forecasts](.github/workflows/update.yml) runs every day at
  11:00 Berlin time and pushes the regenerated data. Keep data changes out of feature branches unless the change is
  the data itself. If a pull request touches `data/curated/`, expect a rebase.
* **Contracts are the interface.** Changing a column in `data/curated/` means changing its ODCS contract in
  `data_product/contracts/` and bumping its `version`. Say in the pull request description what changed for consumers.
* **Model changes need evidence.** Show the effect on the backtest (`data/curated/backtest_metrics.csv`, log loss) and
  do not tune on the 2026/27 matches shown in the README's accuracy table.

## Commit messages and pull requests

* Use short imperative subjects, for example `Fix Elo update for promoted clubs`. The existing history follows this style.
* One logical change per pull request. A PR template is provided; fill it in.
* CI (`.github/workflows/ci.yml`) must be green before merge.

## Reporting issues

* **Bug:** use the bug report form. Include the command, the output and the commit or `run_manifest.json` `as_of`.
* **Data that looks wrong:** say which source row or published file, and what you expected. Most data errors come
  from upstream sources; the [data sources](docs/data-sources.md) page explains each one.
* **Security problems:** do not open a public issue. See [SECURITY.md](SECURITY.md).

By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).
