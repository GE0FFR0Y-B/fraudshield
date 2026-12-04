# FraudShield — Spécifications fonctionnelles et règles métier

## 1. Règles de gestion (annexe B) et leur implémentation

| Code | Règle | Implémentation | Test |
|---|---|---|---|
| RG-01 | Identifiant de transaction unique | Contrainte `UNIQUE` sur `transactions.external_id` ; doublon dans le fichier ou en base → **rejet** avec code `duplicate_in_file` / `duplicate_in_db` (politique « rejet ») | `test_import::test_valid_and_invalid_rows`, `test_api_flow::test_full_workflow…` (réimport = 13 rejets) |
| RG-02 | Date, montant positif, devise, canal obligatoires | `importer.validate_row` ; montant ≤ 0 rejeté sauf paramètre « autoriser les montants négatifs » ; devise ISO connue ; canal dans {web, mobile, pos, atm, transfer, api} ; date non future | idem |
| RG-03 | Tout score conserve la version du modèle et des règles | `risk_scores.model_version`, `rules_version` (`rvN`), snapshot des règles/valeurs dans `explanation_json`, historique conservé (`is_current`) | `test_full_workflow` (`rv1`, version modèle) |
| RG-04 | Alerte clôturée conservée ; pas de suppression silencieuse ; réouvertures historisées | Aucune route `DELETE` ; `alert_events` en ajout seul ; `POST /alerts/{id}/reopen` (superviseur, motif) | `test_full_workflow` (DELETE → 405 ; réouverture tracée) |
| RG-05 | Conclusion de clôture : motif obligatoire | `alerts.conclude` exige `closure_reason` ≥ 3 caractères, sinon 422 `closure_reason_required` | `test_full_workflow` |
| RG-06 | Périmètres autorisés par rôle, dans chaque endpoint | `Depends(require("permission"))` sur toutes les routes ; matrice `ROLE_PERMISSIONS` ; masquage des références pour l'auditeur | `test_rbac_enforced_server_side` |
| RG-07 | Un score élevé n'est pas une preuve | Avertissement permanent (détail d'alerte, détail de transaction, PDF, pied de menu), champ API `disclaimer`, revue humaine obligatoire (aucune action automatique irréversible) | `test_full_workflow` (`disclaimer`), e2e |

## 2. Matrice des permissions

| Permission | admin | analyste | superviseur | auditeur |
|---|:-:|:-:|:-:|:-:|
| `users:read/write` | ✅ | — | — | — |
| `settings:read` | ✅ | — | ✅ | — |
| `settings:write` | ✅ | — | — | — |
| `rules:read` | ✅ | ✅ | ✅ | ✅ |
| `rules:write` | ✅ | — | — | — |
| `models:read` | ✅ | — | ✅ | ✅ |
| `models:register`, `models:activate` | ✅ | — | — | — |
| `models:approve` | ✅ | — | ✅ | — |
| `imports:create` | ✅ | ✅ | ✅ | — |
| `imports:read`, `transactions:read`, `alerts:read`, `dashboard:read` | ✅ | ✅ | ✅ | ✅ (imports/transactions/alertes/tableau de bord) |
| `transactions:view_refs` (références non masquées) | ✅ | ✅ | ✅ | — |
| `transactions:score` | ✅ | ✅ | ✅ | — |
| `alerts:work` (prendre en charge, commenter, conclure) | — | ✅ | ✅ | — |
| `alerts:assign_others`, `alerts:close_confirmed`, `alerts:reopen` | — | — | ✅ | — |
| `reports:export` | ✅ | — | ✅ | ✅ |
| `audit:read` | ✅ | — | — | ✅ |
| `escalation:run` | ✅ | — | ✅ | — |

## 3. Import (exigence 4.2)

CSV UTF-8 ; séparateur détecté (`,` `;` tab `|`) ; colonnes obligatoires : `transaction_id, transaction_timestamp, amount, currency, channel` ; facultatives : `account_ref, merchant_category, country_code, device_ref, label_fraud` ; colonnes supplémentaires conservées dans `data_json` (20 max). Contrôles : taille (5 Mo), type réel (refus des signatures binaires PK/PDF/PNG/JPEG/EXE/ELF/OLE, octets NUL), encodage, nombre de lignes (200 000). **Aperçu sans persistance**, **rapport d'erreurs** par ligne (champ + code traduit) téléchargeable, bilan par lot (total, acceptées, rejetées, analysées, alertes), historique des imports. Les fichiers ne sont **jamais écrits sur le disque ni exécutés** : traités en mémoire. Politique d'idempotence : l'unicité de `transaction_id` fait qu'un même fichier réimporté est rejeté ligne à ligne (aucune double analyse).

## 4. Scoring (exigence 4.4) et règles (4.5)

**Chaîne** : variables d'historique (fenêtres 1 h / 24 h, moyenne et écart-type du compte, nouveauté de canal/pays/appareil, heure, complétude) → règles → modèle ML → agrégation → niveau → alerte si score ≥ seuil.

`score = min(100, max(r, m) + 0,25 × min(r, m))` avec `r` = score des règles (somme des poids, plafonné à 100) et `m` = score du modèle (probabilité × 100). Sans modèle : `score = r`.

**Règles initiales** (configurables, versionnées ; poids et seuils **de démonstration**) :

| Code | Type | Poids | État | Principe |
|---|---|:-:|---|---|
| R-AMT-01 | amount_ratio | 35 | actif | Montant ≥ 8 × moyenne du compte (≥ 5 opérations, ≥ 25 000) |
| R-AMT-02 | amount_absolute | 30 | actif | Montant ≥ 1 000 000 XOF |
| R-VEL-01 | velocity_count | 30 | actif | ≥ 5 opérations en 1 h |
| R-VEL-02 | velocity_sum | 25 | actif | Cumul 24 h ≥ 1 500 000 XOF |
| R-SEQ-01 | rapid_succession | 20 | actif | Écart ≤ 120 s et ≥ 3 opérations en 1 h |
| R-HAB-01 | habit_deviation | 25 | actif | Écart-type du montant ≥ 4 |
| R-CHN-01 | new_channel | 10 | actif | Canal jamais utilisé (signal faible) |
| R-DEV-01 | new_device | 10 | actif | Appareil jamais vu (signal faible) |
| R-GEO-01 | new_country | 15 | **inactif** | Pays jamais vu — critère géographique : justification exigée |
| R-NGT-01 | night_high_amount | 15 | actif | Montant ≥ 150 000 entre 00 h et 05 h (UTC) |
| R-CMB-01 | signal_combination | 20 | actif | ≥ 3 signaux faibles cumulés |

**Seuils** (modifiables) : Faible < 30, Modéré 30–59, Élevé 60–79, Critique ≥ 80 ; alerte dès 60 ; priorité = *critique* si niveau critique sinon *élevée*.

## 5. Alertes et investigations (4.6)

- Statuts : `new → assigned → in_progress ⇄ pending → confirmed | not_confirmed → closed` (transitions validées côté serveur, 409 `transition_invalid` sinon).
- Un analyste ne peut agir que sur une alerte **non assignée ou assignée à lui** ; le superviseur sur toutes ; l'affectation à autrui est réservée au superviseur ; l'assigné doit être actif et autorisé à traiter des alertes.
- Fraude **confirmée** → clôture par un **superviseur** (double contrôle) ; non confirmée → clôture par l'analyste.
- **SLA** : échéance = création + 4 h (critique) / 24 h (élevée), paramétrable ; **escalade** automatique (boucle toutes les 5 min, ou `POST /alerts/escalate-overdue`) : `escalated_at` + événement d'historique.
- Historique : `alert_events` (création, affectation, statut, commentaire, conclusion, clôture, réouverture, escalade, re-scoring).

## 6. Tableau de bord et rapports (4.7)

Indicateurs : volumes, alertes par niveau/statut/canal, taux d'alerte, taux de traitement, délais moyens (prise en charge, clôture), alertes en retard, décisions et faux positifs estimés (conclusions « non confirmée »), performance du modèle **sur données étiquetées** (précision, rappel, F1, PR-AUC, matrice de confusion), alertes prioritaires, activité récente (si `audit:read`). Exports : PDF de synthèse (FR/EN), CSV alertes (filtres), CSV audit ; paramètres et date de génération inscrits ; export journalisé.

## 7. Parcours (chapitre 5)

1. *Import et analyse* : aperçu → import → bilan → alertes. 2. *Traitement d'alerte* : prise en charge → investigation → commentaires → conclusion motivée → clôture (validation superviseur si fraude). 3. *Mise à jour du modèle* : entraînement reproductible → enregistrement candidat → approbation (autre personne) → activation → retour arrière possible.

## 8. Bilinguisme

Toutes les chaînes d'interface sont dans `frontend/src/i18n/{fr,en}.ts` (test automatique : mêmes clés, mêmes placeholders, aucune clé utilisée manquante). L'API renvoie des **codes d'erreur stables** (`error.code`) traduits par l'interface ; les noms/descriptions de règles sont stockés en FR et EN ; le PDF suit la langue demandée ; dates, nombres et devises suivent la langue (`Intl`). Langue mémorisée par appareil et par compte (`users.language`).
