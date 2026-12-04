"""Moteur de règles métier explicables, configurables et versionnées."""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.core.errors import AppError

# type -> {param: (min, max, default)}
RULE_SCHEMAS: dict[str, dict[str, tuple]] = {
    "amount_ratio": {"min_ratio": (1, 1000, 8), "min_history": (1, 100, 5), "min_amount": (0, 1e12, 25000)},
    "amount_absolute": {"threshold": (1, 1e13, 1_000_000)},
    "velocity_count": {"min_count": (2, 1000, 5)},
    "velocity_sum": {"min_sum": (1, 1e13, 1_500_000)},
    "rapid_succession": {"max_gap_seconds": (1, 86400, 120), "min_count_1h": (2, 100, 3)},
    "habit_deviation": {"min_zscore": (1, 100, 4), "min_history": (3, 100, 5)},
    "new_channel": {},
    "new_device": {},
    "new_country": {},
    "night_high_amount": {"min_amount": (1, 1e13, 150000), "start_hour": (0, 23, 0), "end_hour": (0, 23, 5)},
    "signal_combination": {"min_signals": (2, 20, 3), "max_signal_weight": (1, 100, 20)},
}
STRING_PARAMS = {"currency": "XOF", "window": "1h"}  # paramètres textuels optionnels
WINDOWS = ("1h", "24h")


def validate_params(rule_type: str, params: dict) -> dict:
    if rule_type not in RULE_SCHEMAS:
        raise AppError(422, "rule_type_unknown", rule_type=rule_type)
    schema = RULE_SCHEMAS[rule_type]
    clean: dict = {}
    for k, v in (params or {}).items():
        if k in schema:
            lo, hi, _ = schema[k]
            try:
                num = float(v)
            except (TypeError, ValueError):
                raise AppError(422, "rule_params_invalid", param=k)
            if not lo <= num <= hi:
                raise AppError(422, "rule_params_invalid", param=k)
            clean[k] = int(num) if float(num).is_integer() else num
        elif k == "currency" and isinstance(v, str) and len(v) == 3 and v.isalpha():
            clean[k] = v.upper()
        elif k == "window" and v in WINDOWS and rule_type == "velocity_count":
            clean[k] = v
        else:
            raise AppError(422, "rule_params_invalid", param=k)
    for k, (_, _, default) in schema.items():
        clean.setdefault(k, default)
    if rule_type == "velocity_count":
        clean.setdefault("window", "1h")
    if rule_type in ("amount_absolute", "velocity_sum", "night_high_amount"):
        clean.setdefault("currency", "XOF")
    return clean


def _p(cfg: dict, rule_type: str, key: str):
    return cfg.get(key, RULE_SCHEMAS[rule_type][key][2])


def evaluate_rules(rules: list, feats: pd.DataFrame, tx: pd.DataFrame) -> tuple[np.ndarray, list[list[dict]]]:
    """Retourne (score_règles 0-100, règles déclenchées par ligne) pour chaque transaction."""
    n = len(feats)
    amount = tx["amount"].to_numpy(dtype=float)
    currency = tx["currency"].astype(str).str.upper().to_numpy()
    triggered: list[list[dict]] = [[] for _ in range(n)]
    totals = np.zeros(n)
    active = [r for r in rules if r.is_active]

    def fire(rule, mask: np.ndarray, detail) -> None:
        for i in np.flatnonzero(mask):
            triggered[i].append({"code": rule.code, "type": rule.rule_type, "weight": rule.weight,
                                 "name": rule.name_i18n, "detail": detail(i)})
            totals[i] += rule.weight

    f = feats
    for r in sorted(active, key=lambda x: x.rule_type == "signal_combination"):
        t, c = r.rule_type, r.condition_config or {}
        if t == "amount_ratio":
            ratio = f["amount_ratio_mean"].to_numpy()
            m = (f["history_count"].to_numpy() >= _p(c, t, "min_history")) & (ratio >= _p(c, t, "min_ratio")) & (amount >= _p(c, t, "min_amount"))
            fire(r, m, lambda i: {"ratio": round(float(ratio[i]), 1), "threshold": _p(c, t, "min_ratio")})
        elif t == "amount_absolute":
            m = (amount >= _p(c, t, "threshold")) & (currency == c.get("currency", "XOF"))
            fire(r, m, lambda i: {"amount": float(amount[i]), "threshold": _p(c, t, "threshold")})
        elif t == "velocity_count":
            w = c.get("window", "1h")
            cnt = f[f"tx_count_{w}"].to_numpy() + 1
            m = cnt >= _p(c, t, "min_count")
            fire(r, m, lambda i: {"count": int(cnt[i]), "window": w, "threshold": _p(c, t, "min_count")})
        elif t == "velocity_sum":
            s = np.expm1(f["sum_24h_log"].to_numpy()) + amount
            m = (s >= _p(c, t, "min_sum")) & (currency == c.get("currency", "XOF"))
            fire(r, m, lambda i: {"sum": round(float(s[i])), "threshold": _p(c, t, "min_sum")})
        elif t == "rapid_succession":
            gap = np.expm1(f["time_since_prev_log"].to_numpy())
            m = (f["is_first_tx"].to_numpy() == 0) & (gap <= _p(c, t, "max_gap_seconds")) & (f["tx_count_1h"].to_numpy() + 1 >= _p(c, t, "min_count_1h"))
            fire(r, m, lambda i: {"gap_seconds": round(float(gap[i])), "count_1h": int(f["tx_count_1h"].iloc[i]) + 1})
        elif t == "habit_deviation":
            z = f["amount_zscore"].to_numpy()
            m = (f["history_count"].to_numpy() >= _p(c, t, "min_history")) & (z >= _p(c, t, "min_zscore"))
            fire(r, m, lambda i: {"zscore": round(float(z[i]), 1), "threshold": _p(c, t, "min_zscore")})
        elif t in ("new_channel", "new_device", "new_country"):
            col = {"new_channel": "channel_new", "new_device": "device_new", "new_country": "country_new"}[t]
            fire(r, f[col].to_numpy() >= 0.5, lambda i: {})
        elif t == "night_high_amount":
            h = f["hour"].to_numpy()
            s, e = _p(c, t, "start_hour"), _p(c, t, "end_hour")
            in_night = (h >= s) & (h <= e) if s <= e else (h >= s) | (h <= e)
            m = in_night & (amount >= _p(c, t, "min_amount")) & (currency == c.get("currency", "XOF"))
            fire(r, m, lambda i: {"hour": int(h[i]), "amount": float(amount[i])})
        elif t == "signal_combination":
            maxw, minsig = _p(c, t, "max_signal_weight"), _p(c, t, "min_signals")
            counts = np.array([sum(1 for x in triggered[i] if x["weight"] <= maxw) for i in range(n)])
            fire(r, counts >= minsig, lambda i: {"signals": int(counts[i]), "threshold": minsig})
    return np.minimum(totals, 100.0), triggered
