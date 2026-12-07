# Players & absences

[← Methods](README.md)

`players.py` with the feed adapter `sources/apifootball.py`. Sources and API key:
[Data sources](../data-sources.md).

## Player statistics

* Built from OpenLigaDB **goal events** (scorer, minute, penalty, own goal). There are no minutes, line-ups,
  assists or cards in the reachable sources.
* Spellings of the same player are merged under one key (first initial + surname, ASCII:
  "Julian Brandt" = "J. Brandt"). Own goals count for the opponent; shoot-out kicks are excluded.
* Published per player and competition (Bundesliga, DFB-Pokal, Champions League, all): goals, penalties,
  matches with a goal, first and last goal (`player_stats.csv`).

## Scoring shares

A player's weight is his **recency-weighted share of his club's goals**: 400-day window, half-life 180 days.
A player whose latest goal came for another club is dropped as transferred (`scoring_shares.csv`).

## Absences

* **Feed**: each club's latest API-Football pre-match report. Players listed there count as absent from that
  report's fixture date; a newer report that no longer lists a player clears him. Reports older than
  21 days are ignored; "coach's decision" entries are skipped.
* **Manual file** overrides the feed for the same player (end date, explicit impact, or `fit` to clear).
* The merged list is published as `absences.csv` with an `origin` column (feed or manual).

## Effect on match probabilities

* Each absence active on a match date lowers the team's expected goals by **50% of the player's share**
  (the rest is assumed covered by his replacement). Keepers and defenders need an explicit
  `attack_impact` / `defence_impact` (0–0.3), since they rarely score.
* A **doubtful** player counts half. Losses are **capped at 30%** per team and match. An absence with no
  end date counts for **14 days**.
* The resulting change in the Dixon-Coles 1X2 is added to the ensemble's probabilities. The unadjusted
  forecast stays in `p_*_no_absences`, and the factors in `absence_factor_home/away`.
* These are transparent heuristics, **not fitted parameters**: there is no historical absence data to fit
  or backtest them on.

## Anytime scorer

P(player scores in 90 minutes) = 1 − exp(−team expected goals × share), with absent players' shares
redistributed over the rest of the squad (`player_forecasts.csv`). The app's **what-if** panel recomputes
match and scorer odds when you mark players out.
