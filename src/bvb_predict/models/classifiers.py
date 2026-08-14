"""Outcome classifiers (playbook ch. 5 and 6).

* ``elo``:   multinomial logistic regression on the Elo difference only
* ``logreg``: multinomial (softmax) logistic regression on all features
* ``forest``: random forest (bagging + feature randomness), robust baseline
* ``gbm``:   histogram gradient boosting (XGBoost-style sequential trees)

All emit probabilities for the classes H / D / A in that order.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ..config import RANDOM_SEED

CLASSES = ["H", "D", "A"]
ELO_FEATURES = ["elo_diff", "hfa", "is_cup", "is_ucl"]
POISSON_FEATURES = ["pois_lam_home", "pois_lam_away", "pois_p_home", "pois_p_draw", "pois_p_away"]


def make_models() -> dict:
    return {
        "elo": make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                             LogisticRegression(max_iter=2000, C=1.0)),
        "logreg": make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler(),
                                LogisticRegression(max_iter=4000, C=0.05)),
        "forest": make_pipeline(SimpleImputer(strategy="median"),
                                RandomForestClassifier(n_estimators=400, min_samples_leaf=25, max_features="sqrt",
                                                       n_jobs=-1, random_state=RANDOM_SEED, oob_score=True)),
        # Shallow, strongly regularised boosting: tuned on the 2025/26 validation season
        # (deeper trees overfit the ~4.5k-match training season).
        "gbm": HistGradientBoostingClassifier(learning_rate=0.05, max_iter=80, max_depth=2,
                                              min_samples_leaf=100, l2_regularization=5.0,
                                              early_stopping=False, random_state=RANDOM_SEED),
    }


def feature_sets(all_features: list[str]) -> dict[str, list[str]]:
    full = list(dict.fromkeys(all_features + POISSON_FEATURES))
    return {"elo": ELO_FEATURES, "logreg": full, "forest": full, "gbm": full}


def predict_proba(model, x: pd.DataFrame) -> np.ndarray:
    """Probabilities in CLASSES order regardless of the estimator's class order."""
    proba = model.predict_proba(x)
    classes = list(model.classes_)
    return np.column_stack([proba[:, classes.index(c)] for c in CLASSES])


def fit_all(train: pd.DataFrame, target: pd.Series, all_features: list[str]) -> dict:
    fitted = {}
    sets = feature_sets(all_features)
    for name, model in make_models().items():
        model.fit(train[sets[name]], target)
        fitted[name] = (model, sets[name])
    return fitted


def predict_all(fitted: dict, frame: pd.DataFrame) -> dict[str, np.ndarray]:
    return {name: predict_proba(model, frame[cols]) for name, (model, cols) in fitted.items()}
