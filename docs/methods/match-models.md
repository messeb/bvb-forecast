# Match models

[← Methods](README.md)

**In short:** five models each give the chances of a home win, a draw and an away win after 90 minutes.
A weighted average of the five is the forecast. A goals model then turns that forecast into scorelines
and a score tip.

## 1. Goals model (Poisson with Dixon-Coles)

`models/poisson.py`. Each side's goals are counted like random events with an average rate $`\lambda`$
(home) and $`\mu`$ (away). The rate comes from a baseline, home advantage, the attack of one team and
the defence of the other, plus the strength of each team's league:

```math
\log \lambda = c + h + \text{att}_\text{home} + \text{def}_\text{away} + \text{league}_\text{home}, \qquad
\log \mu = c + \text{att}_\text{away} + \text{def}_\text{home} + \text{league}_\text{away}
```

The chance of exactly $`k`$ goals is the Poisson formula:

```math
P(k) = \frac{\lambda^k e^{-\lambda}}{k!}
```

Low scores (0:0, 1:0, 0:1, 1:1) are slightly more or less common than two independent Poissons say.
Dixon and Coles fix that with one factor $`\tau`$ and a fitted $`\rho`$:

```math
P(x{:}y) = \tau(x,y)\, P_\lambda(x)\, P_\mu(y), \qquad
\tau = \begin{cases}
1 - \lambda\mu\rho & 0{:}0 \\
1 + \lambda\rho & 0{:}1 \\
1 + \mu\rho & 1{:}0 \\
1 - \rho & 1{:}1 \\
1 & \text{otherwise}
\end{cases}
```

Adding up the score matrix (0–10 goals each) gives everything else, for example
$`P(\text{home win}) = \sum_{x > y} P(x{:}y)`$, over/under, both teams to score and the most likely scores.

| Setting | Value |
|---|---|
| Recent matches count more | weight $`w = 0.5^{\,\text{age}/240\text{ days}}`$, matches up to 800 days back |
| Shrinkage | ridge penalty 0.002 per match on team effects (small samples stay close to average) |
| League effects | link leagues through European and cup matches, so all clubs share one scale |
| Neutral ground | no home term (finals) |

## 2. Classifiers

`models/classifiers.py`. They use the [features](features.md) plus the goals model's own forecast.

| Model | Setup |
|---|---|
| Elo logistic | Logistic regression on the Elo difference, home advantage and cup / UCL flags only |
| Logistic regression | All features, standardised, regularisation $`C = 0.05`$ |
| Random forest | 400 trees, at least 25 matches per leaf |
| Gradient boosting | Depth 2, learning rate 0.05, 80 rounds, at least 100 matches per leaf, L2 = 5 (deeper trees overfit) |

## 3. Ensemble

The forecast is a weighted average of the five models' probabilities:

```math
p = \sum_m w_m\, p_m, \qquad w_m \ge 0, \quad \sum_m w_m = 1
```

The weights are the ones (on a 0.1 grid) with the lowest log loss on the 2025/26 season.
Current weights: random forest 0.5, goals model 0.2, gradient boosting 0.2, Elo 0.1, logistic regression 0.

## 4. Scorelines that match the forecast

The ensemble gives only win / draw / loss. To get scorelines that agree with it, keep the goals model's
**total** $`T = \lambda + \mu`$ and move the **split** $`s`$ until the win balance matches:

```math
\lambda = sT, \quad \mu = (1 - s)T, \qquad
\frac{P_\text{home}}{P_\text{home} + P_\text{away}} = \frac{p_\text{home}}{p_\text{home} + p_\text{away}}
```

These $`\lambda, \mu`$ drive the scoreline heatmaps, the goal markets, the scorer odds and the
[season simulation](season-simulation.md).

## 5. Absences

Known absences then lower a team's $`\lambda`$. See [Players & absences](players-and-absences.md).

## 6. The tip

`tips.py`. The tip is the score that earns the most **Kicktipp points on average**: 4 for the exact
score, 3 for the right goal difference (not for draws), 2 for the right winner or a draw.

First the score matrix is rescaled so its home-win, draw and away-win totals equal the forecast $`p`$.
Then, over all tips $`t`$ from 0:0 to 5:5:

```math
\text{tip} = \arg\max_t \sum_{x,y} P(x{:}y)\, \text{points}(t,\ x{:}y)
```

This is often not the single most likely score. 1:1 is often the most likely score, but if an Inter win is
more likely than a draw, a 1:2 tip earns more points on average.

**Rules over time.** Tips up to 6 Dec 2026 use rule v1, the one that was published at the time: the most likely
score within the most likely outcome. From 7 Dec 2026 the tip uses rule v2, the rule above. Each tip in
`data/curated/bvb_tips.csv` records its rule in the `rule` column. Expected points are only recorded for v2 tips.

