# Features

[← Methods](README.md)

All features are computed **as of each match's kick-off** from earlier matches only (`shift(1)` on every
rolling window). They describe both teams and their difference, and feed the classifiers in
[Match models](match-models.md).

## Ratings

| Rating | How | Notes |
|---|---|---|
| **Elo** | One rating per club across all competitions and leagues. K = 20 (30 in the UCL), home advantage 60 points, margin-of-victory multiplier (1 for one goal, 1.5 for two, (11 + n)/8 for three or more), 20% regression to the league mean between seasons | New clubs start from a league-tier prior (Premier League 1600, Bundesliga 1550, … Scottish Premiership 1380), so European opponents are rated from their domestic results |
| **Colley** | Colley matrix (win/loss only, schedule-adjusted) per league season | Robust early in a season |
| **PageRank** | Damping 0.85 on the "who beat whom" graph per league season | Rewards *whom* a team beat; noisy early in a season, so it carries little weight |
| **Poisson strengths** | Attack and defence coefficients from the [Poisson model](match-models.md) | Also exposed in `team_ratings.csv` |

## Form and context

* **Rolling form** over the last 3, 5 and 10 matches: points, goals for and against, shots on target,
  plus the rolling standard deviation.
* **Venue splits**: home form for the home side, away form for the away side.
* **Rest and load**: days since the previous match and matches in the last 14 days.
* **Match context**: same-league flag, cup / UCL / Bundesliga flags, Elo expectation including home
  advantage (none on neutral ground).
* **Differences** home minus away for every pair of team features.

xG (football-data, league matches from 2026/27 only) is shown in the app but **not** a model input,
because it is missing for earlier seasons and for cup and European matches.

## Market

Pre-match 1X2 odds are turned into implied probabilities with the overround removed by normalisation
(1/odds divided by their sum). They are a **benchmark only**, never a model input.
