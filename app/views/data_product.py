from __future__ import annotations

import pandas as pd
import streamlit as st
import yaml

from common import load_json, metadb, page_setup
from bvb_predict.config import PRODUCT_DIR
from bvb_predict.quality import load_contracts

LINEAGE = """
digraph {
  rankdir=LR; node [shape=box, style="rounded,filled", fillcolor="#f9f9f9", color="#c2c2c2",
  fontname="Helvetica", fontsize=11]; edge [color="#9c9c9c"];
  subgraph cluster_in { label="input ports"; color="#e7e7e7"; fontname="Helvetica";
    oldb [label="OpenLigaDB\\nBL1 · BL2 · DFB · UCL"]; fd [label="football-data.co.uk\\nshots · xG · odds · 10 leagues"]; }
  matches [label="matches\\n(curated)", fillcolor="#cce3fd"];
  feats [label="features\\nElo · Colley · PageRank\\nrolling form · rest"];
  pois [label="Poisson / Dixon-Coles\\nweekly walk-forward"];
  clf [label="classifiers\\nElo LR · LogReg · RF · GBM"];
  ens [label="weighted ensemble"];
  sim [label="Monte Carlo\\n10k seasons"];
  subgraph cluster_out { label="output ports"; color="#e7e7e7"; fontname="Helvetica";
    o1 [label="predictions", fillcolor="#cce3fd"]; o2 [label="season_simulation", fillcolor="#cce3fd"];
    o3 [label="team_ratings", fillcolor="#cce3fd"]; o4 [label="model_performance", fillcolor="#cce3fd"];
    o5 [label="bvb_matches", fillcolor="#cce3fd"]; }
  oldb -> matches; fd -> matches; matches -> feats; matches -> pois; feats -> clf; pois -> clf; pois -> ens;
  clf -> ens; ens -> o1; ens -> sim; sim -> o2; feats -> o3; pois -> o3; ens -> o4; ens -> o5; matches -> o5;
}
"""


def render() -> None:
    page_setup("data-product")
    st.title("Data product")
    odps = yaml.safe_load((PRODUCT_DIR / "odps.yaml").read_text(encoding="utf-8"))
    manifest = load_json("run_manifest.json")
    st.markdown(f"**{odps['name']}** · version `{odps['version']}` · status `{odps['status']}` · "
                f"type `{odps['type']}` · domain `{odps['domain']}`")
    st.write(odps["description"]["purpose"])
    st.caption("Built along the playbook *Building Data Products*: ODPS product descriptor, one ODCS contract per "
               "output port as the source of truth for metadata and quality rules, an embedded metaDb for "
               "state, and a sidecar with discovery, observability and control endpoints.")

    st.subheader("Lineage")
    st.graphviz_chart(LINEAGE, width="stretch")

    st.subheader("Latest run")
    if manifest:
        q = manifest["quality"]
        c = st.columns(4)
        c[0].metric("Status", "✅ " + manifest["status"] if manifest["status"] == "succeeded" else "⚠️ " + manifest["status"])
        c[1].metric("As of", pd.Timestamp(manifest["as_of"]).strftime("%d %b %y"),
                    help=pd.Timestamp(manifest["as_of"]).strftime("%d %b %Y %H:%M UTC"))
        c[2].metric("Checks passed", f"{q['passed']}/{q['checks']}")
        c[3].metric("Run id", manifest["run_id"])
        st.dataframe(pd.DataFrame(manifest["steps"]), hide_index=True)
    qr = load_json("quality_report.json")
    if qr:
        df = pd.DataFrame(qr)
        df["status"] = df["status"].map({"passed": "✅ passed", "failed": "❌ failed"})
        df[["observed", "expected"]] = df[["observed", "expected"]].astype(str)
        with st.expander(f"Contract checks ({len(df)})", expanded=False):
            st.dataframe(df[["status", "contract", "dataset", "rule", "dimension", "observed", "expected"]],
                         hide_index=True, width="stretch")

    st.subheader("Ports")
    ports = pd.DataFrame(odps["outputPorts"])
    st.markdown("**Output ports**")
    st.dataframe(ports[["name", "version", "contractId", "description"]], hide_index=True, width="stretch")
    st.markdown("**Input ports**")
    st.dataframe(pd.DataFrame(odps["inputPorts"])[["name", "version", "description"]], hide_index=True,
                 width="stretch")
    st.markdown("**Management ports** (`python -m bvb_predict.pipeline sidecar`)")
    st.dataframe(pd.DataFrame(odps["managementPorts"]), hide_index=True, width="stretch")

    st.subheader("Contracts (ODCS)")
    for name, contract in load_contracts().items():
        with st.expander(f"{name} · {contract['id']} · v{contract['version']}"):
            st.write(contract["description"]["purpose"])
            st.caption("Limitations: " + contract["description"].get("limitations", "–"))
            st.code(yaml.safe_dump(contract, sort_keys=False, allow_unicode=True), language="yaml")

    runs = metadb.query("SELECT run_id, started_at, finished_at, status, as_of FROM pipeline_runs "
                        "ORDER BY started_at DESC LIMIT 10")
    if runs:
        st.subheader("Run history (metaDb)")
        st.dataframe(pd.DataFrame(runs), hide_index=True, width="stretch")
    with st.expander("Product descriptor (ODPS)"):
        st.code(yaml.safe_dump(odps, sort_keys=False, allow_unicode=True), language="yaml")
