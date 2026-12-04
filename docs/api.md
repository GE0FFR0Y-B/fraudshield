# FraudShield — API REST (OpenAPI)

Documentation interactive : **`/api/docs`** (Swagger UI), **`/api/redoc`** ; schéma exporté : `docs/openapi.json`. Préfixe : `/api/v1`. Authentification : en-tête `Authorization: Bearer <jeton>`.

**Format des erreurs** (stable, indépendant de la langue) :
```json
{ "error": { "code": "closure_reason_required", "message": "closure_reason_required", "params": {} } }
```
Erreurs de validation : `422 {"error":{"code":"validation_error","fields":[{"field":"body.email","type":"value_error"}]}}`. Statuts usuels : 401 (non authentifié / session expirée), 403 (droits), 404, 409 (conflit/transition), 413 (fichier trop gros), 422, 423 (compte verrouillé), 429 (trop de requêtes).

**Pagination / tri / filtres** : `page`, `page_size` (≤ 100), `sort`, `order=asc|desc` ; réponse `{items, total, page, page_size, pages}`.

## Endpoints

| Méthode | Route | Permission | Rôle |
|---|---|---|---|
| POST | `/auth/login` | — (limité en débit) | Connexion (`identifier`, `password`) → jeton |
| POST | `/auth/logout` · `/auth/refresh` | connecté | Révoque / renouvelle le jeton |
| GET/PATCH | `/auth/me` | connecté | Profil, langue (`fr`/`en`) |
| POST | `/auth/change-password` | connecté | Changement de mot de passe |
| POST | `/auth/forgot-password` · `/auth/reset-password` | — | Réinitialisation (réponse identique si e-mail inconnu) |
| GET/POST | `/users` · `PATCH /users/{id}` · `POST /users/{id}/reset-password` · `GET /roles` | `users:*` | Administration des comptes |
| GET | `/users/assignable` | `alerts:read` | Utilisateurs pouvant traiter des alertes |
| POST | `/imports/preview` · `/imports` | `imports:create` | Aperçu / import CSV (multipart `file`) |
| GET | `/imports` · `/imports/{id}` · `/imports/{id}/errors.csv` | `imports:read` | Historique, bilan, erreurs |
| GET | `/transactions` · `/transactions/{id}` | `transactions:read` | Liste filtrée, détail (brut / variables / modèle) |
| POST | `/transactions/{id}/score` | `transactions:score` | Recalcul du score |
| GET | `/alerts` · `/alerts/{id}` | `alerts:read` | File d'alertes, détail complet |
| PATCH | `/alerts/{id}` | `alerts:work` | Affectation / statut (`in_progress`, `pending`, `assigned`, `new`) |
| POST | `/alerts/{id}/comments` | `alerts:work` | Commentaire |
| POST | `/alerts/{id}/conclude` | `alerts:work` | Conclusion + motif obligatoire |
| POST | `/alerts/{id}/close` | `alerts:work` (+ `alerts:close_confirmed` si confirmée) | Clôture |
| POST | `/alerts/{id}/reopen` | `alerts:reopen` | Réouverture motivée |
| POST | `/alerts/escalate-overdue` | `escalation:run` | Escalade des alertes en retard |
| GET | `/investigations` | `alerts:read` | Conclusions enregistrées |
| GET | `/dashboard/summary` | `dashboard:read` | Indicateurs (`date_from`, `date_to`) |
| GET | `/reports/summary.pdf?lang=fr\|en` · `/reports/alerts.csv` · `/reports/audit.csv` | `reports:export` (+ `audit:read`) | Exports |
| GET | `/audit` · `/audit/verify` | `audit:read` | Journal, vérification de l'intégrité |
| GET/POST/PATCH | `/rules` · `/rules/{id}` | `rules:read` / `rules:write` | Règles métier |
| GET/PUT | `/settings` | `settings:read` / `settings:write` | Seuils, SLA, session… |
| GET/POST | `/models` · `/models/register` · `/models/{id}/approve` · `/models/{id}/activate` | `models:*` | Registre de modèles |
| GET | `/api/health` | — | Supervision |

## Exemples (curl)

```bash
BASE=http://localhost:8000/api/v1

# 1. Connexion
TOKEN=$(curl -s -X POST $BASE/auth/login -H 'Content-Type: application/json' \
  -d '{"identifier":"analyste@fraudshield.local","password":"FraudShield#2026"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')

# 2. Aperçu puis import d'un CSV
curl -s -X POST $BASE/imports/preview -H "Authorization: Bearer $TOKEN" -F file=@ml/data/sample_import.csv
curl -s -X POST $BASE/imports         -H "Authorization: Bearer $TOKEN" -F file=@ml/data/sample_import.csv

# 3. Alertes les plus risquées
curl -s "$BASE/alerts?status=new&sort=score&order=desc&page_size=5" -H "Authorization: Bearer $TOKEN"

# 4. Prendre en charge, conclure, clôturer
curl -s -X PATCH $BASE/alerts/12 -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{"status":"in_progress"}'
curl -s -X POST  $BASE/alerts/12/conclude -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"conclusion":"not_confirmed","closure_reason":"Opération validée par le client"}'
curl -s -X POST  $BASE/alerts/12/close -H "Authorization: Bearer $TOKEN"

# 5. Détail d'une transaction : données brutes, variables calculées, résultat du modèle
curl -s $BASE/transactions/57 -H "Authorization: Bearer $TOKEN"

# 6. Rapport PDF en anglais (superviseur/auditeur/admin)
curl -s "$BASE/reports/summary.pdf?lang=en" -H "Authorization: Bearer $TOKEN" -o report.pdf
```

Extrait de réponse `GET /alerts/{id}` (champ `score_detail`) :
```json
{ "score": 100, "rules_score": 50, "ml_score": 100, "risk_level": "critical",
  "model_version": "v1.0.0", "rules_version": "rv1",
  "explanation": { "rules": [{"code":"R-VEL-01","weight":30,"detail":{"count":9,"window":"1h","threshold":5}}],
                   "ml": {"factors":[{"feature":"tx_count_1h","contribution":0.25,"value":8}]},
                   "aggregation": {"rules_score":50,"ml_score":100} } }
```
