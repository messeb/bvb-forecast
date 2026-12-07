# Season simulation

[← Methods](README.md)

**In short:** the rest of the season is played 10,000 times with random scores drawn from the match
forecasts. A chance like "BVB finish in the top 4" is simply the share of those seasons in which it happens.

Code: `simulation.py`, fixed random seed (same input, same output).

## How a chance is counted

```math
P(\text{event}) \approx \frac{\text{number of simulated seasons with the event}}{10\,000}
```

The counting error is at most $`\sqrt{0.5 \cdot 0.5 / 10\,000} = 0.5`$ percentage points, which is small
next to the model's own uncertainty.

## League tables (Bundesliga, UCL league phase)

* Played matches keep their real score. Every open match gets a random score from its
  [forecast score matrix](match-models.md#4-scorelines-that-match-the-forecast), including absences.
* Tables are sorted by points, goal difference, goals scored, then at random (no head-to-head).
* Per team: expected points with an 80% range, expected and median position, the full position
  distribution, and the chance of each zone:
  * **Bundesliga:** champion, top 4, 5th, 6th, relegation play-off, relegation.
  * **UCL league phase** (36 teams, 8 matches): top 8, play-offs (9–24), out (25–36).

"Expected position" is the average position over all simulated seasons, rounded.

## Champions League knockout rounds

Each simulated league phase continues through the bracket of the format used since 2024/25:

1. **Play-offs:** 9/10 v 23/24, 11/12 v 21/22, 13/14 v 19/20, 15/16 v 17/18.
2. **Round of 16:** the play-off winners meet the top 8 (7/8, 5/6, 3/4 and 1/2).
3. **Fixed bracket** from there; 1 and 2 are in opposite halves. Which team of a seeded pair gets which
   opponent is drawn at random in each run.
4. **Ties:** two legs, the better-ranked team at home second. Goals are drawn from the goals model with home
   advantage. A level aggregate goes to extra time (rates $`\lambda/3`$, a third of a match), then a 50/50
   shoot-out. The **final** is on neutral ground.

Output `sim_ucl_knockout.csv`: per team the chance to reach each stage, the most likely exit and the median
stage. The contract checks 24 / 16 / 8 / 4 / 2 / 1 teams per stage in every run.

## Simplifications

* Team strengths stay as they are at the as-of date.
* No country protection in the knockout draw.
* Today's absences are not carried into February.

## DFB-Pokal

No simulation: BVB are out (2:5 at Eintracht Frankfurt in the round of 16, 2 Dec 2026). The app shows the
cup path with each tie's forecast.
