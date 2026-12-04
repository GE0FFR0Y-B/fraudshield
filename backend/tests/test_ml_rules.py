import numpy as np
import pandas as pd

from app.services.rules_engine import evaluate_rules, validate_params
from app.core.errors import AppError
from ml.features.engineering import FEATURE_COLUMNS, build_features
import pytest


def frame(n=30, seed=0):
    rng = np.random.default_rng(seed)
    ts = pd.Timestamp("2026-10-01", tz="UTC") + pd.to_timedelta(np.sort(rng.integers(0, 86400 * 20, n)), unit="s")
    return pd.DataFrame({"transaction_id": [f"X{i}" for i in range(n)], "account_ref": rng.choice(["A", "B"], n),
                         "transaction_timestamp": ts, "amount": rng.uniform(1000, 20000, n), "currency": "XOF",
                         "channel": rng.choice(["web", "mobile"], n), "merchant_category": "retail",
                         "country_code": "BJ", "device_ref": "D1"})


def test_no_future_leakage():
    df = frame(60)
    a = build_features(df.iloc[:40])
    b = build_features(df).iloc[:40]
    assert np.allclose(a.values, b.values)
    assert list(a.columns) == FEATURE_COLUMNS


def test_history_changes_features_but_not_shape():
    df = frame(40)
    with_hist = build_features(df.iloc[30:], history=df.iloc[:30])
    without = build_features(df.iloc[30:])
    assert with_hist.shape == without.shape
    assert with_hist["history_count"].sum() > without["history_count"].sum()


class R:  # règle minimale
    def __init__(self, code, rule_type, weight, cfg, active=True):
        self.code, self.rule_type, self.weight, self.condition_config, self.is_active = code, rule_type, weight, cfg, active
        self.name_i18n = {"fr": code, "en": code}


def test_rules_trigger_on_burst_and_amount():
    base = frame(20)
    base["account_ref"] = "A"
    burst = pd.DataFrame({"transaction_id": [f"B{i}" for i in range(6)], "account_ref": "A", "currency": "XOF", "channel": "web",
                          "transaction_timestamp": pd.Timestamp("2026-11-05 03:00", tz="UTC") + pd.to_timedelta(np.arange(6) * 30, unit="s"),
                          "amount": [500000] * 6, "merchant_category": "retail", "country_code": "BJ", "device_ref": "D1"})
    df = pd.concat([base, burst], ignore_index=True)
    f = build_features(df)
    rules = [R("V", "velocity_count", 30, {"min_count": 5, "window": "1h"}), R("A", "amount_ratio", 35, {"min_ratio": 8, "min_history": 5, "min_amount": 25000}),
             R("OFF", "amount_absolute", 99, {"threshold": 1}, active=False)]
    scores, trig = evaluate_rules(rules, f, df)
    assert scores[:20].max() < 30            # transactions normales : pas d'alerte
    assert scores[20] >= 35                  # 1re opération de la rafale : montant très supérieur aux habitudes
    assert scores[-1] >= 30                  # dernière opération : fréquence anormale
    assert all(t["code"] != "OFF" for row in trig for t in row)  # règle inactive ignorée


def test_rule_params_validation():
    assert validate_params("amount_absolute", {"threshold": 5000})["currency"] == "XOF"
    with pytest.raises(AppError):
        validate_params("amount_absolute", {"threshold": -1})
    with pytest.raises(AppError):
        validate_params("amount_absolute", {"evil": 1})
