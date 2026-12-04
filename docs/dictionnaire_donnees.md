# FraudShield — Dictionnaire de données

Source de vérité : `backend/app/models/entities.py` (migration `0001_initial_schema`). DDL PostgreSQL : `database/schema.sql`. Dates stockées en **UTC**.

## 1. Fichier CSV d'entrée / jeu synthétique (annexe A)

| Colonne | Type | Oblig. | Description |
|---|---|:-:|---|
| `transaction_id` | texte ≤ 64 `[A-Za-z0-9._:-]` | ✅ | Identifiant unique (RG-01) |
| `transaction_timestamp` | ISO 8601 | ✅ | Horodatage ; sans fuseau = UTC ; pas dans le futur |
| `account_ref` | texte ≤ 64 | recommandé | Référence de compte **pseudonymisée** |
| `amount` | décimal (18,2) | ✅ | Montant > 0 (RG-02) |
| `currency` | ISO 4217 | ✅ | Devise (XOF par défaut dans le jeu synthétique) |
| `channel` | énumération | ✅ | `web`, `mobile`, `pos`, `atm`, `transfer`, `api` |
| `merchant_category` | texte | — | `retail`, `services`, `food`, `travel`, `electronics`, `utilities`, `other` |
| `country_code` | ISO 3166-1 α2 | — | Pays de l'opération |
| `device_ref` | texte ≤ 64 | — | Référence d'appareil **pseudonymisée** |
| `label_fraud` | booléen | — | Étiquette connue (vide = inconnue) ; utilisée seulement pour entraîner/évaluer |

Les fichiers fournis : `ml/data/synthetic_transactions.csv` (20 000 lignes, 2,51 % de fraudes injectées, 120 jours, seed 42), `ml/data/sample_import.csv` (165 lignes dont 6 invalides, non étiquetées). **Toutes les données sont fictives** (voir `ml/data/generate_synthetic.py`).

## 2. Tables

### users / roles / user_roles
| Champ | Description |
|---|---|
| `users.id, name, email (unique), username (unique, optionnel)` | Identité |
| `users.password_hash` | Argon2id (jamais le mot de passe) |
| `users.is_active` | Désactivation à la place de la suppression |
| `users.language` | `fr` / `en` |
| `users.failed_attempts, locked_until, last_login_at` | Anti-force brute |
| `roles.name` | `admin`, `analyst`, `supervisor`, `auditor` |
| `user_roles` | Association N-N |
| `revoked_tokens(jti, expires_at)` | Jetons révoqués (déconnexion, renouvellement, réinitialisation à usage unique) |

### imports
`id, filename (assaini), file_sha256, imported_by, status (processing|completed|completed_with_errors|failed), total_rows, accepted_rows, rejected_rows, scored_rows, alerts_created, errors_json (≤ 1 000 erreurs : row, field, code, value), created_at, completed_at`.

### transactions
`id, external_id (unique), account_ref, occurred_at, amount, currency, channel, merchant_category, country_code, device_ref, label_fraud, import_id, data_json (colonnes additionnelles), created_at`. Index : `(account_ref, occurred_at)`, `occurred_at`, `channel`, `import_id`.

### risk_scores (un enregistrement par calcul — historique conservé)
`id, transaction_id, score (0-100), rules_score, ml_score (nullable), risk_level (low|moderate|high|critical), model_version, rules_version ("rvN"), explanation_json {rules[], ml{score,factors[]}, aggregation}, features_json (vecteur de variables), is_current, scored_at`.

### alerts
`id, transaction_id (unique : une alerte par transaction), score_id, priority (high|critical), status, assigned_to, created_at, updated_at, due_at, escalated_at, first_action_at, closed_at, conclusion, closure_reason`.

### investigations / comments / alert_events
- `investigations(id, alert_id, conclusion, closure_reason, notes, created_by, created_at, validated_by, validated_at)`.
- `comments(id, alert_id, user_id, content, created_at)`.
- `alert_events(id, alert_id, actor_id, event_type, old_value, new_value, data_json, created_at)` — ajout seul.

### rules
`code (unique), name_i18n {fr,en}, description_i18n {fr,en}, justification, rule_type, condition_config (JSON), weight, is_active, version, activated_at, updated_at, updated_by`.

### model_versions
`version (unique), artifact_uri, metrics_json, status (candidate|approved|active|archived|rejected), created_by, approved_by, approved_at, activated_at, created_at`.

### settings
Paires clé/valeur JSON : `thresholds`, `alert_min_score`, `sla_hours`, `session_timeout_minutes`, `allow_negative_amounts`, `ml_enabled`, `rules_version`, `retention_days`.

### audit_logs
`id, actor_id, actor_label, action, resource_type, resource_id, metadata_json (sans secrets), ip, created_at, prev_hash, entry_hash` — chaîne SHA-256 (`entry_hash = H(prev_hash | acteur | action | ressource | date | métadonnées)`).

## 3. Variables calculées pour le ML (`ml/features/engineering.py`, schéma 1.0)

| Variable | Définition (passé strict du compte) |
|---|---|
| `amount_log` | log(1 + montant) |
| `hour`, `is_night` (0-5 h), `is_weekend` | Calendrier (UTC) |
| `tx_count_1h`, `tx_count_24h` | Opérations précédentes dans la fenêtre |
| `sum_24h_log` | log(1 + cumul des 24 h précédentes) |
| `time_since_prev_log` | log(1 + secondes depuis l'opération précédente), plafonné à 30 j |
| `is_first_tx`, `history_count` | Ancienneté dans l'historique (≤ 50) |
| `amount_ratio_mean`, `amount_zscore` | Montant relatif à la moyenne / écart-type historiques (z actif dès 3 opérations) |
| `channel_new`, `country_new`, `device_new` | Jamais vu dans l'historique (dès 3 opérations) |
| `completeness` | Part des champs facultatifs renseignés |
| `channel_*`, `merchant_*` | Encodage one-hot |

**Aucune variable sensible** (origine, genre, religion, nom, etc.). Le pays n'intervient que comme *nouveauté* par rapport aux habitudes du compte.
