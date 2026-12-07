# Features

[← Methods](README.md)

**In short:** before each match, every team gets a set of numbers that describe it: how strong it is
(ratings), how it played lately (form) and how tired it is (rest). Only earlier matches are used.

## Elo rating

One rating per club across all competitions, so a Bundesliga side and a Serie A side sit on one scale.

**Expected result** of the home team (between 0 and 1), with home advantage $`H = 60`$ points
($`H = 0`$ on neutral ground):

```math
E_\text{home} = \frac{1}{1 + 10^{(R_\text{away} - R_\text{home} - H)/400}}
```

**Update** after the match, with $`S = 1`$ for a home win, $`0.5`$ for a draw and $`0`$ for a loss:

```math
R_\text{home}' = R_\text{home} + K \cdot G \cdot (S - E_\text{home}), \qquad
R_\text{away}' = R_\text{away} - K \cdot G \cdot (S - E_\text{home})
```

| Setting | Value |
|---|---|
| $`K`$ (step size) | 20, Champions League 30 |
| $`G`$ (goal margin) | 1 for one goal, 1.5 for two, $`(11 + n)/8`$ for $`n \ge 3`$ |
| New season | $`R \leftarrow R + 0.2\,(R_\text{start} - R)`$: 20% back towards the league's start value |
| Start values | Premier League 1600, LaLiga and Serie A 1570, Bundesliga 1550 … Scottish Premiership 1380 |

Foreign clubs are rated from their domestic league results, not only from a few European games.

## Colley rating

Wins and losses only, adjusted for the strength of the schedule. Per league and season. Solve

```math
C\,r = b, \qquad C_{ii} = 2 + n_i, \quad C_{ij} = -n_{ij}, \quad b_i = 1 + \tfrac{1}{2}(w_i - l_i)
```

$`n_i`$ = matches of team $`i`$, $`n_{ij}`$ = matches between $`i`$ and $`j`$, $`w_i`$ / $`l_i`$ = wins / losses.
Every team starts at 0.5. Stable early in a season.

## PageRank

Every result is an arrow from the loser to the winner, weighted by the goal margin (a draw: 0.5 each way).
A team ranks high when it beats teams that also rank high:

```math
r_i = \frac{1 - d}{N} + d \sum_{j \to i} r_j \frac{w_{ji}}{W_j}, \qquad d = 0.85
```

$`W_j`$ = total weight of team $`j`$'s outgoing arrows. Scaled so the average team is 1. Noisy early in a
season, so it carries little weight.

## Form and context

| Feature | How |
|---|---|
| Rolling form | Mean of the last 3, 5 and 10 matches: points, goals for and against, shots on target (plus their spread) |
| Venue form | Home form for the home side, away form for the away side |
| Rest | Days since the last match, matches in the last 14 days |
| Context | Same-league flag; Bundesliga, cup and Champions League flags; Elo expectation $`E_\text{home}`$ |
| Differences | Home minus away for every team feature |

**No look-ahead:** every rolling window is shifted by one match, so the match itself is never included.

**xG** (expected goals) exists only for league matches from 2026/27. It is shown in the app but is not a model
input, because it is missing for earlier seasons and for cup and European matches.

## Betting odds

Odds $`o`$ turn into probabilities once the bookmaker's margin is removed:

```math
p_k = \frac{1/o_k}{\sum_j 1/o_j}, \qquad k \in \{\text{home}, \text{draw}, \text{away}\}
```

They are only a **benchmark**, never a model input.
