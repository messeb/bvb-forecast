"""Pipeline orchestration and CLI.

    uv run bvb-predict run [--refresh] [--as-of 2026-12-06T23:00Z] [--sims 10000]
    uv run bvb-predict quality
    uv run bvb-predict sidecar [--port 8765]

Steps: ingest -> transform -> features -> walk-forward Poisson -> backtest ->
fixture predictions -> player shares & absences -> season simulation -> publish output ports -> contract checks.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from . import cards, metadb, players, position, quality, readme, tips
from .config import CURATED_DIR, CURRENT_SEASON, FOCUS_TEAM, PRODUCT_DIR, RESULT_DELAY_HOURS, ROOT, SIMULATIONS
from .features import build_features, implied_probabilities
from .modeling import backtest, predict_fixtures, walkforward_poisson
from .models.poisson import team_leagues
from .sources import apifootball
from .sources.openligadb import load_goals
from .simulation import (BL_ZONES, UCL_ZONES, points_distribution, simulate_table, simulate_ucl_knockout,
                         summarise)
from .transform import build_matches, outcome

log = logging.getLogger("bvb_predict")


def product_version() -> str:
    doc = yaml.safe_load((PRODUCT_DIR / "odps.yaml").read_text(encoding="utf-8"))
    return str(doc.get("version", "0.0.0"))


def _write(df: pd.DataFrame, name: str, run_id: str | None) -> Path:
    CURATED_DIR.mkdir(parents=True, exist_ok=True)
    path = CURATED_DIR / f"{name}.csv"
    df.to_csv(path, index=False, float_format="%.8g")
    if run_id:
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        metadb.record_dataset(run_id, name, path.relative_to(ROOT), len(df), sha)
    return path


class Steps:
    def __init__(self):
        self.items: list[dict] = []

    def __call__(self, name: str):
        steps = self

        class _Ctx:
            def __enter__(self_inner):
                self_inner.t = time.time()
                log.info("step %s ...", name)

            def __exit__(self_inner, exc_type, exc, tb):
                steps.items.append({"step": name, "seconds": round(time.time() - self_inner.t, 1),
                                    "status": "failed" if exc_type else "ok"})
                log.info("step %s done in %.1fs", name, time.time() - self_inner.t)
                return False

        return _Ctx()


# ---------------------------------------------------------------------------------
# Output builders
# ---------------------------------------------------------------------------------
def team_ratings(matches, feats, elo_hist, final_poisson, as_of) -> pd.DataFrame:
    season = matches[matches.season == CURRENT_SEASON]
    teams = sorted(set(season.home_team) | set(season.away_team))
    latest = elo_hist.sort_values("kickoff_utc").groupby("team").tail(1).set_index("team")["elo"]
    # Teams without a rated match yet (cup newcomers early in the season) keep the start rating the
    # features gave them for their first fixture.
    sides = [feats[["kickoff_utc", f"{s}_team", f"elo_{s}"]].set_axis(["kickoff_utc", "team", "elo"], axis=1)
             for s in ("home", "away")]
    start_elo = pd.concat(sides).sort_values("kickoff_utc").groupby("team")["elo"].first()
    leagues = team_leagues(matches)
    coef = final_poisson.glm_.coef_
    nt, nl = len(final_poisson.teams_), len(final_poisson.leagues_)
    att_t, def_t = coef[1:1 + nt], coef[1 + nt:1 + 2 * nt]
    att_l, def_l = coef[1 + 2 * nt:1 + 2 * nt + nl], coef[1 + 2 * nt + nl:]
    # Current Colley/PageRank: rating columns of each team's latest league match.
    rows = []
    for t in teams:
        lg = leagues.get((CURRENT_SEASON, t), "OTHER")
        ti, li = final_poisson.teams_.get(t), final_poisson.leagues_.get(lg)
        att = np.exp((att_t[ti] if ti is not None else 0) + (att_l[li] if li is not None else 0))
        dfn = np.exp((def_t[ti] if ti is not None else 0) + (def_l[li] if li is not None else 0))
        rows.append({"team": t, "league": lg, "elo": latest.get(t, start_elo.get(t, np.nan)), "attack": att,
                     "defence": dfn})
    out = pd.DataFrame(rows)
    # Colley / PageRank after the latest finished league match.
    from .features import colley, pagerank
    extra = []
    for comp in ("BL1",):
        done = season[(season.competition == comp) & season.finished]
        tms = sorted(set(season[season.competition == comp].home_team) | set(season[season.competition == comp].away_team))
        if len(done):
            c, p = colley(done, tms), pagerank(done, tms)
            extra += [{"team": t, "colley": c[t], "pagerank": p[t]} for t in tms]
    if extra:
        out = out.merge(pd.DataFrame(extra), on="team", how="left")
    else:
        out["colley"], out["pagerank"] = np.nan, np.nan
    out["elo_rank"] = out["elo"].rank(ascending=False, method="min")
    out["as_of"] = as_of.isoformat()
    return out.sort_values("elo", ascending=False).reset_index(drop=True)


def model_params(final_poisson, weights, matches) -> dict:
    coef = final_poisson.glm_.coef_
    nt, nl = len(final_poisson.teams_), len(final_poisson.leagues_)
    teams, leagues_ix = list(final_poisson.teams_), list(final_poisson.leagues_)
    lg = team_leagues(matches)
    latest_league: dict[str, str] = {}
    for (season, team), comp in sorted(lg.items()):
        latest_league[team] = comp
    return {
        "poisson": {
            "intercept": float(final_poisson.glm_.intercept_),
            "home": float(coef[0]),
            "rho": float(final_poisson.rho),
            "attack": {t: float(coef[1 + i]) for i, t in enumerate(teams)},
            "defence": {t: float(coef[1 + nt + i]) for i, t in enumerate(teams)},
            "league_attack": {l: float(coef[1 + 2 * nt + i]) for i, l in enumerate(leagues_ix)},
            "league_defence": {l: float(coef[1 + 2 * nt + nl + i]) for i, l in enumerate(leagues_ix)},
            "team_league": {t: latest_league.get(t, "OTHER") for t in teams},
            "fitted_on_matches": int(final_poisson.n_matches_),
            "as_of": final_poisson.as_of_.isoformat(),
        },
        "ensemble_weights": weights,
    }


def bvb_matches(matches, feats, bt_preds, preds) -> pd.DataFrame:
    season = feats[(feats.season == CURRENT_SEASON) & ((feats.home_team == FOCUS_TEAM) | (feats.away_team == FOCUS_TEAM))
                   & feats.competition.isin(["BL1", "DFB", "UCL"])].copy()
    season = season.merge(matches[["match_id", "home_xg", "away_xg", "home_shots", "away_shots",
                                   "home_sot", "away_sot", "home_goals_aet", "away_goals_aet", "home_pens",
                                   "away_pens"]], on="match_id", how="left")
    home = season.home_team == FOCUS_TEAM
    out = pd.DataFrame({
        "match_id": season.match_id, "date": season.date, "kickoff_utc": season.kickoff_utc,
        "competition": season.competition, "round": season["round"],
        "venue": np.where(season.neutral, "N", np.where(home, "H", "A")),
        "opponent": np.where(home, season.away_team, season.home_team),
        "finished": season.finished,
        "goals_for": np.where(home, season.home_goals, season.away_goals),
        "goals_against": np.where(home, season.away_goals, season.home_goals),
        "xg_for": np.where(home, season.home_xg, season.away_xg),
        "xg_against": np.where(home, season.away_xg, season.home_xg),
        "shots_for": np.where(home, season.home_shots, season.away_shots),
        "shots_against": np.where(home, season.away_shots, season.home_shots),
        "elo_bvb": np.where(home, season.elo_home, season.elo_away),
        "elo_opponent": np.where(home, season.elo_away, season.elo_home),
        "aet_for": np.where(home, season.home_goals_aet, season.away_goals_aet),
        "aet_against": np.where(home, season.away_goals_aet, season.home_goals_aet),
        "pens_for": np.where(home, season.home_pens, season.away_pens),
        "pens_against": np.where(home, season.away_pens, season.home_pens),
    })
    gf, ga = out["goals_for"], out["goals_against"]
    out["result"] = np.where(~out.finished, None, np.where(gf > ga, "W", np.where(gf == ga, "D", "L")))
    out["points"] = np.where(out.result == "W", 3, np.where(out.result == "D", 1, np.where(out.result == "L", 0, np.nan)))
    # Ex-ante probabilities from the out-of-sample backtest (finished) or forecasts (open).
    src = pd.concat([
        bt_preds[["match_id", "p_ensemble_home", "p_ensemble_draw", "p_ensemble_away"]].rename(
            columns={"p_ensemble_home": "ph", "p_ensemble_draw": "pd", "p_ensemble_away": "pa"}),
        preds[["match_id", "p_home", "p_draw", "p_away"]].rename(columns={"p_home": "ph", "p_draw": "pd", "p_away": "pa"}),
    ]).drop_duplicates("match_id", keep="last")
    out = out.merge(src, on="match_id", how="left")
    is_home = season.set_index("match_id").loc[out.match_id, "home_team"].to_numpy() == FOCUS_TEAM
    out["p_win"] = np.where(is_home, out.ph, out.pa)
    out["p_draw"] = out["pd"]
    out["p_loss"] = np.where(is_home, out.pa, out.ph)
    odds = season.set_index("match_id").loc[out.match_id, ["odds_home", "odds_draw", "odds_away"]].to_numpy()
    mk = implied_probabilities(odds[:, 0], odds[:, 1], odds[:, 2])
    out["market_p_win"] = np.where(is_home, mk[:, 0], mk[:, 2])
    out["market_p_draw"] = mk[:, 1]
    out["market_p_loss"] = np.where(is_home, mk[:, 2], mk[:, 0])
    return out.drop(columns=["ph", "pd", "pa"]).sort_values("kickoff_utc").reset_index(drop=True)


# ---------------------------------------------------------------------------------
# Main run
# ---------------------------------------------------------------------------------
def hide_undrawn_rounds(matches: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Drop current-season cup fixtures whose draw had not happened at ``as_of``.

    A DFB-Pokal or Champions League knockout round counts as drawn once every match of the
    previous round was played. The first round (and the whole UCL league phase) counts as
    known from the start of the season. Without this a backfill would know future pairings.
    """
    keep = pd.Series(True, index=matches.index)
    for comp in ("DFB", "UCL"):
        cur = matches[(matches.competition == comp) & (matches.season == CURRENT_SEASON)]
        if cur.empty:
            continue
        rnd = cur["round"].fillna("").astype(str)
        if comp == "UCL":
            rnd = rnd.where(~rnd.str.contains("Spieltag"), "league phase")
        spans = cur.groupby(rnd)["kickoff_utc"].agg(["min", "max"]).sort_values("min")
        known, prev_end = True, None
        for name, span in spans.iterrows():
            if prev_end is not None:
                known = known and prev_end < as_of
            if not known:
                keep[rnd.index[rnd == name]] = False
            prev_end = span["max"]
    return matches[keep]


def run(refresh: bool = False, as_of: str | None = None, sims: int = SIMULATIONS, fetch_feed: bool = True) -> dict:
    warnings.filterwarnings("ignore", category=UserWarning)
    # Whole seconds: every timestamp the run writes then has the same ISO format.
    as_of_ts = (pd.Timestamp(as_of) if as_of else pd.Timestamp.now(tz="UTC")).floor("s")
    if as_of_ts.tzinfo is None:
        as_of_ts = as_of_ts.tz_localize("UTC")
    version = product_version()
    known_until = as_of_ts - pd.Timedelta(hours=RESULT_DELAY_HOURS)
    run_id = metadb.start_run(as_of_ts.isoformat(), version)
    step = Steps()
    try:
        with step("ingest+transform"):
            matches = build_matches(refresh=refresh)
            # Results not final at the as-of instant are treated as unknown (reproducible backfills).
            # A match still in play at as_of counts as open, so ``known_until`` lies one match length back.
            late = matches["kickoff_utc"] >= known_until
            matches.loc[late, ["home_goals", "away_goals", "home_goals_aet", "away_goals_aet", "home_pens",
                               "away_pens"]] = np.nan
            matches.loc[late, "finished"] = False
            matches = matches[~(late & ~matches.competition.isin(["BL1", "BL2", "DFB", "UCL"]))]
            matches = hide_undrawn_rounds(matches, known_until)
        with step("features"):
            feats, elo_hist = build_features(matches)
        with step("poisson walk-forward"):
            pois, final_poisson = walkforward_poisson(matches, known_until)
            table = feats.merge(pois, on="match_id", how="left")
        with step("backtest"):
            bt = backtest(table)
        with step("predict fixtures"):
            preds = predict_fixtures(table, bt.weights, final_poisson)
        with step("players & absences"):
            goals = load_goals()
            shares = players.scoring_shares(goals, matches, known_until)
            feed = apifootball.load(as_of_ts, set(matches.home_team) | set(matches.away_team), refresh=fetch_feed)
            absences = players.feed_absences(feed)
            preds = players.apply_absences(preds, absences, shares, as_of_ts)
            pstats = players.player_stats(goals, matches, known_until)
            pfc = players.player_forecasts(preds, shares, absences, as_of_ts)
            log.info("absences: %d from the injury feed, %d fixtures adjusted", len(absences),
                     int(((preds.absence_factor_home != 1) | (preds.absence_factor_away != 1)).sum()))
        with step("simulate"):
            season = matches[matches.season == CURRENT_SEASON]
            sims_out = {}
            for comp, zones in (("BL1", BL_ZONES), ("UCL", UCL_ZONES)):
                done = season[(season.competition == comp) & season.finished]
                open_ = preds[(preds.competition == comp) & (preds.season == CURRENT_SEASON)]
                if comp == "UCL":  # league phase only (36 teams, 8 matchdays)
                    done = done[done["round"].str.contains("Spieltag", na=False)]
                    open_ = open_[open_["round"].str.contains("Spieltag", na=False)]
                sim = simulate_table(done, open_, n=sims)
                sims_out[comp] = (summarise(sim, zones), sim)
            params = model_params(final_poisson, bt.weights, matches)
            ucl_ko = simulate_ucl_knockout(sims_out["UCL"][1], params)
        with step("publish"):
            _write(matches, "matches", run_id)
            _write(team_ratings(matches, feats, elo_hist, final_poisson, as_of_ts), "team_ratings", run_id)
            focus_teams = set(season.home_team) | set(season.away_team)
            eh = elo_hist[elo_hist.team.isin(focus_teams)]
            _write(eh, "elo_history", run_id)
            _write(preds, "predictions", run_id)
            ledger = tips.update_ledger(preds, as_of_ts)  # stateful: tips freeze at kickoff
            log.info("tip ledger: %d BVB matches", len(ledger))
            _write(bt.metrics, "backtest_metrics", run_id)
            btp = bt.predictions[bt.predictions.competition.isin(["BL1", "DFB", "UCL"])]
            _write(btp, "backtest_predictions", run_id)
            _write(bt.calibration, "calibration", run_id)
            _write(bt.importance, "feature_importance", run_id)
            _write(sims_out["BL1"][0], "sim_bundesliga", run_id)
            position.record_run(CURATED_DIR, as_of_ts, matches, sims_out["BL1"][0], CURRENT_SEASON)
            position.write_chart(CURATED_DIR, ROOT / "docs" / "images" / "bvb-matchday-position.svg",
                                 matches, CURRENT_SEASON, as_of_ts)
            _write(sims_out["UCL"][0], "sim_ucl", run_id)
            _write(ucl_ko, "sim_ucl_knockout", run_id)
            pdist = pd.concat([points_distribution(sims_out["BL1"][1], FOCUS_TEAM).assign(competition="BL1"),
                               points_distribution(sims_out["UCL"][1], FOCUS_TEAM).assign(competition="UCL")])
            _write(pdist, "sim_points_distribution", run_id)
            _write(bvb_matches(matches, feats, bt.predictions, preds), "bvb_matches", run_id)
            _write(pstats, "player_stats", run_id)
            _write(shares.assign(as_of=as_of_ts), "scoring_shares", run_id)
            _write(pfc, "player_forecasts", run_id)
            pub = absences.copy()
            for col in ("from_date", "until_date"):
                pub[col] = pd.to_datetime(pub[col], utc=True).dt.strftime("%Y-%m-%d").fillna("")
            _write(pub[players.ABSENCE_COLUMNS + ["origin"]], "absences", run_id)
            (CURATED_DIR / "model_params.json").write_text(json.dumps(params, indent=1, ensure_ascii=False),
                                                           encoding="utf-8")
        with step("quality"):
            qres = quality.run_all(ROOT, as_of=as_of_ts.to_pydatetime())
            metadb.record_quality(run_id, qres)
        failed = [r for r in qres if r["status"] != "passed"]
        status = "succeeded" if not failed else "succeeded_with_quality_issues"
        manifest = {
            "run_id": run_id, "as_of": as_of_ts.isoformat(), "product_version": version,
            "status": status, "steps": step.items, "simulations": sims,
            "ensemble_weights": bt.weights,
            "quality": {"checks": len(qres), "passed": len(qres) - len(failed), "failed": failed},
            "absences": {"applied": int(len(absences)), "feed": int(len(feed))},
            "sources": {"openligadb": "https://api.openligadb.de",
                        "football-data": "https://www.football-data.co.uk",
                        "api-football": "https://v3.football.api-sports.io/injuries"},
            "generated_at": metadb.now(),
        }
        (CURATED_DIR / "run_manifest.json").write_text(json.dumps(manifest, indent=1, default=str), encoding="utf-8")
        (CURATED_DIR / "quality_report.json").write_text(json.dumps(qres, indent=1, default=str), encoding="utf-8")
        card = cards.write_next_game_card(CURATED_DIR, as_of=as_of_ts)
        log.info("next-game card: %s", card.relative_to(ROOT) if card else "no open BVB fixture")
        log.info("outlook cards: %d written", len(cards.write_outlook_cards(CURATED_DIR)))
        log.info("README sections: %s", "rebuilt" if readme.write_readme(CURATED_DIR) else "no README")
        metadb.finish_run(run_id, status, step.items)
        return manifest
    except Exception as err:
        metadb.finish_run(run_id, "failed", step.items, message=repr(err))
        raise


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="bvb-predict", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run the full pipeline")
    r.add_argument("--refresh", action="store_true", help="re-download historical source files too")
    r.add_argument("--as-of", default=None, help="treat results after this UTC timestamp as unknown")
    r.add_argument("--sims", type=int, default=SIMULATIONS)
    r.add_argument("--no-feed-fetch", action="store_true",
                   help="read the injury feed from the cache only (for backfills); no API requests")
    sub.add_parser("quality", help="run contract checks against the published datasets")
    sub.add_parser("card", help="rebuild the README's cards and generated sections from the published datasets")
    g = sub.add_parser("gameday", help="one-page PDF for BVB's next match (dist/), with release notes")
    g.add_argument("--out", default=str(ROOT / "dist"), help="output folder")
    g.add_argument("--curated", default=str(CURATED_DIR), help="published data to read (e.g. an old snapshot)")
    g.add_argument("--tips", default=None, help="tip ledger for the record line (default: the one in --curated)")
    g.add_argument("--if-matchday", action="store_true", help="only if the match is on the as-of date (Berlin)")
    g.add_argument("--html", action="store_true", help="write HTML instead of PDF")
    s = sub.add_parser("sidecar", help="serve the product's discovery/observability/control ports")
    s.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.cmd == "run":
        manifest = run(refresh=args.refresh, as_of=args.as_of, sims=args.sims, fetch_feed=not args.no_feed_fetch)
        print(json.dumps({k: manifest[k] for k in ("run_id", "status", "as_of", "quality")}, indent=1, default=str))
    elif args.cmd == "quality":
        manifest_path = CURATED_DIR / "run_manifest.json"
        as_of = pd.Timestamp(json.loads(manifest_path.read_text())["as_of"]) if manifest_path.exists() else None
        res = quality.run_all(ROOT, as_of=as_of)
        failed = [x for x in res if x["status"] != "passed"]
        print(f"{len(res) - len(failed)}/{len(res)} checks passed")
        for f in failed:
            print("FAILED", f)
        raise SystemExit(1 if failed else 0)
    elif args.cmd == "card":
        path = cards.write_next_game_card()
        print(path.relative_to(ROOT) if path else "no open BVB fixture")
        for p in cards.write_outlook_cards():
            print(p.relative_to(ROOT))
        path = readme.write_readme()
        print(path.relative_to(ROOT) if path else "no README")
    elif args.cmd == "gameday":
        from pathlib import Path

        from .gameday import build
        res = build(Path(args.curated), Path(args.out), Path(args.tips) if args.tips else None,
                    if_matchday=args.if_matchday, html_only=args.html)
        print(json.dumps(res) if res else "")
    elif args.cmd == "sidecar":
        from .sidecar import serve
        serve(args.port)


if __name__ == "__main__":
    main()
