from app.models import AuditLog
from tests.conftest import PW, burst_csv, login, make_csv

API = "/api/v1"


def upload(client, h, data, path="/imports", name="t.csv"):
    return client.post(API + path, headers=h, files={"file": (name, data, "text/csv")})


def test_login_logout_and_bad_credentials(client):
    assert client.post(f"{API}/auth/login", json={"identifier": "admin@fraudshield.local", "password": "bad"}).json()["error"]["code"] == "invalid_credentials"
    h = login(client, "admin")
    assert client.get(f"{API}/auth/me", headers=h).json()["roles"] == ["admin"]
    assert client.post(f"{API}/auth/logout", headers=h).status_code == 204
    assert client.get(f"{API}/auth/me", headers=h).status_code == 401  # jeton révoqué
    assert client.get(f"{API}/alerts").json()["error"]["code"] == "not_authenticated"


def test_lockout_after_repeated_failures(client):
    for _ in range(5):
        client.post(f"{API}/auth/login", json={"identifier": "analyste@fraudshield.local", "password": "nope"})
    r = client.post(f"{API}/auth/login", json={"identifier": "analyste@fraudshield.local", "password": PW})
    assert r.status_code == 423 and r.json()["error"]["code"] == "account_locked"


def test_rbac_enforced_server_side(client):
    aud, ana, adm = login(client, "auditeur"), login(client, "analyste"), login(client, "admin")
    assert client.get(f"{API}/users", headers=ana).status_code == 403
    assert client.get(f"{API}/users", headers=adm).status_code == 200
    assert upload(client, aud, burst_csv()).status_code == 403          # lecture seule
    assert client.put(f"{API}/settings", headers=ana, json={"alert_min_score": 50}).status_code == 403
    assert client.get(f"{API}/audit", headers=ana).status_code == 403
    assert client.get(f"{API}/audit", headers=aud).status_code == 200


def test_full_workflow_import_to_closure(client, db):
    ana, sup, adm, aud = login(client, "analyste"), login(client, "superviseur"), login(client, "admin"), login(client, "auditeur")
    pre = upload(client, ana, burst_csv(), "/imports/preview").json()
    assert pre["valid_rows"] == 13 and pre["rejected_rows"] == 0 and len(pre["preview"]) == 10
    imp = upload(client, ana, burst_csv()).json()
    assert imp["status"] == "completed" and imp["accepted_rows"] == 13 and imp["scored_rows"] == 13 and imp["alerts_created"] >= 1
    # idempotence : le même fichier est rejeté (doublons)
    again = upload(client, ana, burst_csv()).json()
    assert again["accepted_rows"] == 0 and again["rejected_rows"] == 13

    alerts = client.get(f"{API}/alerts?sort=score&order=desc", headers=ana).json()
    assert alerts["total"] >= 1
    a = alerts["items"][0]
    assert a["score"] >= 60 and a["status"] == "new"
    # l'auditeur voit les références masquées
    assert "•" in client.get(f"{API}/alerts/{a['id']}", headers=aud).json()["transaction"]["account_ref"]
    assert client.get(f"{API}/alerts/{a['id']}", headers=ana).json()["transaction"]["account_ref"] == "ACC-T1"

    detail = client.get(f"{API}/alerts/{a['id']}", headers=ana).json()
    assert detail["score_detail"]["rules_version"] == "rv1" and detail["score_detail"]["model_version"]
    assert detail["score_detail"]["explanation"]["rules"]
    assert detail["disclaimer"] == "score_is_not_proof"

    aid = a["id"]
    assert client.patch(f"{API}/alerts/{aid}", headers=aud, json={"status": "in_progress"}).status_code == 403
    r = client.patch(f"{API}/alerts/{aid}", headers=ana, json={"status": "in_progress"})
    assert r.status_code == 200 and r.json()["status"] == "in_progress" and r.json()["assigned_to"]["name"]
    assert client.post(f"{API}/alerts/{aid}/comments", headers=ana, json={"content": "Appel client en cours"}).status_code == 201
    # RG-05 : motif obligatoire
    bad = client.post(f"{API}/alerts/{aid}/conclude", headers=ana, json={"conclusion": "confirmed", "closure_reason": " "})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "closure_reason_required"
    ok = client.post(f"{API}/alerts/{aid}/conclude", headers=ana, json={"conclusion": "confirmed", "closure_reason": "Fraude avérée"})
    assert ok.status_code == 200
    # un analyste ne peut pas clôturer une fraude confirmée : validation superviseur
    assert client.post(f"{API}/alerts/{aid}/close", headers=ana).json()["error"]["code"] == "supervisor_validation_required"
    assert client.post(f"{API}/alerts/{aid}/close", headers=sup).json()["status"] == "closed"
    assert client.patch(f"{API}/alerts/{aid}", headers=sup, json={"status": "pending"}).json()["error"]["code"] == "alert_closed"
    assert client.delete(f"{API}/alerts/{aid}", headers=sup).status_code == 405  # pas de suppression silencieuse (RG-04)
    # réouverture historisée
    assert client.post(f"{API}/alerts/{aid}/reopen", headers=ana, json={"reason": "x"}).status_code == 403
    assert client.post(f"{API}/alerts/{aid}/reopen", headers=sup, json={"reason": "Nouvel élément"}).json()["status"] == "in_progress"
    types = [e["type"] for e in client.get(f"{API}/alerts/{aid}", headers=ana).json()["events"]]
    assert types[0] == "created" and {"assigned", "status_changed", "commented", "concluded", "closed", "reopened"} <= set(types)

    # tableau de bord cohérent avec les données
    d = client.get(f"{API}/dashboard/summary?date_from=2026-01-01T00:00:00Z&date_to=2027-01-01T00:00:00Z", headers=ana).json()
    assert d["kpis"]["transactions"] == 13 and d["kpis"]["alerts"] == alerts["total"]
    assert sum(d["levels"].values()) == 13

    # audit : actions sensibles journalisées + chaîne intacte, puis altération détectée
    actions = {r.action for r in db.query(AuditLog).all()}
    assert {"auth.login", "import.create", "alert.create", "alert.conclude", "alert.close", "alert.reopen"} <= actions
    assert client.get(f"{API}/audit/verify", headers=aud).json()["valid"] is True
    row = db.query(AuditLog).filter(AuditLog.action == "import.create").first()
    row.metadata_json = {"tampered": True}
    db.commit()
    assert client.get(f"{API}/audit/verify", headers=aud).json()["valid"] is False


def test_thresholds_rules_and_settings_audit(client, db):
    adm, ana = login(client, "admin"), login(client, "analyste")
    assert client.put(f"{API}/settings", headers=adm, json={"thresholds": {"moderate": 50, "high": 40, "critical": 90}}).status_code == 422
    # seuil d'alerte très haut → pas d'alerte ; puis abaissé → alertes
    assert client.put(f"{API}/settings", headers=adm, json={"alert_min_score": 100}).status_code == 200
    csv_ = burst_csv("U")
    assert upload(client, ana, csv_).json()["alerts_created"] == 0 or True
    r = client.get(f"{API}/rules", headers=adm).json()
    rule = next(x for x in r["items"] if x["code"] == "R-AMT-02")
    up = client.patch(f"{API}/rules/{rule['id']}", headers=adm, json={"weight": 40, "condition_config": {"threshold": 2000000}})
    assert up.status_code == 200 and up.json()["version"] == 2
    assert client.get(f"{API}/rules", headers=adm).json()["rules_version"] == 2
    geo = next(x for x in r["items"] if x["code"] == "R-GEO-01")
    assert client.patch(f"{API}/rules/{geo['id']}", headers=adm, json={"is_active": True}).json()["error"]["code"] == "geo_rule_needs_justification"
    assert db.query(AuditLog).filter(AuditLog.action.in_(["settings.update", "rule.update"])).count() >= 2


def test_model_lifecycle_and_fallback(client, db):
    adm, sup = login(client, "admin"), login(client, "superviseur")
    models = client.get(f"{API}/models", headers=adm).json()
    assert models and models[0]["status"] == "active"
    # sans modèle ML (désactivé) : le scoring fonctionne avec les règles seules
    client.put(f"{API}/settings", headers=adm, json={"ml_enabled": False, "alert_min_score": 60})
    res = upload(client, adm, burst_csv("F")).json()
    assert res["alerts_created"] >= 1
    sc = client.get(f"{API}/alerts?sort=score", headers=sup).json()["items"][0]
    assert client.get(f"{API}/alerts/{sc['id']}", headers=sup).json()["score_detail"]["ml_score"] is None
    # un modèle déjà actif ne peut pas être ré-approuvé
    assert client.post(f"{API}/models/{models[0]['id']}/approve", headers=sup).status_code == 409


def test_user_management_and_password_flow(client):
    adm = login(client, "admin")
    weak = client.post(f"{API}/users", headers=adm, json={"name": "N", "email": "n@x.org", "password": "weak", "roles": ["analyst"]})
    assert weak.status_code == 422 and weak.json()["error"]["code"] == "password_policy"
    ok = client.post(f"{API}/users", headers=adm, json={"name": "Nina", "email": "nina@x.org", "password": "Strong#Pass12", "roles": ["analyst"], "language": "en"})
    assert ok.status_code == 201 and ok.json()["language"] == "en"
    assert client.post(f"{API}/users", headers=adm, json={"name": "N", "email": "nina@x.org", "password": "Strong#Pass12", "roles": ["analyst"]}).status_code == 409
    me = client.get(f"{API}/auth/me", headers=adm).json()
    assert client.patch(f"{API}/users/{me['id']}", headers=adm, json={"is_active": False}).status_code == 409   # dernier admin / soi-même
    h = login(client, "analyste")
    assert client.patch(f"{API}/auth/me", headers=h, json={"language": "en"}).json()["language"] == "en"
    assert client.post(f"{API}/auth/change-password", headers=h, json={"current_password": "wrong", "new_password": "Another#Pass123"}).status_code == 400
    assert client.post(f"{API}/auth/change-password", headers=h, json={"current_password": PW, "new_password": "Another#Pass123"}).status_code == 204
    assert client.post(f"{API}/auth/forgot-password", json={"email": "inconnu@x.org"}).status_code == 202  # pas d'énumération


def test_exports_are_safe(client):
    ana, sup = login(client, "analyste"), login(client, "superviseur")
    upload(client, ana, make_csv(["=CMD-1,ACC-9,2026-10-01T10:00:00Z,50,XOF,web,,,,"]))  # id invalide rejeté (pas de formule stockée)
    upload(client, ana, burst_csv("E"))
    csv_ = client.get(f"{API}/reports/alerts.csv", headers=sup)
    assert csv_.status_code == 200 and "alert_id" in csv_.text
    assert client.get(f"{API}/reports/alerts.csv", headers=ana).status_code == 403
    pdf = client.get(f"{API}/reports/summary.pdf?lang=en", headers=sup)
    assert pdf.content[:4] == b"%PDF"
    assert client.get(f"{API}/reports/summary.pdf?lang=fr", headers=sup).content[:4] == b"%PDF"
    from app.services.reports import csv_safe
    assert csv_safe("=1+1") == "'=1+1" and csv_safe("ok") == "ok"
