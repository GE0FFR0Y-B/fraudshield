"""Entraînement reproductible et contrôle des artefacts (petit jeu pour rester rapide)."""
import json

from ml.data.generate_synthetic import generate
from ml.inference.scorer import ModelScorer
from ml.features.engineering import build_features
from ml.training.train import train


def test_training_is_reproducible_and_artifacts_complete(tmp_path):
    df = generate(n_tx=4000, n_accounts=200, days=60, seed=5, fraud_target=0.04)
    csv = tmp_path / "d.csv"
    df.to_csv(csv, index=False)
    out1 = train(csv, "t1", seed=1, out_dir=tmp_path / "a")
    out2 = train(csv, "t1", seed=1, out_dir=tmp_path / "b")
    m1, m2 = (json.loads((o / "metrics.json").read_text()) for o in (out1, out2))
    assert m1["test"] == m2["test"] and m1["selected_model"] == m2["selected_model"]
    assert (out1 / "model.joblib").exists() and (out1 / "model_card.md").exists()
    assert m1["data"]["split_method"].startswith("temporel")  # découpage temporel, pas aléatoire
    assert 0 <= m1["test"]["pr_auc"] <= 1
    scorer = ModelScorer.load(out1)
    scores, factors = scorer.score(build_features(df.head(300)))
    assert len(scores) == 300 and ((scores >= 0) & (scores <= 100)).all()
