# FraudShield — Rapport final

## 1. Ce qui a été réalisé

Une plateforme web complète d'**aide à la détection de transactions suspectes**, bilingue **français / anglais** (bascule instantanée), couvrant l'ensemble du périmètre fonctionnel du cahier des charges :

- **Authentification et rôles** (admin, analyste, superviseur, auditeur) avec RBAC serveur, verrouillage, expiration sur inactivité, réinitialisation de mot de passe.
- **Import CSV** avec aperçu, validation ligne par ligne, rapport d'erreurs, anti-doublons, détection du type réel de fichier.
- **Consultation des transactions** (filtres, tri, pagination) avec séparation données brutes / variables / résultat du modèle.
- **Scoring hybride** : 11 règles métier versionnées et justifiées + modèle ML (Random Forest) + agrégation ; explications ; repli sur les règles.
- **Alertes et investigations** : statuts, affectation, commentaires, conclusion motivée, double contrôle, réouverture, SLA et escalade.
- **Tableau de bord et rapports** (PDF FR/EN, CSV) ; **administration** (utilisateurs, règles, seuils, modèles) ; **journal d'audit chaîné** vérifiable.
- **Pipeline ML reproductible** (données synthétiques, variables sans fuite, découpage temporel, baseline, comparaison, fiche modèle) et **registre de modèles** (approbation à deux, activation, retour arrière).
- **Industrialisation** : migrations Alembic, Docker/compose, CI GitHub Actions, tests automatisés, documentation.

## 2. Résultats

| Mesure | Valeur |
|---|---|
| Tests automatisés | 22 backend/ML + 8 frontend + 2 e2e, tous réussis |
| Modèle retenu (jeu de test synthétique) | Random Forest : précision 0,88 · rappel 0,94 · F1 0,91 · PR-AUC 0,96 (baseline logistique : PR-AUC 0,95) |
| Import de l'exemple fourni | 165 lignes → 159 acceptées, 6 rejetées (motifs attendus), 9 alertes |
| Routes API | 41 chemins documentés (OpenAPI) |
| Langues | FR / EN, dictionnaires de 507 clés vérifiés par test |

⚠️ Les performances du modèle viennent de **données synthétiques à motifs nets** : elles démontrent la chaîne technique, **pas** l'efficacité réelle (voir `modele_ml.md` §3).

## 3. Conformité au cahier des charges (livrables §18)

| Livrable attendu | Emplacement |
|---|---|
| Spécifications fonctionnelles et règles métier | `docs/specifications_fonctionnelles.md` |
| Maquettes des écrans principaux | `docs/screenshots/` (captures de l'application réelle) |
| Diagrammes UML (cas d'utilisation, classes, séquences, architecture) | `docs/architecture.md` (Mermaid) |
| Script SQL ou migrations | `backend/alembic/versions/`, `database/schema.sql` |
| Code React et Python/FastAPI organisé et commenté | `frontend/`, `backend/` |
| Pipeline ML reproductible, baseline, rapport d'évaluation, fiche modèle | `ml/`, `docs/modele_ml.md`, `ml/artifacts/v1.0.0/` |
| Documentation API OpenAPI et exemples | `docs/api.md`, `docs/openapi.json`, `/api/docs` |
| Jeu de données synthétique et dictionnaire | `ml/data/`, `docs/dictionnaire_donnees.md` |
| Tests automatisés et rapport de recette | `backend/tests/`, `frontend/src/test/`, `frontend/e2e/`, `docs/rapport_recette.md` |
| Docker, CI/CD, guide de déploiement | `docker-compose.yml`, `*/Dockerfile`, `.github/workflows/ci.yml`, `docs/guide_administrateur.md` |
| Guide utilisateur et guide administrateur | `GUIDE_UTILISATEUR_FR.*`, `USER_GUIDE_EN.*`, `docs/guide_administrateur.md` |
| Rapport final | ce document |

**Hors périmètre respecté** (§2.2) : aucun blocage automatique de paiement, aucune connexion bancaire, aucune décision automatique de culpabilité, aucun attribut sensible, pas d'application mobile native (interface responsive uniquement).

## 4. Personnalisations ajoutées au cahier des charges

Bilinguisme complet FR/EN (y compris PDF et erreurs d'API par codes stables) ; journal d'audit **chaîné** et vérificateur d'intégrité ; **double contrôle** sur la clôture d'une fraude confirmée et sur l'approbation des modèles ; **repli** automatique sur les règles ; **masquage** des références pour l'auditeur ; neutralisation de l'**injection CSV** ; règle géographique désactivée par défaut avec justification obligatoire ; mode de lancement **sans Docker ni Node** (interface précompilée) pour les débutants ; aperçu d'import sans persistance ; historique des scores conservé à chaque recalcul.

## 5. Limites connues

1. Données et fraudes **synthétiques** ; seuils et poids de règles **de démonstration** à calibrer avec le métier et des données autorisées.
2. Scoring **batch/unitaire** uniquement ; pas de flux temps réel ni de file de tâches distribuée (tâches de fond FastAPI ; Celery/Redis non implémentés).
3. Pas de MFA, de purge automatique, de chiffrement applicatif au repos ; limiteur de débit et verrou d'audit **par processus** (voir `securite_conformite.md`).
4. Docker/PostgreSQL non exécutés pendant la construction ; pas de test de charge ; Chromium seul testé ; pas d'audit d'accessibilité formel.
5. Les explications par occlusion sont approximatives ; la détection est limitée à des signaux d'historique de compte (pas de graphe de relations, de géolocalisation fine ou de biométrie comportementale).
6. Pas d'apprentissage à partir des décisions d'analystes (boucle de rétroaction) dans cette version.
7. Un seul modèle chargé à la fois, en mémoire du processus.

## 6. Risques et mesures (chap. 17)

| Risque | Mesure en place | Reste à faire |
|---|---|---|
| Données insuffisantes / non représentatives | Générateur reproductible, avertissements explicites | Obtenir un jeu réel autorisé, revalider |
| Trop de faux positifs | Seuils réglables, indicateur de faux positifs, double contrôle | Calibrer les coûts d'erreur avec le métier |
| Biais / discrimination | Pas de variable sensible, règle géographique inactive, analyse par canal | Analyse d'équité sur données réelles |
| Dérive du modèle | Indicateurs, versionnement, retour arrière | Supervision automatisée, réentraînements planifiés |
| Fuite de données | Pseudonymisation, masquage, RBAC, audit | MFA, chiffrement au repos, AIPD |
| Dépendance à une version de scikit-learn | Versions figées, repli sur règles | Format de modèle portable (ONNX) |

## 7. Pistes d'évolution

Temps réel (API de scoring + file de messages) ; Celery/Redis pour les gros lots ; MFA / SSO (OIDC) ; cookie `HttpOnly` ; boucle de rétroaction (réentraînement à partir des conclusions validées) ; calibration des scores ; SHAP et monitoring de dérive (PSI) automatisés ; modèles de graphe ; tableaux de bord par segment ; connecteurs sécurisés vers des sources autorisées ; purge/anonymisation selon la rétention ; export OpenTelemetry ; support d'autres langues (le dispositif i18n le permet).

## 8. Décisions à confirmer (annexe C)

Voir `docs/architecture.md` §9 : le contexte retenu est un **démonstrateur**. Avant un pilote réel, il faut confirmer la source de données et ses conditions de réutilisation, le mode de scoring, la base SQL (PostgreSQL), les circuits d'approbation, les volumes cibles, les règles validées par le métier et les contraintes de conservation/hébergement.
