"""Inférence : chargement d'un artefact de modèle et scoring + explications.

Les explications sont obtenues par « occlusion » : pour chaque groupe de variables,
on remplace les valeurs par la valeur de référence (médiane d'entraînement) et on
mesure la baisse de probabilité. Méthode indépendante du modèle, simple et stable.
Ce n'est PAS une preuve de causalité : c'est une aide à la lecture du score.
"""
from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from ml.features.engineering import FEATURE_COLUMNS, FEATURE_GROUPS, FEATURE_SCHEMA_VERSION


class ModelScorer:
    def __init__(self, bundle: dict, path: Path):
        self.bundle = bundle
        self.path = path
        self.estimator = bundle["estimator"]
        self.version: str = bundle["version"]
        self.feature_columns: list[str] = bundle["feature_columns"]
        self.baseline: pd.Series = pd.Series(bundle["baseline"])
        self.metrics: dict = bundle.get("metrics", {})
        if bundle.get("feature_schema_version") != FEATURE_SCHEMA_VERSION:
            raise ValueError("feature schema mismatch between model artifact and code")

    @classmethod
    def load(cls, artifact_dir: str | Path) -> "ModelScorer":
        path = Path(artifact_dir)
        bundle = joblib.load(path / "model.joblib")
        return cls(bundle, path)

    def predict_proba(self, feats: pd.DataFrame) -> np.ndarray:
        if len(feats) == 0:
            return np.zeros(0)
        return self.estimator.predict_proba(feats[self.feature_columns].to_numpy())[:, 1]

    def explain(self, feats: pd.DataFrame, base_probs: np.ndarray, top_k: int = 5, min_delta: float = 0.01) -> list[list[dict]]:
        """Retourne, pour chaque ligne, les facteurs qui augmentent le plus la probabilité."""
        n = len(feats)
        if n == 0:
            return []
        X = feats[self.feature_columns].copy()
        deltas: dict[str, np.ndarray] = {}
        for group, cols in FEATURE_GROUPS.items():
            Xo = X.copy()
            for c in cols:
                Xo[c] = float(self.baseline.get(c, 0.0))
            deltas[group] = base_probs - self.predict_proba(Xo)
        out: list[list[dict]] = []
        for i in range(n):
            items = []
            for group, d in deltas.items():
                if d[i] >= min_delta:
                    items.append({"feature": group, "contribution": round(float(d[i]), 4),
                                  "value": _display_value(group, feats.iloc[i])})
            items.sort(key=lambda x: -x["contribution"])
            out.append(items[:top_k])
        return out

    def score(self, feats: pd.DataFrame, explain_min_score: float = 30.0) -> tuple[np.ndarray, list[list[dict]]]:
        """Retourne (scores 0-100, facteurs). Les facteurs ne sont calculés que pour les scores ≥ explain_min_score."""
        probs = self.predict_proba(feats)
        scores = probs * 100.0
        factors: list[list[dict]] = [[] for _ in range(len(feats))]
        mask = scores >= explain_min_score
        if mask.any():
            sub = feats[mask]
            exp = self.explain(sub, probs[mask])
            for k, i in enumerate(np.flatnonzero(mask)):
                factors[i] = exp[k]
        return scores, factors


def _display_value(group: str, row: pd.Series):
    if group == "channel":
        for c in FEATURE_GROUPS["channel"]:
            if row[c] >= 0.5:
                return c.replace("channel_", "")
        return None
    if group == "merchant_category":
        for c in FEATURE_GROUPS["merchant_category"]:
            if row[c] >= 0.5:
                return c.replace("merchant_", "")
        return None
    v = float(row[group])
    if group.endswith("_log"):  # valeur lisible : montant en devise ou durée en secondes
        v = float(np.expm1(v))
    return round(v, 2)
