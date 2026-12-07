# Players & absences

[← Methods](README.md)

**In short:** a player matters as much as his share of the club's recent goals. When the injury feed says
he is out, the team loses half of that share in expected goals. The rest is assumed covered by his
replacement.

Code: `players.py`, feed adapter `sources/apifootball.py`. Sources and API key: [Data sources](../data-sources.md).

## Player statistics

* Built from OpenLigaDB **goal events** (scorer, minute, penalty, own goal). The open sources have no
  minutes, line-ups, assists or cards.
* One key per player (first initial + surname, ASCII), so "Julian Brandt" and "J. Brandt" are the same
  player. Own goals count for the other team; penalty shoot-out kicks are left out.
* Published per player and competition: goals, penalties, matches with a goal, first and last goal
  (`player_stats.csv`).

## Scoring share

A goal $`g`$ scored $`a_g`$ days ago counts with weight $`w_g = 2^{-a_g/180}`$ (it halves every 180 days).
Player $`i`$'s share of his club's goals over the last 400 days:

```math
s_i = \frac{\sum_{g \in \text{goals of } i} w_g}{\sum_{g \in \text{goals of the club}} w_g}
```

A player whose latest goal came for another club counts as transferred (`scoring_shares.csv`).

## Absences

* **Source:** each club's latest API-Football pre-match report. A newer report that no longer lists a player
  clears him. Reports older than 21 days are ignored. "Coach's decision" is skipped (a choice, not an injury).
* **Status:** "Missing Fixture" = out (counts fully, $`c_i = 1`$), "Questionable" = doubtful (counts half,
  $`c_i = 0.5`$).
* **Duration:** an absence without an end date counts for the next 14 days.
* The applied list is published as `absences.csv`. The feed is the only source: without a working API key no
  absences are applied.

## Effect on a match

The team's expected goals shrink by half the missing share, at most by 30%:

```math
f = 1 - \min\Big(0.3,\ \tfrac{1}{2}\sum_{i \text{ absent}} c_i\, s_i\Big), \qquad \lambda' = f\,\lambda
```

**Example** (BVB–Inter, 9 Dec): Can 1.6%, Karetsas 1.8%, Konstantelias 1.4%, Inacio 3.6% of BVB's goals.
$`f = 1 - \frac{1}{2}(0.084) = 0.958`$, so BVB's expected goals drop by about 4%.

The change this makes in the goals model's win / draw / loss is added to the ensemble forecast:

```math
p' \propto p_\text{ensemble} + \big(p_\text{goals}(\lambda') - p_\text{goals}(\lambda)\big)
```

The forecast without absences stays in `p_*_no_absences`, the factors in `absence_factor_home/away`.
These are fixed rules, **not fitted**: there is no historical absence data to fit or test them on.

## Anytime scorer

A player's expected goals are the team's expected goals times his share. Absent players' shares go to the
others (divide by the share that is still available):

```math
\lambda_i = \lambda' \cdot \frac{s_i}{1 - s_\text{absent}}, \qquad
P(\text{scores}) = 1 - e^{-\lambda_i}, \qquad
P(\text{2 or more}) = 1 - e^{-\lambda_i}(1 + \lambda_i)
```

Example: Guirassy, $`s = 0.24`$, BVB $`\lambda' = 1.49`$ against Inter → $`\lambda_i \approx 0.38`$ →
$`P(\text{scores}) = 1 - e^{-0.38} \approx 32\%`$.

Published in `player_forecasts.csv`. In the app's **what-if** panel you can mark players out and see the
new match and scorer odds.
