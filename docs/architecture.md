# FraudShield — Architecture et diagrammes

## 1. Vue d'ensemble

```mermaid
flowchart LR
  U[Navigateur<br/>React + TypeScript<br/>FR / EN] -->|HTTPS · JSON · JWT| N[Nginx / Uvicorn]
  N -->|/api/v1| API[FastAPI]
  subgraph Backend
    API --> SVC[Services<br/>import · scoring · alertes · audit]
    SVC --> RULES[Moteur de règles<br/>versionné]
    SVC --> ML[ml/ : features + modèle<br/>chargé depuis le registre]
    SVC --> DB[(PostgreSQL / SQLite<br/>SQLAlchemy + Alembic)]
  end
  TRAIN[Pipeline d'entraînement<br/>ml/training] -->|artefacts versionnés| ART[(ml/artifacts/vX)]
  ART --> ML
  CSV[Fichiers CSV] --> U
```

**Principes** : séparation interface / API / services / données ; **un seul code de variables** (`ml/features/engineering.py`) pour l'entraînement et l'inférence (pas de fuite temporelle) ; permissions vérifiées **sur chaque route** (`require(...)`) ; configuration par variables d'environnement ; modèles et règles **versionnés** ; dégradation maîtrisée (règles seules si le modèle est indisponible).

## 2. Organisation du dépôt

```
fraudshield/
├── backend/            API FastAPI
│   ├── app/api/        routes (auth, users, imports, transactions, alerts, admin)
│   ├── app/core/       config, base de données, sécurité (RBAC, Argon2, JWT), erreurs, limiteur
│   ├── app/models/     tables SQLAlchemy
│   ├── app/schemas/    schémas Pydantic
│   ├── app/services/   import, scoring, règles, alertes, audit, tableau de bord, rapports, registre de modèles, seed
│   ├── app/repositories/ requêtes filtrées/paginées
│   ├── alembic/        migrations
│   └── tests/          tests pytest
├── ml/                 données synthétiques, variables, entraînement, inférence, artefacts
├── frontend/           React + Vite + TypeScript (i18n FR/EN, tests Vitest, e2e Playwright)
├── database/           schema.sql (PostgreSQL)
├── docs/               documentation
├── scripts/            lancement local, génération du schéma SQL
├── docker-compose.yml · Makefile · .github/workflows/ci.yml
```

## 3. Cas d'utilisation

```mermaid
flowchart LR
  An((Analyste)) --- UC1[Importer un CSV]
  An --- UC2[Consulter transactions / scores]
  An --- UC3[Traiter une alerte]
  Su((Superviseur)) --- UC3
  Su --- UC4[Affecter / rouvrir / valider clôture]
  Su --- UC5[Exporter rapports]
  Su --- UC6[Approuver un modèle]
  Ad((Administrateur)) --- UC7[Gérer utilisateurs, règles, paramètres]
  Ad --- UC8[Activer / revenir sur un modèle]
  Ad --- UC1
  Au((Auditeur)) --- UC9[Consulter audit & vérifier intégrité]
  Au --- UC5
  Au --- UC2
```

## 4. Modèle de classes / entités

```mermaid
erDiagram
  USER ||--o{ USER_ROLE : a
  ROLE ||--o{ USER_ROLE : donne
  USER ||--o{ IMPORT : realise
  IMPORT ||--o{ TRANSACTION : contient
  TRANSACTION ||--o{ RISK_SCORE : "reçoit (historique)"
  TRANSACTION ||--o| ALERT : declenche
  RISK_SCORE ||--o{ ALERT : "score courant"
  ALERT ||--o{ INVESTIGATION : "conclusions"
  ALERT ||--o{ COMMENT : a
  ALERT ||--o{ ALERT_EVENT : historise
  USER ||--o{ ALERT : "assignée à"
  RULE }o--o{ RISK_SCORE : "snapshot dans explanation_json"
  MODEL_VERSION ||--o{ RISK_SCORE : "model_version"
  USER ||--o{ AUDIT_LOG : "acteur"
  SETTING
  REVOKED_TOKEN
```

## 5. Séquence : import → scoring → alerte

```mermaid
sequenceDiagram
  actor A as Analyste
  participant UI as Interface React
  participant API as FastAPI /imports
  participant IMP as Service import
  participant SC as Service scoring
  participant DB as Base de données
  A->>UI: Dépose un CSV, « Aperçu »
  UI->>API: POST /imports/preview
  API->>IMP: contrôle fichier + validation lignes
  IMP-->>UI: bilan + erreurs (rien enregistré)
  A->>UI: « Importer et analyser »
  UI->>API: POST /imports
  API->>IMP: valide, rejette doublons (RG-01/02)
  IMP->>DB: ImportBatch + Transactions
  IMP->>SC: score_transactions(lot)
  SC->>DB: historique des comptes (60 j)
  SC->>SC: variables (anti-fuite) → règles → modèle → agrégation
  SC->>DB: RiskScore (version modèle + règles) + Alert si score ≥ seuil
  SC->>DB: AuditLog (chaîné)
  API-->>UI: bilan (acceptées, rejetées, alertes)
```

## 6. Séquence : traitement d'une alerte

```mermaid
sequenceDiagram
  actor An as Analyste
  actor Su as Superviseur
  participant API as API alertes
  participant DB as Base
  An->>API: PATCH status=in_progress (prise en charge)
  API->>DB: Alert + AlertEvent + AuditLog
  An->>API: POST /conclude (motif obligatoire, RG-05)
  API->>DB: Investigation, statut confirmed|not_confirmed
  alt non confirmée
    An->>API: POST /close
  else confirmée
    Su->>API: POST /close (validation superviseur)
  end
  API->>DB: statut closed (trace conservée, RG-04)
  Su->>API: POST /reopen (motif) — historisé
```

## 7. Cycle de vie d'un modèle

```mermaid
stateDiagram-v2
  [*] --> candidat: détection (registre)
  candidat --> approuve: approbation (≠ enregistreur)
  approuve --> actif: activation (admin)
  actif --> archive: nouvelle activation
  archive --> actif: retour arrière
```

## 8. Machine à états d'une alerte

```mermaid
stateDiagram-v2
  [*] --> new
  new --> assigned
  new --> in_progress
  assigned --> in_progress
  in_progress --> pending
  pending --> in_progress
  in_progress --> confirmed: conclusion
  in_progress --> not_confirmed: conclusion
  confirmed --> closed: validation superviseur
  not_confirmed --> closed
  closed --> in_progress: réouverture (superviseur, motif)
```

## 9. Décisions techniques (annexe C du cahier des charges)

| Question | Décision de cette version |
|---|---|
| Contexte | Démonstrateur / projet académique avec chemin vers un pilote ; données synthétiques |
| Source de données | Générateur synthétique reproductible (`ml/data`) ; import CSV pour toute autre source autorisée |
| Mode de scoring | **Batch** à l'import + **unitaire** (recalcul d'une transaction). Pas de flux temps réel |
| Base SQL | **PostgreSQL** cible (compose), **SQLite** pour l'exécution locale ; mêmes migrations |
| Rôles | admin, analyste, superviseur, auditeur ; double contrôle sur fraude confirmée et sur l'approbation des modèles |
| Volumes | Conçu pour des dizaines de milliers de lignes par import (scoring par lots de 5 000, arrière-plan au-delà de 2 000) ; non testé à très grande échelle |
| Règles | 11 règles initiales formalisées, justifiées et versionnées (à valider avec le métier) |
| Conservation / hébergement | Paramètre indicatif ; à définir avec le responsable conformité |
