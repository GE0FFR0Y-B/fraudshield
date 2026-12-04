"""Ingénierie des variables (features) de FraudShield.

Un SEUL chemin de code est utilisé pour l'entraînement, le scoring par lot et le
scoring unitaire. Règle anti-fuite : les variables d'une transaction n'utilisent
que des transactions STRICTEMENT antérieures (horodatage, puis ordre d'arrivée).

Single code path for training, batch scoring and online scoring. Anti-leakage:
features only use strictly earlier transactions of the same account.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

FEATURE_SCHEMA_VERSION = "1.0"

CHANNELS = ["web", "mobile", "pos", "atm", "transfer", "api"]
MERCHANT_CATEGORIES = ["retail", "services", "food", "travel", "electronics", "utilities", "other"]

BASE_COLUMNS = [
    "amount_log", "hour", "is_night", "is_weekend",
    "tx_count_1h", "tx_count_24h", "sum_24h_log", "time_since_prev_log", "is_first_tx",
    "amount_ratio_mean", "amount_zscore", "history_count",
    "channel_new", "country_new", "device_new", "completeness",
]
CHANNEL_COLUMNS = [f"channel_{c}" for c in CHANNELS]
MERCHANT_COLUMNS = [f"merchant_{m}" for m in MERCHANT_CATEGORIES]
FEATURE_COLUMNS = BASE_COLUMNS + CHANNEL_COLUMNS + MERCHANT_COLUMNS

# Groupes pour l'explicabilité (les colonnes one-hot sont expliquées ensemble).
FEATURE_GROUPS: dict[str, list[str]] = {c: [c] for c in BASE_COLUMNS}
FEATURE_GROUPS["channel"] = CHANNEL_COLUMNS
FEATURE_GROUPS["merchant_category"] = MERCHANT_COLUMNS

REQUIRED_INPUT = ["transaction_id", "account_ref", "transaction_timestamp", "amount", "channel"]
OPTIONAL_INPUT = ["merchant_category", "country_code", "device_ref"]
MIN_HISTORY_FOR_HABITS = 3


def _has_text(v) -> bool:
    return isinstance(v, str) and v.strip() != ""


def _prepare(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=range(len(df)))
    out["transaction_id"] = df["transaction_id"].astype(str).to_numpy()
    acc = df["account_ref"].to_numpy() if "account_ref" in df else [None] * len(df)
    out["account_ref"] = [a if _has_text(a) else f"__anon__{t}" for a, t in zip(acc, out["transaction_id"])]
    out["ts"] = pd.to_datetime(df["transaction_timestamp"], utc=True).to_numpy()
    out["ts"] = pd.to_datetime(out["ts"], utc=True)
    out["amount"] = pd.to_numeric(df["amount"], errors="coerce").astype(float).fillna(0.0).to_numpy()
    out["channel"] = df["channel"].astype(str).str.lower().str.strip().to_numpy()
    for col in OPTIONAL_INPUT:
        out[col] = df[col].astype(object).to_numpy() if col in df else [None] * len(df)
    return out


def build_features(tx: pd.DataFrame, history: pd.DataFrame | None = None) -> pd.DataFrame:
    """Calcule les variables de `tx` (index conservé) en s'appuyant sur `history` + `tx`.

    `history` : transactions déjà connues (mêmes colonnes) servant uniquement de passé.
    """
    if len(tx) == 0:
        return pd.DataFrame(columns=FEATURE_COLUMNS, index=tx.index, dtype=float)

    cur = _prepare(tx)
    cur["_target"] = True
    cur["_order"] = np.arange(1, len(cur) + 1)
    cur["_pos"] = np.arange(len(cur))
    if history is not None and len(history):
        hist = _prepare(history)
        hist["_target"] = False
        hist["_order"] = -np.arange(len(hist), 0, -1)
        hist["_pos"] = -1
        all_df = pd.concat([hist, cur], ignore_index=True)
    else:
        all_df = cur

    epoch = pd.Timestamp("1970-01-01", tz="UTC")
    all_df["t"] = (all_df["ts"] - epoch).dt.total_seconds().astype(float)
    all_df = all_df.sort_values(["t", "_order"], kind="mergesort").reset_index(drop=True)

    n = len(all_df)
    cols = {k: np.zeros(n) for k in BASE_COLUMNS}
    for _, grp in all_df.groupby("account_ref", sort=False):
        pos = grp.index.to_numpy()
        ts = grp["t"].to_numpy()
        amt = grp["amount"].to_numpy()
        m = len(pos)
        idx = np.arange(m)
        p_sum = np.concatenate([[0.0], np.cumsum(amt)])
        p_sq = np.concatenate([[0.0], np.cumsum(amt ** 2)])
        left_1h = np.minimum(np.searchsorted(ts, ts - 3600, side="left"), idx)
        left_24h = np.minimum(np.searchsorted(ts, ts - 86400, side="left"), idx)
        cols["tx_count_1h"][pos] = idx - left_1h
        cols["tx_count_24h"][pos] = idx - left_24h
        cols["sum_24h_log"][pos] = np.log1p(p_sum[idx] - p_sum[left_24h])
        gap = np.full(m, 30 * 86400.0)
        if m > 1:
            gap[1:] = np.minimum(ts[1:] - ts[:-1], 30 * 86400.0)
        cols["time_since_prev_log"][pos] = np.log1p(np.maximum(gap, 0))
        cols["is_first_tx"][pos] = (idx == 0).astype(float)
        mean = np.where(idx > 0, p_sum[idx] / np.maximum(idx, 1), 0.0)
        var = np.where(idx > 0, p_sq[idx] / np.maximum(idx, 1) - mean ** 2, 0.0)
        std = np.maximum(np.sqrt(np.maximum(var, 0.0)), 0.1 * mean + 1e-6)
        ratio = np.where(idx > 0, amt / np.maximum(mean, 1e-6), 1.0)
        z = np.where(idx >= MIN_HISTORY_FOR_HABITS, (amt - mean) / std, 0.0)
        cols["amount_ratio_mean"][pos] = np.clip(ratio, 0, 50)
        cols["amount_zscore"][pos] = np.clip(z, -10, 10)
        cols["history_count"][pos] = np.minimum(idx, 50)

        # Nouveauté (canal / pays / appareil) vis-à-vis de l'historique du compte.
        seen_ch: set = set()
        seen_co: set = set()
        seen_dev: set = set()
        ch = grp["channel"].to_numpy()
        co = grp["country_code"].to_numpy()
        dv = grp["device_ref"].to_numpy()
        for i in range(m):
            p = pos[i]
            enough = i >= MIN_HISTORY_FOR_HABITS
            has_k = _has_text(co[i])
            has_d = _has_text(dv[i])
            cols["channel_new"][p] = float(enough and ch[i] not in seen_ch)
            cols["country_new"][p] = float(enough and has_k and bool(seen_co) and co[i] not in seen_co)
            cols["device_new"][p] = float(enough and has_d and bool(seen_dev) and dv[i] not in seen_dev)
            seen_ch.add(ch[i])
            if has_k:
                seen_co.add(co[i])
            if has_d:
                seen_dev.add(dv[i])

    hours = all_df["ts"].dt.hour.to_numpy()
    cols["hour"] = hours.astype(float)
    cols["is_night"] = (hours <= 5).astype(float)
    cols["is_weekend"] = (all_df["ts"].dt.dayofweek.to_numpy() >= 5).astype(float)
    cols["amount_log"] = np.log1p(np.maximum(all_df["amount"].to_numpy(), 0))
    present = np.zeros(n)
    for c in OPTIONAL_INPUT:
        present += np.array([_has_text(v) for v in all_df[c].to_numpy()], dtype=float)
    cols["completeness"] = present / len(OPTIONAL_INPUT)

    feats = pd.DataFrame(cols)
    for c in CHANNELS:
        feats[f"channel_{c}"] = (all_df["channel"] == c).astype(float).to_numpy()
    merch = np.array([str(v).lower().strip() if _has_text(v) else "" for v in all_df["merchant_category"].to_numpy()])
    for mcat in MERCHANT_CATEGORIES:
        feats[f"merchant_{mcat}"] = (merch == mcat).astype(float)
    feats = feats[FEATURE_COLUMNS]
    mask = all_df["_target"].to_numpy(dtype=bool)
    feats = feats[mask].copy()
    feats["_pos"] = all_df["_pos"].to_numpy()[mask]
    feats = feats.sort_values("_pos").drop(columns="_pos")
    feats.index = tx.index
    return feats.astype(float)
