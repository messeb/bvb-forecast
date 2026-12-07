"""Central configuration: paths, sources, seasons and model hyperparameters."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
CURATED_DIR = DATA_DIR / "curated"
METADB_PATH = DATA_DIR / "metadb.sqlite"
PRODUCT_DIR = ROOT / "data_product"
CONTRACTS_DIR = PRODUCT_DIR / "contracts"

# A match counts as decided only this long after kickoff (90 minutes, half time, stoppage, extra time
# and penalties). Matches that kicked off within this window before ``as_of`` are still open.
RESULT_DELAY_HOURS = 2.5
FOCUS_TEAM = "Borussia Dortmund"

# Season label -> calendar year the season starts in (OpenLigaDB convention).
CURRENT_SEASON = 2026
HISTORY_SEASONS = [2023, 2024, 2025, 2026]

# OpenLigaDB shortcut per (competition, season). The UCL feed changes its shortcut
# almost every year, so the mapping is explicit rather than guessed.
OPENLIGADB_FEEDS: dict[tuple[str, int], str] = {
    ("BL1", 2023): "bl1",
    ("BL1", 2024): "bl1",
    ("BL1", 2025): "bl1",
    ("BL1", 2026): "bl1",
    ("BL2", 2023): "bl2",
    ("BL2", 2024): "bl2",
    ("BL2", 2025): "bl2",
    ("BL2", 2026): "bl2",
    ("DFB", 2023): "dfb",
    ("DFB", 2024): "dfb",
    ("DFB", 2025): "dfb",
    ("DFB", 2026): "dfb",
    ("UCL", 2023): "champion1",
    ("UCL", 2024): "ucl24",
    ("UCL", 2025): "ucl",
    ("UCL", 2026): "ucl",
}

# football-data.co.uk divisions: German leagues are used to enrich OpenLigaDB rows
# (shots, xG, odds); foreign leagues add domestic results for UCL opponents so their
# strength is not estimated from 6 to 10 European games alone.
FOOTBALLDATA_ENRICH = ["D1", "D2"]
FOOTBALLDATA_FOREIGN = ["E0", "SP1", "I1", "F1", "N1", "P1", "B1", "T1", "G1", "SC0"]

COMPETITION_NAMES = {
    "BL1": "Bundesliga",
    "BL2": "2. Bundesliga",
    "DFB": "DFB-Pokal",
    "UCL": "UEFA Champions League",
    "E0": "Premier League",
    "SP1": "LaLiga",
    "I1": "Serie A",
    "F1": "Ligue 1",
    "N1": "Eredivisie",
    "P1": "Primeira Liga",
    "B1": "Belgian Pro League",
    "T1": "Süper Lig",
    "G1": "Greek Super League",
    "SC0": "Scottish Premiership",
}
FOCUS_COMPETITIONS = ["BL1", "DFB", "UCL"]

HTTP_TIMEOUT = 60
USER_AGENT = "bvb-prediction-data-product/1.0 (+research; contact via repository)"


@dataclass(frozen=True)
class EloParams:
    start: float = 1500.0
    # Prior by league tier for teams the engine has never seen.
    start_by_competition: dict[str, float] = field(
        default_factory=lambda: {
            "BL1": 1550.0, "E0": 1600.0, "SP1": 1570.0, "I1": 1570.0, "F1": 1530.0,
            "BL2": 1400.0, "N1": 1450.0, "P1": 1450.0, "B1": 1420.0, "T1": 1430.0,
            "G1": 1400.0, "SC0": 1380.0, "UCL": 1450.0, "DFB": 1250.0,
        }
    )
    k: float = 20.0
    k_by_competition: dict[str, float] = field(
        default_factory=lambda: {"UCL": 30.0, "DFB": 20.0}
    )
    home_advantage: float = 60.0
    season_regression: float = 0.20  # pull towards league mean between seasons


@dataclass(frozen=True)
class PoissonParams:
    half_life_days: float = 240.0  # time-decay weight for Dixon-Coles style fitting
    alpha: float = 0.002  # ridge penalty (per-sample) for team effects
    lookback_days: int = 800
    max_goals: int = 10


ELO = EloParams()
POISSON = PoissonParams()

SIMULATIONS = 10_000
RANDOM_SEED = 2026
