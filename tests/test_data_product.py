"""Contract tests: the published output ports honour their ODCS contracts."""

from __future__ import annotations

import pandas as pd
import pytest
import yaml

from bvb_predict.config import CURATED_DIR, PRODUCT_DIR, ROOT
from bvb_predict.quality import check_contract, load_contracts

PUBLISHED = (CURATED_DIR / "predictions.csv").exists()


def test_every_output_port_has_a_contract():
    odps = yaml.safe_load((PRODUCT_DIR / "odps.yaml").read_text(encoding="utf-8"))
    contract_ids = {c["id"] for c in load_contracts().values()}
    for port in odps["outputPorts"]:
        assert port["contractId"] in contract_ids, port["name"]


def test_contract_engine_detects_violations(tmp_path):
    (tmp_path / "data").mkdir()
    pd.DataFrame({"id": [1, 1], "p": [0.5, 1.5]}).to_csv(tmp_path / "data" / "x.csv", index=False)
    contract = {"name": "t", "schema": [{
        "name": "x", "physicalName": "data/x.csv",
        "properties": [{"name": "id", "unique": True, "required": True},
                       {"name": "p", "logicalTypeOptions": {"minimum": 0, "maximum": 1}}],
        "quality": [{"type": "library", "metric": "rowCount", "mustBeGreaterThan": 5}],
    }]}
    res = {r["rule"]: r["status"] for r in check_contract(contract, root=tmp_path)}
    assert res["id: unique"] == "failed"
    assert res["p: range"] == "failed"
    assert res["rowCount"] == "failed"
    assert res["id: required"] == "passed"


@pytest.mark.skipif(not PUBLISHED, reason="pipeline outputs not published yet")
@pytest.mark.parametrize("name", sorted(load_contracts()))
def test_published_datasets_pass_their_contract(name):
    contract = load_contracts()[name]
    # Freshness depends on the wall clock; check it against the run's as-of instead.
    manifest = pd.read_json(CURATED_DIR / "run_manifest.json", typ="series")
    as_of = pd.Timestamp(manifest["as_of"]).to_pydatetime()
    failed = [r for r in check_contract(contract, ROOT, as_of=as_of) if r["status"] != "passed"]
    assert not failed, failed


@pytest.mark.skipif(not PUBLISHED, reason="pipeline outputs not published yet")
def test_bvb_forecast_is_consistent_with_simulation():
    preds = pd.read_csv(CURATED_DIR / "predictions.csv")
    sim = pd.read_csv(CURATED_DIR / "sim_bundesliga.csv").set_index("team")
    bvb = preds[(preds.competition == "BL1") & ((preds.home_team == "Borussia Dortmund")
                                               | (preds.away_team == "Borussia Dortmund"))]
    home = bvb.home_team == "Borussia Dortmund"
    exp_pts = (3 * bvb.p_home.where(home, bvb.p_away) + bvb.p_draw).sum()
    row = sim.loc["Borussia Dortmund"]
    # The simulation samples from the scoreline matrices, which share the ensemble's
    # home/away split but keep the Poisson draw rate, so allow a small tolerance.
    assert row.exp_points - row.current_points == pytest.approx(exp_pts, rel=0.05)
