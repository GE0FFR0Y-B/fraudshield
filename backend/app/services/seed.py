"""Données de démonstration : utilisateurs, transactions synthétiques, alertes et investigations."""
from __future__ import annotations

import random
from datetime import timedelta

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import utcnow
from app.core.security import hash_password
from app.models import Alert, AlertEvent, Role, Transaction, User
from app.services import alerts as svc
from app.services import audit, bootstrap, scoring

DEMO_USERS = [
    ("Admin FraudShield", "admin@fraudshield.local", "admin", ["admin"], "fr"),
    ("Aïcha Analyste", "analyste@fraudshield.local", "analyste", ["analyst"], "fr"),
    ("Koffi Analyste", "analyste2@fraudshield.local", "analyste2", ["analyst"], "en"),
    ("Sam Superviseur", "superviseur@fraudshield.local", "superviseur", ["supervisor"], "fr"),
    ("Awa Auditrice", "auditeur@fraudshield.local", "auditeur", ["auditor"], "fr"),
]


def seed_users(db: Session) -> dict[str, User]:
    out = {}
    pw = hash_password(get_settings().demo_password)
    for name, email, username, roles, lang in DEMO_USERS:
        u = db.execute(select(User).where(User.email == email)).scalars().first()
        if u is None:
            u = User(name=name, email=email, username=username, password_hash=pw, language=lang,
                     roles=list(db.execute(select(Role).where(Role.name.in_(roles))).scalars()))
            db.add(u)
            db.flush()
            audit.record(db, None, "user.create", "user", u.id, {"email": email, "roles": roles, "seed": True})
        out[username] = u
    return out


def seed_demo_transactions(db: Session, users: dict[str, User], n: int = 1800, seed: int = 7) -> dict:
    from ml.data.generate_synthetic import generate
    now = utcnow()
    df = generate(n_tx=n, n_accounts=140, days=30, seed=seed, end=now - timedelta(hours=1), fraud_target=0.03)
    df["transaction_id"] = df["transaction_id"].str.replace("TXN-", "DEMO-")
    rows = [Transaction(external_id=r.transaction_id, account_ref=r.account_ref, occurred_at=pd.Timestamp(r.transaction_timestamp).to_pydatetime(),
                        amount=r.amount, currency=r.currency, channel=r.channel, merchant_category=r.merchant_category,
                        country_code=r.country_code, device_ref=r.device_ref, label_fraud=bool(r.label_fraud), data_json={"demo": "1"})
            for r in df.itertuples()]
    db.add_all(rows)
    db.flush()
    rows.sort(key=lambda t: (t.occurred_at, t.id))
    summary = scoring.score_transactions(db, rows)

    # Rejoue un historique réaliste : date de création = peu après la transaction, traitement par les analystes.
    rnd = random.Random(seed)
    alerts = db.execute(select(Alert).order_by(Alert.id)).scalars().all()
    analysts = [users["analyste"], users["analyste2"]]
    sup = users["superviseur"]
    for e in db.execute(select(AlertEvent).where(AlertEvent.event_type == "created")).scalars():
        pass
    for a in alerts:
        created = a.transaction.occurred_at + timedelta(minutes=rnd.randint(2, 30))
        a.created_at = min(created, now)
        a.due_at = a.created_at + timedelta(hours=4 if a.priority == "critical" else 24)
        for ev in db.execute(select(AlertEvent).where(AlertEvent.alert_id == a.id)).scalars():
            ev.created_at = a.created_at
        age_h = (now - a.created_at).total_seconds() / 3600
        r = rnd.random()
        if age_h < 6 or r < 0.18:
            continue  # reste « nouvelle »
        who = rnd.choice(analysts)
        svc.update_alert(db, a, who, assigned_to=who.id)
        a.first_action_at = a.created_at + timedelta(minutes=rnd.randint(10, 240))
        if r < 0.35:
            continue
        svc.update_alert(db, a, who, status="in_progress")
        if r < 0.5:
            svc.add_comment(db, a, who, "Vérification en cours auprès du titulaire du compte. / Verifying with the account holder.")
            continue
        if r < 0.58:
            svc.update_alert(db, a, who, status="pending")
            continue
        truth = bool(a.transaction.label_fraud)
        concl = "confirmed" if (truth if rnd.random() < 0.9 else not truth) else "not_confirmed"
        reason = ("Fraude avérée après contact client. / Fraud confirmed after customer contact." if concl == "confirmed"
                  else "Opération légitime validée par le client. / Legitimate operation confirmed by the customer.")
        svc.conclude(db, a, who, concl, reason, None)
        if concl == "not_confirmed" or rnd.random() < 0.7:
            svc.close(db, a, sup if concl == "confirmed" else who)
            a.closed_at = a.created_at + timedelta(hours=rnd.randint(1, 30))
    db.flush()
    return {"transactions": len(rows), "alerts": len(alerts), "levels": summary.levels}


def seed_all(db: Session, demo_data: bool = True) -> dict:
    bootstrap.ensure_base(db)
    users = seed_users(db)
    info: dict = {"users": len(users)}
    if demo_data and db.execute(select(Transaction.id).limit(1)).first() is None:
        info |= seed_demo_transactions(db, users)
    db.commit()
    return info
