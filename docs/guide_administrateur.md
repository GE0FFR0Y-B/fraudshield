# FraudShield — Guide administrateur et déploiement

Public : administrateurs, exploitants, équipe technique. Les écrans utilisateurs sont décrits dans `GUIDE_UTILISATEUR_FR.md`.

## 1. Configuration (variables d'environnement)

Fichier `.env` à la racine (modèle : `.env.example`). **Ne jamais le versionner.**

| Variable | Rôle | Valeur par défaut |
|---|---|---|
| `APP_ENV` | `development` ou `production` (en production, une `SECRET_KEY` faible **empêche le démarrage** et HSTS est activé) | `development` |
| `SECRET_KEY` | Clé de signature des jetons (≥ 32 caractères aléatoires). `python -c "import secrets;print(secrets.token_urlsafe(48))"` | *(à définir)* |
| `DATABASE_URL` | `sqlite:///…` ou `postgresql://user:mdp@hôte:5432/base` | SQLite `backend/data/fraudshield.db` |
| `SEED_DEMO_DATA` | Crée comptes + données de démonstration **si la base est vide** | `false` (code) / `true` (`.env.example`) |
| `DEMO_PASSWORD` | Mot de passe des comptes de démonstration | `FraudShield#2026` |
| `CORS_ORIGINS` | Origines autorisées (séparées par des virgules) | `localhost:5173,8000` |
| `FRONTEND_URL` | Base des liens de réinitialisation de mot de passe | `http://localhost:5173` |
| `MAX_UPLOAD_MB` / `MAX_IMPORT_ROWS` | Limites d'import | 5 Mo / 200 000 |
| `ASYNC_IMPORT_THRESHOLD` | Au-delà (lignes acceptées), le scoring s'exécute en arrière-plan | 2 000 |
| `LOGIN_MAX_ATTEMPTS` / `LOCKOUT_MINUTES` | Verrouillage de compte | 5 / 15 |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | Envoi des e-mails de réinitialisation (optionnel) | vide |
| `AUTO_MIGRATE` | Applique Alembic au démarrage | `true` |
| `ENABLE_BACKGROUND_JOBS` | Boucle d'escalade des alertes en retard (toutes les 5 min) | `true` |

Les **paramètres métier** (seuils, délais, session…) se règlent dans l'application : *Administration → Paramètres*.

## 2. Mise en production — liste de contrôle

1. Générer une `SECRET_KEY` longue et unique ; `APP_ENV=production`.
2. Utiliser **PostgreSQL** (pas SQLite) ; mot de passe fort ; sauvegardes (§6).
3. **Désactiver les données de démonstration** : `SEED_DEMO_DATA=false`. Créer le premier administrateur :
   `cd backend && python -m app.cli create-admin --email vous@exemple.org --name "Votre Nom"` (le mot de passe est demandé).
4. **Supprimer ou désactiver** les comptes `*@fraudshield.local` si la base a été amorcée en démonstration.
5. Placer l'application derrière **HTTPS** (reverse proxy : Nginx, Caddy, Traefik, load balancer). Le conteneur `frontend` fournit déjà Nginx (CSP, en-têtes de sécurité) ; ajoutez la terminaison TLS devant.
6. Restreindre `CORS_ORIGINS` à votre domaine réel ; renseigner `FRONTEND_URL` et le SMTP.
7. Vérifier que le dossier `ml/artifacts/` contient le modèle voulu **et** que la version de scikit-learn d'exécution correspond à celle de l'entraînement (`requirements.txt` fige 1.9.1). En cas d'incompatibilité, le modèle ne se charge pas et l'application **bascule sur les règles seules** (voir journaux) ; réentraînez alors (§5).
8. Remplacer les **valeurs de démonstration** (seuils, poids des règles) par des valeurs validées avec le métier.
9. Exécuter `pip-audit` / `npm audit` (CI) avant livraison.

## 3. Déploiement avec Docker

```bash
cp .env.example .env     # éditer SECRET_KEY, POSTGRES_PASSWORD, APP_ENV=production, SEED_DEMO_DATA
docker compose up --build -d
docker compose logs -f backend     # suivre le démarrage (migrations, amorçage)
```

- Services : `db` (PostgreSQL 16, volume `pgdata`), `backend` (FastAPI, utilisateur non-root, healthcheck `/api/health`), `frontend` (Nginx, port 8080, proxy `/api`).
- Mise à jour : `git pull && docker compose up --build -d` — les migrations Alembic s'appliquent au démarrage.
- *Limite :* les fichiers Docker n'ont pas pu être exécutés dans l'environnement de production du livrable (voir `docs/rapport_recette.md`) ; validez un premier démarrage en préproduction.

## 4. Déploiement sans Docker

- **Mode simple** : `scripts/run_local.sh` / `run_local.bat` (Uvicorn sert API + interface compilée). Adapté à un poste ou une démonstration.
- **Serveur Linux** : environnement virtuel, `pip install -r backend/requirements.txt`, service `systemd` : `uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 2` (le limiteur de débit et le verrou d'audit sont **par processus** ; voir limites), reverse proxy HTTPS devant.
- **Recompiler l'interface** : `cd frontend && npm ci && npm run build` (le dossier `dist` est servi par le backend).

## 5. Gérer les utilisateurs et les droits

*Administration → Utilisateurs* : créer (mot de passe initial respectant la politique, langue par défaut), modifier rôles/nom/e-mail, **désactiver** (jamais supprimer : l'historique et l'audit restent), **réinitialiser** un mot de passe. Garde-fous : impossible de désactiver son propre compte ni de retirer le **dernier administrateur actif**. Un utilisateur peut cumuler plusieurs rôles ; ses permissions sont l'union de celles des rôles.

## 6. Règles métier et paramètres

*Administration → Règles* : chaque règle a un **code**, un **poids**, des **paramètres**, un état actif/inactif, une **justification** et un numéro de **version**. Toute modification incrémente la version de la règle **et** la « version des règles » globale (`rvN`) stockée avec chaque futur score ; l'ancien/nouveau état est inscrit dans le journal d'audit. La règle géographique `R-GEO-01` est **désactivée par défaut** et exige une justification écrite pour être activée (risque de biais, voir `docs/securite_conformite.md`).

*Administration → Paramètres* : seuils de niveau (modéré < élevé < critique), score minimal d'alerte, délais SLA (critique/élevé), durée d'inactivité de session, conservation indicative, activation du modèle ML, autorisation des montants négatifs. Les changements s'appliquent aux **nouveaux** scores (les scores passés ne sont pas réécrits).

## 7. Cycle de vie des modèles ML

1. **Entraîner un candidat** (poste de data scientist ou serveur) :
   `make train VERSION=v1.1.0` ou
   `python -m ml.training.train --data <fichier.csv> --version v1.1.0`.
   Produit `ml/artifacts/v1.1.0/{model.joblib, metrics.json, model_card.md}`. Le découpage est **temporel** (pas d'aléatoire) pour éviter les fuites.
2. *Administration → Modèles ML* → **Détecter les nouveaux modèles** : la version apparaît en **candidat** avec ses métriques.
3. **Approuver** (superviseur ou admin) : une personne **différente** de celle qui a enregistré le modèle (double contrôle).
4. **Activer** (admin) : l'ancienne version passe en **archivé**. Les scores déjà calculés gardent leur version de modèle.
5. **Retour arrière** : bouton *Revenir à cette version* sur une version archivée. Si un modèle actif ne peut pas être chargé, le scoring continue avec les règles seules.

Recommandations d'exploitation : comparer les nouvelles versions à la précédente sur un jeu de validation figé ; surveiller dérive (taux d'alerte, distribution des scores, taux de faux positifs du tableau de bord) ; réentraîner après revue, jamais automatiquement.

## 8. Sauvegarde, restauration, conservation

- **PostgreSQL** : `pg_dump -Fc -U fraudshield fraudshield > sauvegarde.dump` (quotidien, copie hors site) ; restauration : `pg_restore -c -d fraudshield sauvegarde.dump`. Testez la restauration périodiquement.
- **SQLite (démo)** : copier `backend/data/fraudshield.db` application arrêtée.
- Sauvegarder aussi `ml/artifacts/` (modèles approuvés) et `.env` (dans un coffre-fort).
- **Conservation** : la durée indicative (paramètre `retention_days`) documente la politique ; **aucune purge automatique n'est implémentée** dans la version 1.0 (voir limites). Définissez avec le juridique les durées réelles.

## 9. Supervision et journaux

- Santé : `GET /api/health`. Documentation interactive de l'API : `/api/docs`.
- Journaux applicatifs sur la sortie standard (niveau `LOG_LEVEL`). Les erreurs internes ne sont jamais renvoyées au client (détails uniquement dans les journaux).
- **Journal d'audit** (*Administration → Audit*) : connexions réussies/échouées, verrouillages, gestion des comptes et rôles, imports, scoring, actions sur les alertes, règles, paramètres, modèles, exports. Chaque entrée est **chaînée** à la précédente par une empreinte SHA-256 ; le bouton *Vérifier l'intégrité* détecte toute modification a posteriori. Pas de mot de passe ni de jeton dans les journaux.
- Réinitialisation de mot de passe sans SMTP : recherchez « Lien de réinitialisation » dans les journaux du backend.

## 10. Base de données et migrations

- Source de vérité : **Alembic** (`backend/alembic/versions/0001_initial_schema.py`). Après modification des modèles : `cd backend && alembic revision --autogenerate -m "description" && alembic upgrade head`.
- `database/schema.sql` : DDL PostgreSQL équivalent (régénérable : `make schema`), utile pour une revue DBA.
- Dictionnaire de données : `docs/dictionnaire_donnees.md`.

## 11. Dépannage rapide

| Symptôme | Cause probable | Action |
|---|---|---|
| Démarrage refusé « SECRET_KEY must be set » | `APP_ENV=production` sans clé forte | Définir une clé ≥ 32 caractères |
| Scores sans ML (« règles seules ») | Modèle absent/incompatible ou ML désactivé | Voir journaux ; Paramètres → ML ; réentraîner |
| `423 account_locked` | 5 échecs de connexion | Attendre 15 min ou réactiver l'utilisateur (Administration) |
| `429 too_many_requests` | Limiteur de débit sur la connexion | Patienter 1 minute |
| Import lent | Gros fichier | Au-delà de `ASYNC_IMPORT_THRESHOLD`, l'analyse se poursuit en arrière-plan (statut « En cours ») |
