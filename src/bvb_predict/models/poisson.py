"""Team-strength Poisson model with Dixon-Coles low-score correction.

Playbook ch. 4 ("Regression Techniques"): goals are counts, so a Poisson GLM with
log link. Per match we fit two rows (home scoring, away scoring):

    log(lambda) = mu + home * h + attack_team + defence_opponent
                       + attack_league + defence_opponent_league

* time-decay weights (half life) emphasise recent form, as in Dixon & Coles (1997)
* ridge penalty shrinks team deviations towards their league level
* league effects connect leagues through UCL and DFB-Pokal matches, so a LaLiga
  side and a Bundesliga side can be compared on one scale
* the Dixon-Coles rho corrects the independence assumption for 0:0, 1:0, 0:1, 1:1
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import minimize_scalar
from scipy.stats import poisson
from sklearn.linear_model import PoissonRegressor

from ..config import POISSON, PoissonParams
from ..features import DOMESTIC


def team_leagues(matches: pd.DataFrame) -> dict[tuple[int, str], str]:
    """Domestic league per (season, team); UCL-only clubs -> OTHER, cup-only -> LOWER."""
    out: dict[tuple[int, str], str] = {}
    dom = matches[matches["competition"].isin(DOMESTIC)]
    for row in dom[["season", "home_team", "away_team", "competition"]].itertuples(index=False):
        out[(row.season, row.home_team)] = row.competition
        out[(row.season, row.away_team)] = row.competition
    latest: dict[str, str] = {}
    for (season, team), comp in sorted(out.items()):
        latest[team] = comp
    for row in matches[["season", "home_team", "away_team", "competition"]].itertuples(index=False):
        for team in (row.home_team, row.away_team):
            if (row.season, team) not in out:
                if team in latest:
                    out[(row.season, team)] = latest[team]
                else:
                    out[(row.season, team)] = "LOWER" if row.competition == "DFB" else "OTHER"
    return out


@dataclass
class PoissonModel:
    params: PoissonParams = POISSON
    rho: float = -0.05

    def _design(self, home, away, neutral, home_league, away_league, fit: bool):
        n = len(home)
        teams_att = np.concatenate([home, away])
        teams_def = np.concatenate([away, home])
        lg_att = np.concatenate([home_league, away_league])
        lg_def = np.concatenate([away_league, home_league])
        is_home = np.concatenate([~np.asarray(neutral, bool), np.zeros(n, bool)]).astype(float)
        if fit:
            self.teams_ = {t: i for i, t in enumerate(sorted(set(teams_att) | set(teams_def)))}
            self.leagues_ = {l: i for i, l in enumerate(sorted(set(lg_att) | set(lg_def)))}
        nt, nl = len(self.teams_), len(self.leagues_)
        rows = np.arange(2 * n)

        def onehot(values, index, size):
            cols = np.array([index.get(v, -1) for v in values])
            ok = cols >= 0
            return sparse.csr_matrix((np.ones(ok.sum()), (rows[ok], cols[ok])), shape=(2 * n, size))

        x = sparse.hstack([
            sparse.csr_matrix(is_home.reshape(-1, 1)),
            onehot(teams_att, self.teams_, nt),
            onehot(teams_def, self.teams_, nt),
            onehot(lg_att, self.leagues_, nl),
            onehot(lg_def, self.leagues_, nl),
        ]).tocsr()
        return x

    def fit(self, matches: pd.DataFrame, as_of: pd.Timestamp, leagues: dict) -> "PoissonModel":
        p = self.params
        done = matches[matches["finished"] & (matches["kickoff_utc"] < as_of)]
        done = done[done["kickoff_utc"] >= as_of - pd.Timedelta(days=p.lookback_days)]
        age = (as_of - done["kickoff_utc"]).dt.total_seconds().to_numpy() / 86400
        w = np.power(0.5, age / p.half_life_days)
        hl = np.array([leagues.get((s, t), "OTHER") for s, t in zip(done.season, done.home_team)])
        al = np.array([leagues.get((s, t), "OTHER") for s, t in zip(done.season, done.away_team)])
        x = self._design(done.home_team.to_numpy(), done.away_team.to_numpy(), done.neutral.to_numpy(),
                         hl, al, fit=True)
        y = np.concatenate([done.home_goals.to_numpy(float), done.away_goals.to_numpy(float)])
        sw = np.concatenate([w, w])
        self.glm_ = PoissonRegressor(alpha=p.alpha, max_iter=1000, tol=1e-6)
        self.glm_.fit(x, y, sample_weight=sw / sw.mean())
        self.as_of_ = as_of
        self.n_matches_ = len(done)
        # Dixon-Coles rho by maximum likelihood on the (weighted) training scores.
        lam_h, lam_a = self._lambdas(x, len(done))
        self.rho = _fit_rho(done.home_goals.to_numpy(int), done.away_goals.to_numpy(int), lam_h, lam_a, w)
        return self

    def _lambdas(self, x, n):
        mu = self.glm_.predict(x)
        return mu[:n], mu[n:]

    def predict_lambdas(self, home, away, neutral, home_league, away_league) -> tuple[np.ndarray, np.ndarray]:
        x = self._design(np.asarray(home), np.asarray(away), np.asarray(neutral), np.asarray(home_league),
                         np.asarray(away_league), fit=False)
        return self._lambdas(x, len(home))

    def strengths(self) -> pd.DataFrame:
        """Attack/defence per team on the multiplicative scale (league effect included)."""
        coef = self.glm_.coef_
        nt, nl = len(self.teams_), len(self.leagues_)
        att, dfn = coef[1:1 + nt], coef[1 + nt:1 + 2 * nt]
        return pd.DataFrame({"team": list(self.teams_), "attack_team": att, "defence_team": dfn}).assign(
            home_advantage=np.exp(coef[0]))


def _dc_tau(x, y, lam, mu, rho):
    tau = np.ones_like(lam)
    tau = np.where((x == 0) & (y == 0), 1 - lam * mu * rho, tau)
    tau = np.where((x == 0) & (y == 1), 1 + lam * rho, tau)
    tau = np.where((x == 1) & (y == 0), 1 + mu * rho, tau)
    tau = np.where((x == 1) & (y == 1), 1 - rho, tau)
    return np.clip(tau, 1e-10, None)


def _fit_rho(hg, ag, lam, mu, w) -> float:
    def nll(rho):
        return -np.sum(w * np.log(_dc_tau(hg, ag, lam, mu, rho)))

    res = minimize_scalar(nll, bounds=(-0.25, 0.25), method="bounded")
    return float(res.x)


def score_matrix(lam: float, mu: float, rho: float = 0.0, max_goals: int = POISSON.max_goals) -> np.ndarray:
    """P(home = i, away = j) with Dixon-Coles correction, normalised to 1."""
    g = np.arange(max_goals + 1)
    m = np.outer(poisson.pmf(g, lam), poisson.pmf(g, mu))
    m[0, 0] *= 1 - lam * mu * rho
    m[0, 1] *= 1 + lam * rho
    m[1, 0] *= 1 + mu * rho
    m[1, 1] *= 1 - rho
    m = np.clip(m, 0, None)
    return m / m.sum()


def outcome_probs(matrix: np.ndarray) -> tuple[float, float, float]:
    return float(np.tril(matrix, -1).sum()), float(np.trace(matrix)), float(np.triu(matrix, 1).sum())


def market_probs(matrix: np.ndarray) -> dict[str, float]:
    g = np.arange(matrix.shape[0])
    total = g[:, None] + g[None, :]
    ph, pd_, pa = outcome_probs(matrix)
    return {
        "p_home": ph, "p_draw": pd_, "p_away": pa,
        "p_over_1_5": float(matrix[total > 1.5].sum()),
        "p_over_2_5": float(matrix[total > 2.5].sum()),
        "p_over_3_5": float(matrix[total > 3.5].sum()),
        "p_btts": float(matrix[1:, 1:].sum()),
        "p_home_clean_sheet": float(matrix[:, 0].sum()),
        "p_away_clean_sheet": float(matrix[0, :].sum()),
        "exp_home_goals": float((matrix.sum(axis=1) * g).sum()),
        "exp_away_goals": float((matrix.sum(axis=0) * g).sum()),
    }


def top_scores(matrix: np.ndarray, k: int = 5) -> list[tuple[str, float]]:
    flat = np.argsort(matrix, axis=None)[::-1][:k]
    out = []
    for idx in flat:
        i, j = np.unravel_index(idx, matrix.shape)
        out.append((f"{i}:{j}", float(matrix[i, j])))
    return out


def lambdas_for_probs(target: tuple[float, float, float], lam0: float, mu0: float, rho: float,
                      total_goals: float | None = None) -> tuple[float, float]:
    """Ensemble-consistent scoreline parameters.

    Keeps the Poisson model's expected total goals (the classifiers know nothing
    about goal volume) and moves the supremacy until the Dixon-Coles home share
    P(H) / (P(H) + P(A)) equals the ensemble's. Forcing the ensemble draw rate as
    well would distort the total and inflate over/under markets.
    """
    from scipy.optimize import brentq

    total = total_goals if total_goals is not None else lam0 + mu0
    ph, _, pa = target
    want = ph / (ph + pa)

    def share(s: float) -> float:
        lam, mu = total * s, total * (1 - s)
        h, _, a = outcome_probs(score_matrix(lam, mu, rho))
        return h / (h + a) - want

    lo, hi = 0.02, 0.98
    if share(lo) > 0:
        s = lo
    elif share(hi) < 0:
        s = hi
    else:
        s = brentq(share, lo, hi, xtol=1e-6)
    return float(total * s), float(total * (1 - s))
