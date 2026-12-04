# FraudShield — Plan de tests et rapport de recette

Environnement de recette : Linux, Python 3.12.3, Node 22, SQLite, Chromium headless (Playwright). Date : 14 novembre 2026. Données : synthétiques uniquement.

## 1. Tests automatisés exécutés

| Suite | Commande | Résultat |
|---|---|---|
| Backend + ML (pytest) | `cd backend && python -m pytest -q` | **22 réussis, 0 échec** |
| Frontend — typage | `cd frontend && npm run typecheck` | **0 erreur** |
| Frontend — unitaires (Vitest + Testing Library) | `npm test` | **8 réussis** |
| Frontend — bout en bout (Playwright, serveur réel + interface compilée) | `npm run e2e` | **2 réussis** |
| Compilation de production | `npm run build` | OK |
| Migration Alembic sur base vide + amorçage | démarrage du serveur / `python -m app.cli seed` | OK |

**Couverture fonctionnelle des tests backend** (fichiers `backend/tests/`) : hachage Argon2id, politique de mot de passe, jetons (expiration, finalité), matrice RBAC ; variables sans fuite temporelle, moteur de règles (déclenchement, règle inactive ignorée, validation des paramètres) ; import (lignes valides/invalides, doublons, séparateur `;`, virgule décimale, date future, colonnes manquantes, fichier binaire, fichier vide) ; API : connexion/déconnexion/révocation, verrouillage de compte, RBAC côté serveur (403), **parcours complet** import → scoring → alerte → prise en charge → commentaire → conclusion (motif obligatoire) → clôture (validation superviseur) → réouverture, masquage des références pour l'auditeur, tableau de bord cohérent, audit chaîné **et détection d'une altération**, seuils/règles/paramètres journalisés, repli sur les règles seules (ML désactivé), gestion des utilisateurs, mots de passe, anti-énumération, exports CSV/PDF (FR et EN) et neutralisation des formules ; entraînement ML **reproductible** (deux entraînements → mêmes métriques) et artefacts complets.

**Tests frontend** : mêmes clés FR/EN, placeholders identiques, aucune clé utilisée manquante, aucune valeur vide, interpolation, **bascule FR↔EN** (titre, `lang` du document, mémorisation), garde de permissions (accès refusé), formats monétaires. E2E : bascule de langue sur la page de connexion, connexion, tableau de bord, bascule en anglais, ouverture d'une alerte, **absence du menu Administration pour un analyste**, message d'erreur de mauvais mot de passe.

## 2. Critères d'acceptation (cahier des charges §14.1)

| # | Critère | Verdict | Preuve |
|---|---|:-:|---|
| 1 | Connexion et accès limités au rôle | ✅ | `test_rbac_enforced_server_side`, e2e (menu admin absent pour l'analyste) |
| 2 | Import d'un CSV conforme + bilan consultable | ✅ | `test_full_workflow` ; import réel de `sample_import.csv` : 165 lignes → 159 acceptées, 9 alertes |
| 3 | Lignes invalides identifiées avec erreurs compréhensibles | ✅ | `test_import`, rapport d'erreurs (ligne/champ/code traduit) : 6 rejets attendus (montant ≤ 0, date, champ obligatoire, montant illisible, devise, doublon) |
| 4 | Scoring traçable et versionné | ✅ | `score_detail` : `model_version`, `rules_version`, explication |
| 5 | Les seuils déclenchent les alertes attendues | ✅ | `test_thresholds_rules_and_settings_audit`, `test_model_lifecycle_and_fallback` |
| 6 | Affecter, commenter, investiguer, clôturer | ✅ | `test_full_workflow` |
| 7 | Actions sensibles dans le journal d'audit | ✅ | `test_full_workflow` (liste d'actions) + vérification de chaîne |
| 8 | Indicateurs cohérents avec les données | ✅ | `test_full_workflow` (13 transactions, nombre d'alertes identique) |
| 9 | Tests critiques passent ; déploiement documenté | ✅ / ⚠️ | Tests : ✅. Documentation de déploiement : ✅. **Procédures Docker non exécutées** (voir §4) |

## 3. Vérifications manuelles réalisées

Captures d'écran réelles dans `docs/screenshots/` (connexion, tableau de bord, alertes, détail d'alerte, transactions, aperçu d'import, administration des modèles en anglais, vue mobile 390 px). Constats corrigés pendant la recette : doublon d'avertissement dans le détail d'alerte ; en-tête mobile tronqué (sélecteur de langue) ; menu « Administration » visible à tort pour l'analyste ; fichier d'exemple d'import en collision d'identifiants avec les données de démonstration.

## 4. Non vérifié / hors de portée de cette recette (transparence)

- **Docker / docker-compose et PostgreSQL** : fichiers fournis mais **non exécutés** (pas de Docker dans l'environnement de construction). Le schéma PostgreSQL est généré depuis les mêmes modèles que SQLite et le moteur convertit `postgresql://` en pilote `psycopg`, mais un premier démarrage en préproduction reste à faire.
- **Envoi d'e-mails SMTP** : code présent, non testé contre un serveur réel (le lien est journalisé sans SMTP).
- **Charge et volumétrie** : aucun test de charge. Mesuré : construction des variables sur 20 000 transactions ≈ 0,4 s. Import de très gros fichiers non éprouvé (traitement par lots et arrière-plan prévus).
- **Navigateurs** : seul Chromium a été utilisé ; pas de test Firefox/Safari.
- **Accessibilité** : bonnes pratiques appliquées (libellés, focus visible, contrastes choisis, `aria-*`, navigation clavier des lignes, lien d'évitement, respect de `prefers-reduced-motion`) mais **pas d'audit WCAG formel** ni de test lecteur d'écran.
- **Sécurité** : pas de test d'intrusion ; `pip-audit`/`npm audit` configurés en CI mais non exécutés ici.
- **Performances du modèle sur données réelles** : inconnues (données synthétiques).

## 5. Exécuter la recette soi-même

```bash
make install && make test                  # backend + ML
cd frontend && npm ci && npm run typecheck && npm test && npm run build
# e2e : démarrer le serveur (SEED_DEMO_DATA=true) puis
cd frontend && npx playwright install chromium && npm run e2e
```
