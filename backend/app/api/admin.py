"""Règles, paramètres, modèles ML, audit, tableau de bord et rapports."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import has_perm, request_ip, require
from app.api.serializers import alert_out, page
from app.core.database import get_db, utcnow
from app.core.errors import AppError
from app.models import Alert, AuditLog, ModelVersion, Rule, User
from app.repositories.queries import alerts_query
from app.schemas.api import RuleCreate, RuleUpdate
from app.services import audit, dashboard, model_registry, reports, rules_engine
from app.services import settings_service as cfg_svc

router = APIRouter()

# ------------------------------------------------------------------ Tableau de bord
dash = APIRouter(prefix="/dashboard", tags=["Tableau de bord"])


@dash.get("/summary")
def dashboard_summary(date_from: datetime | None = None, date_to: datetime | None = None,
                      db: Session = Depends(get_db), user: User = Depends(require("dashboard:read"))):
    data = dashboard.summary(db, date_from, date_to)
    if has_perm(user, "audit:read"):
        rows = db.execute(select(AuditLog).order_by(AuditLog.id.desc()).limit(8)).scalars().all()
        data["recent_activity"] = [{"id": r.id, "action": r.action, "actor": r.actor_label, "resource_type": r.resource_type,
                                    "resource_id": r.resource_id, "created_at": r.created_at} for r in rows]
    else:
        data["recent_activity"] = None
    return data


# ------------------------------------------------------------------ Rapports
rep = APIRouter(prefix="/reports", tags=["Rapports"])


@rep.get("/summary.pdf")
def report_pdf(request: Request, lang: str = Query("fr", pattern="^(fr|en)$"), date_from: datetime | None = None,
               date_to: datetime | None = None, db: Session = Depends(get_db), user: User = Depends(require("reports:export"))):
    data = dashboard.summary(db, date_from, date_to)
    pdf = reports.summary_pdf(data, lang, user.name)
    audit.record(db, user, "report.export", "report", "summary.pdf", {"from": str(data["period"]["from"]), "to": str(data["period"]["to"])}, request_ip(request))
    db.commit()
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="fraudshield_report_{utcnow():%Y%m%d}.pdf"'})


@rep.get("/alerts.csv")
def report_alerts_csv(request: Request, status: list[str] | None = Query(None), priority: str | None = None,
                      channel: str | None = None, date_from: datetime | None = None, date_to: datetime | None = None,
                      min_score: float | None = None, overdue: bool | None = None, q: str | None = None,
                      db: Session = Depends(get_db), user: User = Depends(require("reports:export"))):
    stmt = alerts_query(user, status, priority, None, channel, date_from, date_to, min_score, overdue, q).order_by(Alert.id.desc()).limit(50000)
    show = has_perm(user, "transactions:view_refs")
    rows = []
    for a in db.execute(stmt).scalars().unique():
        o = alert_out(a, show)
        rows.append([o["id"], o["transaction"]["external_id"], o["transaction"]["account_ref"], o["transaction"]["amount"], o["transaction"]["currency"],
                     o["transaction"]["channel"], o["score"], o["risk_level"], o["priority"], o["status"],
                     (o["assigned_to"] or {}).get("name", ""), o["created_at"].isoformat(), o["due_at"].isoformat() if o["due_at"] else "",
                     o["conclusion"] or "", o["closure_reason"] or ""])
    header = ["alert_id", "transaction_id", "account_ref", "amount", "currency", "channel", "score", "risk_level", "priority", "status",
              "assigned_to", "created_at", "due_at", "conclusion", "closure_reason"]
    audit.record(db, user, "report.export", "report", "alerts.csv", {"rows": len(rows), "generated_at": utcnow().isoformat()}, request_ip(request))
    db.commit()
    return Response(reports.to_csv(header, rows), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="fraudshield_alerts_{utcnow():%Y%m%d}.csv"'})


@rep.get("/audit.csv")
def report_audit_csv(request: Request, db: Session = Depends(get_db), user: User = Depends(require("audit:read", "reports:export"))):
    logs = db.execute(select(AuditLog).order_by(AuditLog.id.desc()).limit(50000)).scalars().all()
    rows = [[l.id, l.created_at.isoformat(), l.actor_label, l.action, l.resource_type, l.resource_id, str(l.metadata_json), l.ip or ""] for l in logs]
    audit.record(db, user, "report.export", "report", "audit.csv", {"rows": len(rows)}, request_ip(request))
    db.commit()
    return Response(reports.to_csv(["id", "created_at", "actor", "action", "resource_type", "resource_id", "metadata", "ip"], rows),
                    media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="fraudshield_audit.csv"'})


# ------------------------------------------------------------------ Audit
aud = APIRouter(prefix="/audit", tags=["Audit"])


@aud.get("")
def list_audit(action: str | None = None, actor: str | None = None, resource_type: str | None = None,
               date_from: datetime | None = None, date_to: datetime | None = None,
               page_no: int = Query(1, alias="page", ge=1), page_size: int = Query(30, ge=1, le=200),
               db: Session = Depends(get_db), _: User = Depends(require("audit:read"))):
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action.like(f"{action}%"))
    if actor:
        stmt = stmt.where(func.lower(AuditLog.actor_label).like(f"%{actor.lower()}%"))
    if resource_type:
        stmt = stmt.where(AuditLog.resource_type == resource_type)
    if date_from:
        stmt = stmt.where(AuditLog.created_at >= date_from)
    if date_to:
        stmt = stmt.where(AuditLog.created_at <= date_to)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(stmt.order_by(AuditLog.id.desc()).limit(page_size).offset((page_no - 1) * page_size)).scalars().all()
    items = [{"id": r.id, "created_at": r.created_at, "actor": r.actor_label, "action": r.action, "resource_type": r.resource_type,
              "resource_id": r.resource_id, "metadata": r.metadata_json, "ip": r.ip} for r in rows]
    return page(items, total, page_no, page_size)


@aud.get("/verify")
def verify_audit(db: Session = Depends(get_db), _: User = Depends(require("audit:read"))):
    return audit.verify_chain(db)


# ------------------------------------------------------------------ Règles
rules = APIRouter(prefix="/rules", tags=["Règles"])


def rule_out(r: Rule) -> dict:
    return {"id": r.id, "code": r.code, "rule_type": r.rule_type, "name": r.name_i18n, "description": r.description_i18n,
            "justification": r.justification, "weight": r.weight, "is_active": r.is_active, "version": r.version,
            "condition_config": r.condition_config, "activated_at": r.activated_at, "updated_at": r.updated_at}


def _bump_rules_version(db: Session, user: User) -> int:
    v = int(cfg_svc.get(db, "rules_version")) + 1
    cfg_svc.set_value(db, "rules_version", v, user)
    return v


@rules.get("")
def list_rules(db: Session = Depends(get_db), _: User = Depends(require("rules:read"))):
    return {"items": [rule_out(r) for r in db.execute(select(Rule).order_by(Rule.code)).scalars()],
            "rules_version": cfg_svc.get(db, "rules_version"), "types": list(rules_engine.RULE_SCHEMAS)}


@rules.post("", status_code=201)
def create_rule(body: RuleCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(require("rules:write"))):
    if db.execute(select(Rule).where(Rule.code == body.code)).scalars().first():
        raise AppError(409, "rule_code_taken")
    cfg = rules_engine.validate_params(body.rule_type, body.condition_config)
    r = Rule(code=body.code, rule_type=body.rule_type, name_i18n=body.name_i18n.model_dump(), description_i18n=body.description_i18n.model_dump(),
             justification=body.justification, weight=body.weight, is_active=body.is_active, condition_config=cfg, version=1,
             activated_at=utcnow() if body.is_active else None, updated_by=user.id)
    db.add(r)
    db.flush()
    v = _bump_rules_version(db, user)
    audit.record(db, user, "rule.create", "rule", r.id, {"code": r.code, "rules_version": v}, request_ip(request))
    db.commit()
    return rule_out(r)


@rules.patch("/{rule_id}")
def update_rule(rule_id: int, body: RuleUpdate, request: Request, db: Session = Depends(get_db), user: User = Depends(require("rules:write"))):
    r = db.get(Rule, rule_id)
    if r is None:
        raise AppError(404, "not_found")
    before = {"weight": r.weight, "is_active": r.is_active, "condition_config": r.condition_config, "version": r.version}
    ch = body.model_dump(exclude_unset=True)
    if "condition_config" in ch and ch["condition_config"] is not None:
        r.condition_config = rules_engine.validate_params(r.rule_type, ch["condition_config"])
    if ch.get("weight") is not None:
        r.weight = ch["weight"]
    if ch.get("is_active") is not None and ch["is_active"] != r.is_active:
        r.is_active = ch["is_active"]
        r.activated_at = utcnow() if r.is_active else r.activated_at
    if ch.get("name_i18n"):
        r.name_i18n = ch["name_i18n"]
    if ch.get("description_i18n"):
        r.description_i18n = ch["description_i18n"]
    if ch.get("justification") is not None:
        r.justification = ch["justification"]
    if r.rule_type == "new_country" and r.is_active and len((r.justification or "").strip()) < 10:
        raise AppError(422, "geo_rule_needs_justification")  # critères géographiques : justification obligatoire
    r.version += 1
    v = _bump_rules_version(db, user)
    r.updated_by = user.id
    audit.record(db, user, "rule.update", "rule", r.id, {"code": r.code, "before": before, "after": {"weight": r.weight, "is_active": r.is_active, "condition_config": r.condition_config, "version": r.version}, "rules_version": v}, request_ip(request))
    db.commit()
    return rule_out(r)


# ------------------------------------------------------------------ Paramètres
sett = APIRouter(prefix="/settings", tags=["Paramètres"])


@sett.get("")
def get_settings_route(db: Session = Depends(get_db), _: User = Depends(require("settings:read"))):
    return cfg_svc.get_all(db)


@sett.put("")
def put_settings(body: dict, request: Request, db: Session = Depends(get_db), user: User = Depends(require("settings:write"))):
    clean = cfg_svc.validate(body)
    before = cfg_svc.get_all(db)
    merged_thr = {**before["thresholds"], **clean.get("thresholds", {})} if "thresholds" in clean else before["thresholds"]
    if clean.get("alert_min_score") is not None and clean["alert_min_score"] < merged_thr["moderate"]:
        raise AppError(422, "alert_min_score_invalid")
    for k, v in clean.items():
        cfg_svc.set_value(db, k, v, user)
    audit.record(db, user, "settings.update", "settings", ",".join(clean), {"before": {k: before[k] for k in clean}, "after": clean}, request_ip(request))
    db.commit()
    return cfg_svc.get_all(db)


# ------------------------------------------------------------------ Modèles ML
models = APIRouter(prefix="/models", tags=["Modèles ML"])


def model_out(m: ModelVersion) -> dict:
    return {"id": m.id, "version": m.version, "status": m.status, "metrics": m.metrics_json, "created_at": m.created_at,
            "approved_at": m.approved_at, "activated_at": m.activated_at, "approved_by": m.approved_by, "created_by": m.created_by}


@models.get("")
def list_models(db: Session = Depends(get_db), _: User = Depends(require("models:read"))):
    return [model_out(m) for m in db.execute(select(ModelVersion).order_by(ModelVersion.id.desc())).scalars()]


@models.post("/register", status_code=201)
def register(db: Session = Depends(get_db), user: User = Depends(require("models:register"))):
    created = model_registry.register_artifacts(db, user)
    db.commit()
    return {"registered": [m.version for m in created]}


def _model(db: Session, model_id: int) -> ModelVersion:
    m = db.get(ModelVersion, model_id)
    if m is None:
        raise AppError(404, "not_found")
    return m


@models.post("/{model_id}/approve")
def approve(model_id: int, db: Session = Depends(get_db), user: User = Depends(require("models:approve"))):
    m = model_registry.approve(db, _model(db, model_id), user)
    db.commit()
    return model_out(m)


@models.post("/{model_id}/activate")
def activate(model_id: int, db: Session = Depends(get_db), user: User = Depends(require("models:activate"))):
    m = model_registry.activate(db, _model(db, model_id), user)
    db.commit()
    return model_out(m)


for _r in (dash, rep, aud, rules, sett, models):
    router.include_router(_r)
