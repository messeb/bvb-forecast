# Data sources

[← back to the README](../README.md)

**In short:** three public sources. OpenLigaDB gives the results and goal scorers, football-data.co.uk gives
shots, odds and foreign leagues, and API-Football gives the injury lists. Each one is an **input port** in
`data_product/odps.yaml`.

The adapters live in `src/bvb_predict/sources/`. They cache raw responses in `data/raw/` (not committed)
and refresh the current season on every run. `src/bvb_predict/teams.py` maps every club to one name.

| Source | Access | Key | Used for |
|---|---|---|---|
| [OpenLigaDB](https://www.openligadb.de) | `api.openligadb.de/getmatchdata/{league}/{season}` (JSON) | no | Fixtures, results, extra time, penalties, **goal scorers**: Bundesliga, 2. Bundesliga, DFB-Pokal, Champions League |
| [football-data.co.uk](https://www.football-data.co.uk/data.php) | `football-data.co.uk/mmz4281/{yyyy}/{div}.csv`, `fixtures.csv` | no | Shots, corners, xG (from 2026/27), betting odds; results of 10 foreign top leagues |
| [API-Football](https://www.api-football.com/documentation-v3) | `v3.football.api-sports.io/injuries?date=YYYY-MM-DD` (JSON) | **yes** (free plan) | Players missing or doubtful per match |

## OpenLigaDB

* Open API ([Swagger](https://api.openligadb.de/index.html)), no key. One request per competition and season,
  seasons 2023/24 to 2026/27.
* The Champions League shortcut changes almost every year (`champion1`, `ucl24`, `ucl`), so it is listed per
  season in `OPENLIGADB_FEEDS` (`config.py`).
* **Goal events:** scorer, minute, penalty, own goal, extra time. The scoring team is read from the running
  score. Penalty shoot-out kicks are listed as goals there and are removed.
* **Quirks:** three spellings for Shakhtar, two ids for Atlético; shoot-out goals are part of the final score
  and are split off.
* **Why not kicker.de?** OpenLigaDB has the same results, and kicker.de blocks automated clients with a
  captcha, so it is not scraped.

## football-data.co.uk

* One CSV per league and season (for example [`2627/D1.csv`](https://football-data.co.uk/mmz4281/2627/D1.csv)),
  plus `fixtures.csv` for upcoming matches. Column guide: [notes.txt](https://www.football-data.co.uk/notes.txt).
* **German leagues** (`D1`, `D2`): shots, shots on target, corners, xG and the average pre-match odds (the
  **market benchmark**).
* **Foreign leagues** (`E0`, `SP1`, `I1`, `F1`, `N1`, `P1`, `B1`, `T1`, `G1`, `SC0`): results only. They
  rate BVB's European opponents from 30+ league matches instead of 6–10 Champions League games.
* Rows are matched to OpenLigaDB by date and team names.
* **Implausible rows are cleaned:** if a row's statistics contradict each other (more shots on target than
  shots, or xG outside 0–10), its shots, corners and xG are blanked and a warning is logged. The result and
  odds stay. Example: Atromitos–AEK (`G1`, 16 Dec 2026) was published with 14/19 shots on target from 1/6
  shots and xG 10.0/11.0.

## API-Football (injuries)

* Endpoint [`GET /injuries?date=YYYY-MM-DD`](https://www.api-football.com/documentation-v3#tag/Injuries),
  header `x-apisports-key`.
* **Free plan:** 100 requests a day, and `date` only from yesterday to tomorrow. Each run asks for those three
  days (3 requests) and caches the answers in `data/raw/apifootball/`. That is why the pipeline runs
  **every day**: the [daily workflow](../.github/workflows/update.yml) keeps each club's latest report.
* **Mapping:** "Missing Fixture" → out, "Questionable" → doubtful. Reasons become injury, suspension,
  illness, personal or other. "Coach's decision", "Inactive" and "Lack of match fitness" are skipped
  (selection, not availability). Club names go through an alias list and a fuzzy match.
* **Without a key** the feed is skipped with a log line and no absences are applied.

### API key setup

1. Create a free account at [dashboard.api-football.com](https://dashboard.api-football.com/register) and copy
   the key.
2. Give it to the pipeline:
   * **Locally:** `export API_FOOTBALL_KEY=...` before `uv run bvb-predict run`. Never commit the key.
   * **GitHub Actions:** repository secret `API_FOOTBALL_KEY` (Settings → Secrets and variables → Actions).
     Without it the workflow still runs, with a warning, and applies no absences.
   * **Claude Code on the web:** a network secret for `v3.football.api-sports.io` in the environment settings.
     The proxy adds the header, so the code never sees the key.
3. Check: the run log shows `absences: N from the injury feed, M fixtures adjusted`, and `run_manifest.json`
   has the counts under `absences`.

## Checked but not used

No other source had injury data on a free plan this pipeline could use:
[football-data.org](https://www.football-data.org),
[Sportmonks](https://sportmonks.com/football-api/bundesliga-api),
[TheStatsAPI](https://www.thestatsapi.com/docs/api-reference/teams/injuries),
[Enetpulse](https://enetpulse.com/?p=17126), [Football Feeds](https://footballfeeds.com),
[Broadage](https://developers.broadage.com/soccer-api/missing-players-list) (commercial),
[API Ninjas](https://api-ninjas.com/api/bundesliga), and [kicker.de](https://www.kicker.de) (captcha).
