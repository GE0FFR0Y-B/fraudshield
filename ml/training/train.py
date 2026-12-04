"""Pipeline d'entraînement reproductible de FraudShield.

    python -m ml.training.train --data ml/data/synthetic_transactions.csv --version v1.0.0

Étapes : chargement → variables (anti-fuite) → découpage TEMPOREL train/validation/test →
baseline (régression logistique) + Random Forest + Gradient Boosting + Isolation Forest
(comparaison non supervisée) → choix du seuil sur la validation → évaluation sur le test →
analyse par segment (canal) → artefacts : model.joblib, metrics.json, model_card.md.

Le modèle produit est un CANDIDAT : il doit être approuvé puis activé dans l'application.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier, IsolationForest, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score, precision_score,
                             recall_score, roc_auc_score)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ml.features.engineering import FEATURE_COLUMNS, FEATURE_SCHEMA_VERSION, build_features
from ml.inference.scorer import ModelScorer

ARTIFACTS = Path(__file__).resolve().parents[1] / "artifacts"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def temporal_split(df: pd.DataFrame, train=0.6, val=0.2):
    ts = pd.to_datetime(df["transaction_timestamp"], utc=True)
    order = np.argsort(ts.to_numpy(), kind="mergesort")
    n = len(df)
    i1, i2 = int(n * train), int(n * (train + val))
    return order[:i1], order[i1:i2], order[i2:]


def metrics_at(y, proba, thr: float) -> dict:
    pred = (proba >= thr).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {
        "threshold": round(float(thr), 4),
        "precision": round(float(precision_score(y, pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y, pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y, pred, zero_division=0)), 4),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "false_positive_rate": round(float(fp / max(fp + tn, 1)), 4),
    }


def best_f1_threshold(y, proba) -> float:
    best_t, best_f = 0.5, -1.0
    for t in np.linspace(0.05, 0.95, 91):
        f = f1_score(y, (proba >= t).astype(int), zero_division=0)
        if f > best_f:
            best_t, best_f = float(t), f
    return best_t


def make_models(seed: int) -> dict:
    return {
        "logistic_regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, class_weight="balanced", C=0.5, random_state=seed)),
        "random_forest": RandomForestClassifier(n_estimators=250, min_samples_leaf=3, class_weight="balanced_subsample", n_jobs=-1, random_state=seed),
        "gradient_boosting": HistGradientBoostingClassifier(max_iter=250, learning_rate=0.07, max_leaf_nodes=15, class_weight="balanced", random_state=seed),
    }


def segment_report(df_test: pd.DataFrame, y, proba, thr: float) -> dict:
    out = {}
    for ch, idx in df_test.groupby(df_test["channel"].astype(str)).groups.items():
        pos = df_test.index.get_indexer(idx)
        yy, pp = y[pos], proba[pos]
        pred = (pp >= thr).astype(int)
        out[str(ch)] = {
            "n": int(len(pos)), "positives": int(yy.sum()),
            "precision": round(float(precision_score(yy, pred, zero_division=0)), 4) if pred.sum() else None,
            "recall": round(float(recall_score(yy, pred, zero_division=0)), 4) if yy.sum() else None,
            "alert_rate": round(float(pred.mean()), 4),
        }
    return out


def train(data_path: Path, version: str, seed: int = 42, out_dir: Path | None = None) -> Path:
    df = pd.read_csv(data_path)
    if "label_fraud" not in df or df["label_fraud"].isna().all():
        raise SystemExit("Le jeu d'entraînement doit contenir la colonne label_fraud (étiquettes).")
    df = df.dropna(subset=["label_fraud"]).reset_index(drop=True)
    y_all = df["label_fraud"].astype(int).to_numpy()
    X_all = build_features(df)  # variables passées uniquement (anti-fuite)
    tr, va, te = temporal_split(df)
    for name, idx in (("train", tr), ("validation", va), ("test", te)):
        if y_all[idx].sum() < 5:
            raise SystemExit(f"Pas assez de cas positifs dans le jeu {name}.")
    Xtr, ytr = X_all.iloc[tr].to_numpy(), y_all[tr]
    Xva, yva = X_all.iloc[va].to_numpy(), y_all[va]
    Xte, yte = X_all.iloc[te].to_numpy(), y_all[te]

    results, fitted = {}, {}
    for name, model in make_models(seed).items():
        model.fit(Xtr, ytr)
        pva = model.predict_proba(Xva)[:, 1]
        pte = model.predict_proba(Xte)[:, 1]
        thr = best_f1_threshold(yva, pva)
        results[name] = {
            "validation_pr_auc": round(float(average_precision_score(yva, pva)), 4),
            "test_pr_auc": round(float(average_precision_score(yte, pte)), 4),
            "test_roc_auc": round(float(roc_auc_score(yte, pte)), 4),
            "test_at_validation_threshold": metrics_at(yte, pte, thr),
            "test_at_alert_score_60": metrics_at(yte, pte, 0.60),
        }
        fitted[name] = (model, thr, pte)

    # Comparaison non supervisée (anomalies ≠ fraudes confirmées).
    iso = IsolationForest(n_estimators=200, contamination="auto", random_state=seed).fit(Xtr)
    s_te = -iso.score_samples(Xte)
    results["isolation_forest_unsupervised"] = {
        "test_pr_auc": round(float(average_precision_score(yte, s_te)), 4),
        "test_roc_auc": round(float(roc_auc_score(yte, s_te)), 4),
        "note": "Score d'anomalie non supervisé : candidat de comparaison, non utilisé en production.",
    }

    best = max(fitted, key=lambda k: results[k]["validation_pr_auc"])
    model, thr, pte = fitted[best]

    baseline = {c: float(v) for c, v in X_all.iloc[tr].median().items()}
    out = (out_dir or ARTIFACTS) / version
    out.mkdir(parents=True, exist_ok=True)
    metrics = {
        "version": version,
        "selected_model": best,
        "selection_criterion": "PR-AUC sur la validation (jeu temporel)",
        "decision_threshold": round(thr, 4),
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data": {
            "file": data_path.name, "sha256": sha256_file(data_path), "rows": int(len(df)),
            "positives": int(y_all.sum()), "positive_rate": round(float(y_all.mean()), 4),
            "split": {"train": int(len(tr)), "validation": int(len(va)), "test": int(len(te))},
            "split_method": "temporel : 60 % les plus anciennes / 20 % / 20 % les plus récentes",
        },
        "candidates": results,
        "test": results[best]["test_at_validation_threshold"] | {
            "pr_auc": results[best]["test_pr_auc"], "roc_auc": results[best]["test_roc_auc"]},
        "segments_by_channel": segment_report(df.iloc[te].reset_index(drop=True), yte, pte, thr),
        "environment": {"python": platform.python_version(), "scikit_learn": sklearn.__version__, "seed": seed},
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "features": FEATURE_COLUMNS,
        "warnings": [
            "Données SYNTHÉTIQUES : les performances ne préjugent pas des résultats en conditions réelles.",
            "Le score (0-100) est un indicateur de priorisation ; ce n'est pas une probabilité calibrée de fraude.",
        ],
    }
    joblib.dump({"estimator": model, "version": version, "feature_columns": FEATURE_COLUMNS,
                 "baseline": baseline, "metrics": metrics, "feature_schema_version": FEATURE_SCHEMA_VERSION,
                 "decision_threshold": thr}, out / "model.joblib", compress=3)
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")

    # Importance moyenne par occlusion sur un échantillon du jeu de test.
    scorer = ModelScorer.load(out)
    sample = X_all.iloc[te].sample(min(1500, len(te)), random_state=seed)
    probs = scorer.predict_proba(sample)
    exp = scorer.explain(sample, probs, top_k=30, min_delta=0.0)
    agg: dict[str, float] = {}
    for row in exp:
        for it in row:
            agg[it["feature"]] = agg.get(it["feature"], 0.0) + it["contribution"]
    imp = sorted(((k, v / len(exp)) for k, v in agg.items()), key=lambda x: -x[1])[:10]
    (out / "model_card.md").write_text(model_card(metrics, imp), encoding="utf-8")
    print(f"Modèle sélectionné : {best} | PR-AUC test = {metrics['test']['pr_auc']} | "
          f"précision = {metrics['test']['precision']} | rappel = {metrics['test']['recall']} | F1 = {metrics['test']['f1']}")
    print(f"Artefacts écrits dans {out}")
    return out


def model_card(m: dict, importance: list[tuple[str, float]]) -> str:
    t, c = m["test"], m["test"]["confusion_matrix"]
    rows = "\n".join(
        f"| {k} | {v.get('validation_pr_auc', '—')} | {v['test_pr_auc']} | {v['test_roc_auc']} |"
        for k, v in m["candidates"].items())
    seg = "\n".join(f"| {k} | {v['n']} | {v['positives']} | {v['precision']} | {v['recall']} | {v['alert_rate']} |"
                    for k, v in m["segments_by_channel"].items())
    imps = "\n".join(f"- `{k}` : {v:.3f}" for k, v in importance)
    return f"""# Fiche modèle / Model card — {m['version']}

**Modèle retenu / Selected model :** `{m['selected_model']}` (critère : {m['selection_criterion']})
**Entraîné le / Trained at :** {m['trained_at']}  |  **scikit-learn :** {m['environment']['scikit_learn']}
**Schéma de variables / Feature schema :** {m['feature_schema_version']}

## Usage prévu / Intended use
Aide à la priorisation d'alertes pour des analystes. Un score élevé n'est pas une preuve de fraude ;
toute décision requiert une validation humaine. / Decision-support only; a high score is not proof of fraud.

## Données / Data
Fichier `{m['data']['file']}` (SHA-256 `{m['data']['sha256'][:16]}…`), {m['data']['rows']} lignes,
{m['data']['positives']} positifs ({m['data']['positive_rate']:.2%}). Découpage : {m['data']['split_method']}.
**Jeu synthétique** — ne reflète pas un environnement réel.

## Résultats (jeu de test, seuil choisi sur la validation = {m['decision_threshold']})
| Précision | Rappel | F1 | PR-AUC | ROC-AUC | Taux de faux positifs |
|---|---|---|---|---|---|
| {t['precision']} | {t['recall']} | {t['f1']} | {t['pr_auc']} | {t['roc_auc']} | {t['false_positive_rate']} |

Matrice de confusion : TN={c['tn']} FP={c['fp']} FN={c['fn']} TP={c['tp']}

## Comparaison des candidats / Candidate comparison
| Modèle | PR-AUC validation | PR-AUC test | ROC-AUC test |
|---|---|---|---|
{rows}

## Analyse par canal / Segment analysis (test)
| Canal | N | Positifs | Précision | Rappel | Taux d'alerte |
|---|---|---|---|---|---|
{seg}

## Variables les plus influentes (occlusion moyenne, test)
{imps}

## Limites / Limitations
- Données synthétiques ; recalibrer et revalider sur des données réelles et autorisées avant tout usage opérationnel.
- Aucune variable sensible (origine, genre, religion…) n'est utilisée. Le pays de transaction n'est utilisé que sous forme de « nouveauté » par rapport aux habitudes du compte.
- Surveiller la dérive des données/scores ; réentraîner uniquement après revue, versionnage et approbation.
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="ml/data/synthetic_transactions.csv")
    ap.add_argument("--version", default="v1.0.0")
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    train(Path(a.data), a.version, a.seed)


if __name__ == "__main__":
    main()
