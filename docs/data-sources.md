# Data sources

[← back to the README](../README.md)

Every source is an **input port** of the data product (`data_product/odps.yaml`). The adapters live in
`src/bvb_predict/sources/`, cache raw responses under `data/raw/` (not committed), and refresh the current
season on every run. All club names are mapped to one canonical spelling in `src/bvb_predict/teams.py`.

| Source | API / files | Key needed | Used for |
|---|---|---|---|
| [OpenLigaDB](https://www.openligadb.de) | `https://api.openligadb.de/getmatchdata/{shortcut}/{season}` (JSON) | no | Fixtures, results, extra time, penalties and **goal scorers** for Bundesliga, 2. Bundesliga, DFB-Pokal and Champions League |
| [football-data.co.uk](https://www.football-data.co.uk/data.php) | `https://football-data.co.uk/mmz4281/{yyyy}/{div}.csv`, `https://football-data.co.uk/fixtures.csv` (CSV) | no | Shots, shots on target, corners, xG (from 2026/27), 1X2 betting odds; results of 10 foreign top divisions |
| [API-Football](https://www.api-football.com/documentation-v3) | `https://v3.football.api-sports.io/injuries?date=YYYY-MM-DD` (JSON) | **yes** (free plan) | Players reported missing or doubtful per fixture |
| `data/manual/absences.csv` | CSV in the repository | no | Manual corrections and additions to the absence feed |

## OpenLigaDB

* **API:** <https://api.openligadb.de> ([Swagger](https://api.openligadb.de/index.html)), community-maintained,
  no key, no documented rate limit. The pipeline makes one request per competition and season.
* **Competitions and seasons:** `bl1`, `bl2`, `dfb` and the UCL feed (`champion1` for 2023/24, `ucl24` for
  2024/25, `ucl` from 2025/26) for the seasons 2023/24 to 2026/27. The UCL shortcut changes almost every
  year, so the mapping is explicit in `OPENLIGADB_FEEDS` (`src/bvb_predict/config.py`).
* **Goal events:** `goalGetterName`, `matchMinute`, `isPenalty`, `isOwnGoal`, `isOvertime`. The scoring
  side is derived from the running score; penalty-shootout kicks (listed as goals) are flagged and excluded.
* **Quirks:** three spellings for Shakhtar, two ids for Atlético; shoot-out results are part of the final
  score and are split off.
* **Why not kicker.de?** OpenLigaDB carries the same results kicker.de publishes. kicker.de answers
  automated clients with a captcha (DataDome), so it is not scraped.

## football-data.co.uk

* **Files:** one CSV per division and season under `mmz4281/{yyyy}/` (for example
  [`2627/D1.csv`](https://football-data.co.uk/mmz4281/2627/D1.csv)), plus `fixtures.csv` for upcoming
  matches. Column notes: [notes.txt](https://www.football-data.co.uk/notes.txt).
* **German divisions** `D1`, `D2`: shots (`HS`, `AS`), shots on target (`HST`, `AST`), corners, xG,
  and the average and maximum pre-match 1X2 odds, which are the **market benchmark**.
* **Foreign divisions** `E0` (Premier League), `SP1`, `I1`, `F1`, `N1`, `P1`, `B1`, `T1`, `G1`, `SC0`:
  results only. They rate BVB's European opponents from 30+ domestic matches instead of 6–10 UCL games.
* Matched to OpenLigaDB by date and canonical team names.

## API-Football (injuries)

* **Endpoint:** [`GET /injuries?date=YYYY-MM-DD`](https://www.api-football.com/documentation-v3#tag/Injuries)
  on `https://v3.football.api-sports.io`, header `x-apisports-key`.
* **Free plan limits:** 100 requests a day; `date` only from yesterday to tomorrow; seasons 2022–2024
  when filtering by league or team. Each run therefore fetches three days (3 requests) and caches them in
  `data/raw/apifootball/`. **Run the pipeline daily** so that each team's latest report stays current;
  the GitHub workflow [`update.yml`](../.github/workflows/update.yml) does this every morning.
* **Mapping:** "Missing Fixture" → `out`, "Questionable" → `doubtful`; reasons are mapped to injury,
  suspension, illness, personal, other. "Coach's decision", "Inactive" and "Lack of match fitness" are skipped
  (selection, not availability). Team names go through an alias table and a fuzzy match (cutoff 0.85).
* **Without a key** the feed is skipped with a log line, and only the manual file is used.

### API key setup

1. Create a free account at [dashboard.api-football.com](https://dashboard.api-football.com/register)
   and copy the key from the dashboard.
2. Provide it to the pipeline in one of two ways:
   * **Locally:** `export API_FOOTBALL_KEY=...` before `uv run bvb-predict run`. Do not commit the key;
     the repository has no `.env` file on purpose.
   * **GitHub Actions** (the daily [`update.yml`](../.github/workflows/update.yml) workflow): add it as a
     repository secret named `API_FOOTBALL_KEY` (Settings → Secrets and variables → Actions → New repository
     secret). Without it the workflow still runs, with a warning, and applies only the manual absences.
   * **Claude Code on the web:** store the key as a network secret for the host `v3.football.api-sports.io`
     in the environment settings. The proxy injects the header, so the code sends a placeholder
     (`proxy-injected`) and never sees the key.
3. Check: the run log shows `absences: N manual + M feed -> K applied`, and `run_manifest.json`
   records the counts under `absences`.

## Manual absences (`data/manual/absences.csv`)

Columns: `team, player, status (out | doubtful | fit), reason, from_date, until_date, attack_impact,
defence_impact, source, note`. A manual row overrides a feed row for the same team and player:
set an end date, an explicit impact for keepers and defenders (0–0.3), or `fit` to clear an entry.
The file has its own contract (`data_product/contracts/absences.odcs.yaml`) and is checked on every run.
It can also be edited on the app's *Players & absences* page.

## Sources evaluated but not used

Checked during the search for an automatic absence feed. None offered injury or missing-player data on a
free plan the pipeline could use, so API-Football's free tier plus the manual file is the current setup.

* [football-data.org](https://www.football-data.org): see this
  [survey of public football APIs](https://dev.to/leomarsh886/a-survey-of-public-apis-for-building-a-football-live-score-site-in-2026-part-3-football-data-api-16hi)
* [Sportmonks Bundesliga API](https://sportmonks.com/football-api/bundesliga-api)
* [TheStatsAPI injuries](https://www.thestatsapi.com/docs/api-reference/teams/injuries)
* [Enetpulse](https://enetpulse.com/?p=17126), [Football Feeds](https://footballfeeds.com),
  [Broadage missing players](https://developers.broadage.com/soccer-api/missing-players-list) (commercial feeds)
* [API Ninjas Bundesliga](https://api-ninjas.com/api/bundesliga)
* [kicker.de](https://www.kicker.de): captcha for automated clients (see above)

A community guide to the API-Football endpoints:
[API_Football_Endpoint_Guide.md](https://github.com/marc4data/world-cup-2026/blob/main/docs/API_Football_Endpoint_Guide.md).
