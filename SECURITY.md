# Security Policy

## Supported versions

Only the `main` branch receives fixes. The published data and app are rebuilt from it every day.

| Version        | Supported |
|----------------|-----------|
| `main` (latest)| ✅        |
| anything else  | ❌        |

## Reporting a vulnerability

**Please do not open a public issue for a security problem.**

Report it privately with [GitHub private vulnerability reporting](https://github.com/messeb/bvb-forecast/security/advisories/new).

Include, if you can:

* what the issue is and where it lives (file, endpoint or workflow)
* steps or a proof of concept to reproduce it
* the impact you expect

The areas most worth a look are:

* the sidecar HTTP server (`src/bvb_predict/sidecar.py`), which can start pipeline runs via `POST /pipelines`
* the GitHub Actions workflow (`.github/workflows/update.yml`), which holds the `API_FOOTBALL_KEY` secret and has
  write access to `main` and releases

## What to expect

* Acknowledgement within 7 days.
* An assessment and, where confirmed, a fix on `main` as soon as practical. Critical issues are a priority.
* Credit in the advisory, if you want it.

## Out of scope

* Accuracy of the forecasts. A wrong prediction is a model issue, not a security issue; open a normal issue.
* Problems in the upstream data sources (OpenLigaDB, football-data.co.uk, API-Football). Report those to the providers.
