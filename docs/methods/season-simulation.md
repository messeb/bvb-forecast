# Season simulation

[← Methods](README.md)

`simulation.py`, 10,000 Monte Carlo runs with a fixed seed.

## League tables (Bundesliga, UCL league phase)

* Finished matches are fixed; every open fixture is sampled from its **ensemble-consistent Dixon-Coles
  score matrix**, including the absence adjustment.
* Tables are ranked by points, goal difference, goals scored, then randomly (head-to-head is not modelled).
* Outputs per team: expected points with an 80% range, expected and median position, the full position
  distribution, and zone probabilities:
  * Bundesliga: champion, top 4, 5th, 6th, relegation play-off, relegation.
  * Champions League league phase (36 teams, 8 matchdays): top 8, play-offs (9–24), out (25–36).

## Champions League knockout rounds

Each simulated league phase continues through the bracket of the format introduced in 2024/25:

1. **Knockout play-offs**: 9/10 v 23/24, 11/12 v 21/22, 13/14 v 19/20, 15/16 v 17/18.
2. **Round of 16**: the winners meet the top 8 (7/8, 5/6, 3/4 and 1/2 respectively).
3. **Fixed bracket** from there: the 1/2 tie meets the 7/8 tie and the 3/4 tie meets the 5/6 tie in the
   quarter-finals; 1 and 2 are in opposite halves. Which of a seeded pair gets which opponent is drawn
   at random in each run.
4. **Ties** are two legs with the better league-phase rank at home in the second leg. Goals are drawn from
   independent Poissons with the published model parameters (home advantage per leg). A level aggregate
   goes to extra time (a third of a match) and then a 50/50 shoot-out. The **final** is on neutral ground.

Output `sim_ucl_knockout.csv`: per team, the probability of reaching each stage (knockout phase, round of 16,
quarter-finals, semi-finals, final, winner), the distribution of the last stage played, the most likely
exit and the median stage. Contract checks: 24/16/8/4/2/1 teams per stage in every run, one winner.

Simplifications: team strengths are frozen at the as-of date; no country protection in the draw; absences
are not projected into February.

## DFB-Pokal

No simulation: BVB are out (2:5 at Eintracht Frankfurt in the round of 16, 2 Dec 2026). The app shows the
cup path with each tie's pre-match probabilities.
