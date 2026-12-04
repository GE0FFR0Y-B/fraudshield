# FraudShield — Plateforme d'aide à la détection de transactions suspectes

Application web **bilingue (français / anglais)** : import de transactions, scoring hybride (règles + Machine Learning), gestion d'alertes et d'investigations, tableau de bord, rapports, administration et audit.

> Un score élevé **n'est pas une preuve de fraude** : c'est une aide à la priorisation, toute décision reste humaine. Les données fournies sont **synthétiques**.

## Démarrage rapide (sans Docker, sans Node.js)

Prérequis : **Python 3.11+**.

| Système | Commande |
|---|---|
| Windows | double-clic sur `scripts\run_local.bat` |
| Linux / macOS | `bash scripts/run_local.sh` |

Puis ouvrez **http://localhost:8000** (premier démarrage : 1 à 3 min). Comptes de démonstration (mot de passe `FraudShield#2026`) : `analyste@fraudshield.local`, `superviseur@fraudshield.local`, `admin@fraudshield.local`, `auditeur@fraudshield.local`. Documentation interactive de l'API : http://localhost:8000/api/docs.

Autres modes : **Docker** (`cp .env.example .env && docker compose up --build`, http://localhost:8080) ou **développement** (voir le guide).

## Documentation

| Document | Contenu |
|---|---|
| `GUIDE_UTILISATEUR_FR.html` / `.md` | **Guide d'utilisation détaillé** (français) |
| `USER_GUIDE_EN.html` / `.md` | Detailed user guide (English) |
| `docs/guide_administrateur.md` | Administration, déploiement, sauvegarde, modèles ML |
| `docs/specifications_fonctionnelles.md` | Règles de gestion RG-01…RG-07, permissions, scoring, alertes |
| `docs/architecture.md` | Architecture, diagrammes UML (Mermaid) |
| `docs/api.md`, `docs/openapi.json` | API REST + exemples |
| `docs/dictionnaire_donnees.md` | Tables, CSV, variables ML |
| `docs/modele_ml.md` | Pipeline, résultats, limites, biais |
| `docs/securite_conformite.md` | Mesures, risques résiduels, RGPD |
| `docs/rapport_recette.md` | Tests exécutés, critères d'acceptation, **limites de la recette** |
| `docs/rapport_final.md` | Résultats, limites, risques, évolutions |

## Structure

```
backend/   API FastAPI (routes, services, modèles SQLAlchemy, Alembic, tests)
ml/        données synthétiques, variables, entraînement, inférence, artefacts (v1.0.0)
frontend/  React + TypeScript + Vite (i18n FR/EN) ; frontend/dist = version compilée
database/  schema.sql (PostgreSQL)
docs/      documentation et captures d'écran
scripts/   lancement local
```

## Commandes utiles (`make`)

`make install` · `make test` · `make seed` · `make run` · `make train VERSION=v1.1.0` · `make frontend` · `make frontend-test` · `make e2e` · `make schema`

## Tests

Backend/ML : 22 tests · Frontend : 8 tests · E2E Playwright : 2 scénarios — voir `docs/rapport_recette.md` pour ce qui a été (et n'a **pas** été) vérifié (notamment Docker et PostgreSQL non exécutés pendant la construction).

## Avant toute utilisation réelle

Changer `SECRET_KEY`, désactiver `SEED_DEMO_DATA`, supprimer les comptes de démonstration, passer à PostgreSQL + HTTPS, recalibrer règles/seuils et modèle sur des données réelles autorisées, réaliser une analyse d'impact (voir `docs/guide_administrateur.md` §2 et `docs/securite_conformite.md`).
