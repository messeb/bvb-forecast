# Match models

[← Methods](README.md)

Five models each predict home win / draw / away win for 90 minutes. They are blended into one ensemble,
and a Dixon-Coles score matrix consistent with the ensemble gives scorelines and goal markets.

## 1. Poisson team-strength model (Dixon-Coles)

`models/poisson.py`. Goals of each side follow a Poisson distribution:

```
log λ_home = μ + home + attack_home + defence_away + league_attack(home's league) + league_defence(away's league)
log λ_away = μ        + attack_away + defence_home + league_attack(away's league) + league_defence(home's league)
```

* **League effects** link leagues through European and cup matches, so a Premier League side and a
  Bundesliga side are on one scale.
* **Ridge shrinkage** (α = 0.002 per sample) on team effects and **time-decay weights** (half-life 240 days,
  800-day look-back) favour recent form.
* **Neutral venues** (finals) drop the home term.
* **Dixon-Coles ρ** corrects the 0:0, 1:0, 0:1 and 1:1 cells, fitted by maximum likelihood.
* The full score matrix (0–10 goals each) gives 1X2, over/under, both teams to score, clean sheets and
  the most likely scores.

## 2. Classifiers

`models/classifiers.py`, on the [features](features.md) plus the Poisson model's walk-forward outputs
(expected goals and 1X2):

| Model | Setup |
|---|---|
| Elo logistic | Multinomial logistic regression on the Elo difference, home advantage and cup / UCL flags only |
| Logistic regression | Multinomial, all features, median-imputed and standardised, C = 0.05 |
| Random forest | 400 trees, min. 25 samples per leaf, √features per split |
| Gradient boosting | Histogram gradient boosting, depth 2, learning rate 0.05, 80 iterations, min. 100 samples per leaf, L2 5 (deeper trees overfit the training season) |

Feature importance: permutation importance (log-loss increase) of the gradient boosting model on the test
season, next to the forest's impurity importance (shown in the app).

## 3. Ensemble

The five probability vectors are blended with weights found by grid search (step 0.1 on the simplex)
that minimise log loss on the **2025/26 validation season**. Current weights: random forest 0.5,
Poisson 0.2, gradient boosting 0.2, Elo 0.1, logistic regression 0.

## 4. Consistent scorelines

The ensemble only gives 1X2. To get scorelines that agree with it, the Dixon-Coles matrix keeps the
Poisson model's **expected total goals** and shifts the **supremacy** (the home/away split of that total)
until its home-win / away-win balance matches the ensemble's. These adjusted λ values drive the scoreline
heatmaps, goal markets, the anytime-scorer odds and the [season simulation](season-simulation.md).

## 5. Absences

Known absences then move the probabilities; see [Players & absences](players-and-absences.md).
