"""Générateur de transactions SYNTHÉTIQUES pour FraudShield (aucune donnée réelle).

Usage :
    python -m ml.data.generate_synthetic --n 20000 --out ml/data/synthetic_transactions.csv
    python -m ml.data.generate_synthetic --sample-import ml/data/sample_import.csv

Les schémas de fraude injectés (prise de contrôle, rafale, test de carte, montant
atypique, fraude « discrète ») sont fictifs et servent uniquement à la démonstration.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

CHANNEL_LIST = ["web", "mobile", "pos", "atm", "transfer"]
MERCHANTS = ["retail", "services", "food", "travel", "electronics", "utilities", "other"]
COUNTRIES = ["BJ", "TG", "NG", "CI", "GH", "SN"]
COUNTRY_P = [0.80, 0.06, 0.05, 0.04, 0.03, 0.02]
HOUR_W = np.array([1, 1, 1, 1, 1, 2, 4, 6, 8, 9, 9, 9, 9, 8, 8, 8, 8, 9, 9, 8, 6, 4, 3, 2], dtype=float)


def _hour_ts(rng, day_offsets, end, night=False, n=None):
    n = len(day_offsets)
    if night:
        hours = rng.integers(0, 6, size=n)
    else:
        hours = rng.choice(24, size=n, p=HOUR_W / HOUR_W.sum())
    secs = rng.integers(0, 3600, size=n)
    base = (end.normalize() - pd.to_timedelta(day_offsets, unit="D"))
    return base + pd.to_timedelta(hours, unit="h") + pd.to_timedelta(secs, unit="s")


def generate(n_tx: int = 20000, n_accounts: int = 900, days: int = 120, seed: int = 42,
             end: str | pd.Timestamp | None = None, fraud_target: float = 0.025) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    end_ts = pd.Timestamp(end if end is not None else "2026-11-01 23:59:59")
    end_ts = end_ts.tz_localize("UTC") if end_ts.tzinfo is None else end_ts.tz_convert("UTC")

    # --- Comptes -----------------------------------------------------------
    mu = rng.normal(9.2, 0.7, n_accounts)
    sigma = rng.uniform(0.3, 0.7, n_accounts)
    mean_amt = np.exp(mu + sigma ** 2 / 2)
    activity = rng.lognormal(0, 0.8, n_accounts)
    activity /= activity.sum()
    home = rng.choice(COUNTRIES, size=n_accounts, p=COUNTRY_P)
    ch_pref = rng.dirichlet([4, 4, 1.5, 0.8, 0.8], size=n_accounts)
    mc_pref = rng.dirichlet(np.ones(len(MERCHANTS)) * 1.2, size=n_accounts)
    devices = [[f"DEV-{rng.integers(10**5, 10**6)}" for _ in range(rng.integers(1, 4))] for _ in range(n_accounts)]
    acc_ref = [f"ACC-{rng.integers(10**5, 10**6)}" for _ in range(n_accounts)]
    acc_ref = list(dict.fromkeys(acc_ref))
    while len(acc_ref) < n_accounts:
        acc_ref.append(f"ACC-{rng.integers(10**6, 10**7)}")

    rows: list[dict] = []

    def add(ts, a, amount, channel, merchant, country, device, fraud):
        rows.append(dict(transaction_timestamp=ts, account_ref=acc_ref[a], amount=float(round(amount)),
                         currency="XOF", channel=channel, merchant_category=merchant,
                         country_code=country, device_ref=device, label_fraud=int(fraud)))

    # --- Fraudes injectées -------------------------------------------------
    n_fraud_rows_target = int(n_tx * fraud_target)
    n_fraud = 0
    patterns = ["takeover", "burst", "testing", "high_value", "stealth"]
    p_pat = [0.30, 0.22, 0.13, 0.22, 0.13]
    while n_fraud < n_fraud_rows_target:
        a = int(rng.choice(n_accounts, p=activity))
        pat = rng.choice(patterns, p=p_pat)
        t0 = _hour_ts(rng, np.array([rng.integers(1, days - 2)]), end_ts, night=bool(rng.random() < 0.5))[0]
        m = mean_amt[a]
        new_dev = f"DEV-{rng.integers(10**6, 10**7)}"
        other_c = str(rng.choice([c for c in COUNTRIES if c != home[a]]))
        if pat == "takeover":
            for k in range(int(rng.integers(1, 4))):
                add(t0 + pd.Timedelta(minutes=int(k * rng.integers(2, 15))), a, m * rng.uniform(4, 15),
                    rng.choice(["web", "mobile"]), rng.choice(["electronics", "travel", "other"]), other_c, new_dev, True)
                n_fraud += 1
        elif pat == "burst":
            k = int(rng.integers(5, 9))
            dev = new_dev if rng.random() < 0.5 else devices[a][0]
            for i in range(k):
                big = i == k - 1
                add(t0 + pd.Timedelta(seconds=int(i * rng.integers(40, 90))), a,
                    m * (rng.uniform(5, 12) if big else rng.uniform(0.3, 1.2)),
                    rng.choice(["mobile", "web"]), "electronics" if big else "retail", home[a], dev, True)
                n_fraud += 1
        elif pat == "testing":
            k = int(rng.integers(6, 13))
            for i in range(k):
                add(t0 + pd.Timedelta(seconds=int(i * rng.integers(20, 50))), a, rng.uniform(100, 600), "web",
                    "other", other_c, new_dev, True)
                n_fraud += 1
            add(t0 + pd.Timedelta(minutes=10), a, m * rng.uniform(2, 6), "web", "electronics", other_c, new_dev, True)
            n_fraud += 1
        elif pat == "high_value":
            add(t0, a, m * rng.uniform(8, 25), rng.choice(["pos", "atm"]), rng.choice(["retail", "travel", "other"]),
                home[a] if rng.random() < 0.5 else other_c, devices[a][0], True)
            n_fraud += 1
        else:  # stealth : difficile à détecter
            h = int(rng.choice(24, p=HOUR_W / HOUR_W.sum()))
            add(t0.normalize() + pd.Timedelta(hours=h, minutes=int(rng.integers(0, 60))), a, m * rng.uniform(1.5, 3.5),
                rng.choice(CHANNEL_LIST[:2]), rng.choice(MERCHANTS), home[a], devices[a][0], True)
            n_fraud += 1

    # --- Transactions normales --------------------------------------------
    n_norm = max(n_tx - n_fraud, 0)
    accs = rng.choice(n_accounts, size=n_norm, p=activity)
    offs = rng.uniform(0, days, size=n_norm)
    ts_all = _hour_ts(rng, offs.astype(int), end_ts)
    for i in range(n_norm):
        a = int(accs[i])
        amount = float(np.exp(rng.normal(mu[a], sigma[a])))
        if rng.random() < 0.03:  # gros paiement légitime (loyer, fournisseur…)
            amount *= rng.uniform(4, 10)
        country = home[a] if rng.random() < 0.97 else str(rng.choice(COUNTRIES))
        device = devices[a][int(rng.integers(0, len(devices[a])))] if rng.random() < 0.95 else f"DEV-{rng.integers(10**6, 10**7)}"
        add(ts_all[i], a, amount, str(rng.choice(CHANNEL_LIST, p=ch_pref[a])),
            str(rng.choice(MERCHANTS, p=mc_pref[a])), country, device, False)

    df = pd.DataFrame(rows)
    df["transaction_timestamp"] = pd.to_datetime(df["transaction_timestamp"], utc=True)
    df = df[df["transaction_timestamp"] <= end_ts].sort_values("transaction_timestamp", kind="mergesort").reset_index(drop=True)
    df.insert(0, "transaction_id", [f"TXN-{i + 1:06d}" for i in range(len(df))])
    df["transaction_timestamp"] = df["transaction_timestamp"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    return df


def make_import_sample(path: str | Path, seed: int = 11) -> None:
    """Petit fichier de démonstration (non étiqueté) avec quelques lignes volontairement invalides."""
    df = generate(n_tx=160, n_accounts=25, days=20, seed=seed, end="2026-11-12 18:00:00", fraud_target=0.05)
    df["transaction_id"] = df["transaction_id"].str.replace("TXN-", "IMP-")
    df["label_fraud"] = ""
    bad = pd.DataFrame([
        dict(transaction_id="IMP-BAD-01", account_ref="ACC-000001", transaction_timestamp="2026-11-10T10:00:00Z", amount=-50, currency="XOF", channel="web", merchant_category="retail", country_code="BJ", device_ref="DEV-1", label_fraud=""),
        dict(transaction_id="IMP-BAD-02", account_ref="ACC-000001", transaction_timestamp="pas-une-date", amount=1200, currency="XOF", channel="web", merchant_category="retail", country_code="BJ", device_ref="DEV-1", label_fraud=""),
        dict(transaction_id="IMP-BAD-03", account_ref="ACC-000001", transaction_timestamp="2026-11-10T10:00:00Z", amount=1200, currency="XOF", channel="", merchant_category="retail", country_code="BJ", device_ref="DEV-1", label_fraud=""),
        dict(transaction_id="IMP-BAD-04", account_ref="ACC-000001", transaction_timestamp="2026-11-10T10:00:00Z", amount="abc", currency="XOF", channel="web", merchant_category="retail", country_code="BJ", device_ref="DEV-1", label_fraud=""),
        dict(transaction_id="IMP-BAD-05", account_ref="ACC-000001", transaction_timestamp="2026-11-10T10:00:00Z", amount=900, currency="XO", channel="web", merchant_category="retail", country_code="BJ", device_ref="DEV-1", label_fraud=""),
        dict(transaction_id=df.loc[0, "transaction_id"], account_ref="ACC-000001", transaction_timestamp="2026-11-10T10:00:00Z", amount=900, currency="XOF", channel="web", merchant_category="retail", country_code="BJ", device_ref="DEV-1", label_fraud=""),
    ])
    out = pd.concat([df, bad], ignore_index=True)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(path, index=False)


def main() -> None:
    ap = argparse.ArgumentParser(description="Génère des transactions synthétiques")
    ap.add_argument("--n", type=int, default=20000)
    ap.add_argument("--accounts", type=int, default=900)
    ap.add_argument("--days", type=int, default=120)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="ml/data/synthetic_transactions.csv")
    ap.add_argument("--sample-import", default=None, help="écrit un petit fichier d'import de démonstration")
    args = ap.parse_args()
    if args.sample_import:
        make_import_sample(args.sample_import)
        print(f"Fichier d'exemple écrit : {args.sample_import}")
        return
    df = generate(args.n, args.accounts, args.days, args.seed)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.out, index=False)
    print(f"{len(df)} transactions écrites dans {args.out} (fraudes : {int(df.label_fraud.sum())}, {df.label_fraud.mean():.2%})")


if __name__ == "__main__":
    main()
