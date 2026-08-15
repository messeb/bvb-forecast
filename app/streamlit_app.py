"""BVB Match Prediction - Streamlit front end of the data product.

    uv run streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

from views import data_product, explorer, fixtures, overview, performance, players, season, team  # noqa: E402

st.set_page_config(page_title="BVB Match Prediction", page_icon="⚽", layout="wide")

pages = [
    st.Page(overview.render, title="Overview", icon=":material/dashboard:", default=True),
    st.Page(fixtures.render, title="Fixtures & forecasts", icon=":material/event:", url_path="fixtures"),
    st.Page(season.render, title="Season projection", icon=":material/leaderboard:", url_path="season"),
    st.Page(team.render, title="BVB form & ratings", icon=":material/monitoring:", url_path="form"),
    st.Page(players.render, title="Players & absences", icon=":material/person:", url_path="players"),
    st.Page(explorer.render, title="Match explorer", icon=":material/sports_soccer:", url_path="explorer"),
    st.Page(performance.render, title="Model performance", icon=":material/fact_check:", url_path="performance"),
    st.Page(data_product.render, title="Data product", icon=":material/inventory_2:", url_path="data-product"),
]
st.navigation(pages).run()
