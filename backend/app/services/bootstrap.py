"""Initialisation idempotente : rôles, règles par défaut, modèle initial."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.core.security import ROLES
from app.models import ModelVersion, Role, Rule
from app.services import audit, model_registry

DEFAULT_RULES = [
    dict(code="R-AMT-01", rule_type="amount_ratio", weight=35, active=True,
         name={"fr": "Montant très supérieur aux habitudes du compte", "en": "Amount far above the account's habits"},
         desc={"fr": "Le montant dépasse nettement la moyenne historique du compte.", "en": "The amount is far above the account's historical average."},
         just="Écart à l'historique propre au compte : pas de critère personnel.", cfg={"min_ratio": 8, "min_history": 5, "min_amount": 25000}),
    dict(code="R-AMT-02", rule_type="amount_absolute", weight=30, active=True,
         name={"fr": "Montant inhabituellement élevé", "en": "Unusually high amount"},
         desc={"fr": "Le montant dépasse un seuil absolu (XOF).", "en": "The amount exceeds an absolute threshold (XOF)."},
         just="Seuil de démonstration à calibrer avec le métier.", cfg={"threshold": 1000000, "currency": "XOF"}),
    dict(code="R-VEL-01", rule_type="velocity_count", weight=30, active=True,
         name={"fr": "Fréquence anormale sur 1 heure", "en": "Abnormal frequency within 1 hour"},
         desc={"fr": "Trop d'opérations sur le même compte en une heure.", "en": "Too many operations on the same account within one hour."},
         just="Détection de rafales (test de carte, prise de contrôle).", cfg={"min_count": 5, "window": "1h"}),
    dict(code="R-VEL-02", rule_type="velocity_sum", weight=25, active=True,
         name={"fr": "Cumul élevé sur 24 heures", "en": "High cumulative amount over 24 hours"},
         desc={"fr": "La somme des opérations sur 24 h dépasse un seuil.", "en": "The 24-hour total exceeds a threshold."},
         just="Cumul de montants fractionnés.", cfg={"min_sum": 1500000, "currency": "XOF"}),
    dict(code="R-SEQ-01", rule_type="rapid_succession", weight=20, active=True,
         name={"fr": "Opérations très rapprochées", "en": "Operations in rapid succession"},
         desc={"fr": "Plusieurs opérations espacées de quelques secondes ou minutes.", "en": "Several operations within seconds or minutes of each other."},
         just="Comportement automatisé possible.", cfg={"max_gap_seconds": 120, "min_count_1h": 3}),
    dict(code="R-HAB-01", rule_type="habit_deviation", weight=25, active=True,
         name={"fr": "Écart statistique important aux habitudes", "en": "Large statistical deviation from habits"},
         desc={"fr": "Le montant s'écarte fortement de la distribution historique du compte.", "en": "The amount deviates strongly from the account's historical distribution."},
         just="Écart à l'historique du compte.", cfg={"min_zscore": 4, "min_history": 5}),
    dict(code="R-CHN-01", rule_type="new_channel", weight=10, active=True,
         name={"fr": "Canal jamais utilisé par le compte", "en": "Channel never used by the account"},
         desc={"fr": "Signal faible : premier usage d'un canal.", "en": "Weak signal: first use of a channel."},
         just="Signal faible, utile en combinaison.", cfg={}),
    dict(code="R-DEV-01", rule_type="new_device", weight=10, active=True,
         name={"fr": "Appareil jamais vu pour ce compte", "en": "Device never seen for this account"},
         desc={"fr": "Signal faible : nouvel appareil (référence pseudonymisée).", "en": "Weak signal: new device (pseudonymised reference)."},
         just="Signal faible, référence pseudonymisée.", cfg={}),
    dict(code="R-GEO-01", rule_type="new_country", weight=15, active=False,
         name={"fr": "Pays inhabituel pour le compte", "en": "Unusual country for the account"},
         desc={"fr": "Pays différent de ceux déjà observés pour le compte.", "en": "Country differs from those already seen on the account."},
         just="", cfg={}),
    dict(code="R-NGT-01", rule_type="night_high_amount", weight=15, active=True,
         name={"fr": "Montant élevé la nuit", "en": "High amount at night"},
         desc={"fr": "Opération de montant élevé entre 00h et 05h (UTC).", "en": "High-value operation between 00:00 and 05:00 (UTC)."},
         just="Plage horaire peu active ; à ajuster selon le fuseau et le métier.", cfg={"min_amount": 150000, "start_hour": 0, "end_hour": 5, "currency": "XOF"}),
    dict(code="R-CMB-01", rule_type="signal_combination", weight=20, active=True,
         name={"fr": "Combinaison de signaux faibles", "en": "Combination of weak signals"},
         desc={"fr": "Plusieurs signaux faibles cumulés justifient un examen.", "en": "Several weak signals together justify a review."},
         just="Évite d'ignorer des signaux faibles cumulés.", cfg={"min_signals": 3, "max_signal_weight": 20}),
]


def ensure_base(db: Session) -> None:
    have = {r.name for r in db.execute(select(Role)).scalars()}
    for name, desc in ROLES.items():
        if name not in have:
            db.add(Role(name=name, description=desc))
    codes = {c for (c,) in db.execute(select(Rule.code))}
    for d in DEFAULT_RULES:
        if d["code"] not in codes:
            db.add(Rule(code=d["code"], rule_type=d["rule_type"], weight=d["weight"], is_active=d["active"], name_i18n=d["name"],
                        description_i18n=d["desc"], justification=d["just"], condition_config=d["cfg"], version=1,
                        activated_at=utcnow() if d["active"] else None))
    db.flush()
    # Modèle initial : enregistré, approuvé et activé par le système (une seule fois).
    if db.execute(select(ModelVersion.id).limit(1)).first() is None:
        created = model_registry.register_artifacts(db, None)
        if created:
            best = sorted(created, key=lambda m: m.version)[-1]
            best.status, best.approved_at = "approved", utcnow()
            model_registry.activate(db, best, None)
            audit.record(db, None, "model.bootstrap", "model", best.id, {"version": best.version, "note": "initial activation"})
    db.flush()
