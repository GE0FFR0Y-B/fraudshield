# FraudShield — Pipeline ML, évaluation et fiche modèle

Reproduire : `python -m ml.data.generate_synthetic --n 20000` puis `python -m ml.training.train --version v1.0.0` (graine fixée : résultats identiques, vérifié par test). Fiche générée automatiquement : `ml/artifacts/v1.0.0/model_card.md` ; métriques complètes : `ml/artifacts/v1.0.0/metrics.json`.

## 1. Approche

- **Supervisée** (fraude vs légitime) car le jeu fournit des étiquettes, avec **comparaison** à un détecteur d'anomalies non supervisé (Isolation Forest) pour illustrer la limite « anomalie ≠ fraude ».
- **Variables** calculées uniquement à partir du **passé strict** du compte (voir `dictionnaire_donnees.md` §3). Un test vérifie l'absence de fuite : ajouter des transactions futures ne change pas les variables passées.
- **Découpage temporel** : 60 % les plus anciennes (entraînement), 20 % (validation : choix du modèle par PR-AUC et du seuil par F1), 20 % les plus récentes (test, jamais utilisé pour choisir).
- **Déséquilibre** (≈ 2,5 % de fraudes) : poids de classes ; métriques adaptées (PR-AUC, précision, rappel, F1) — l'exactitude seule serait trompeuse.

## 2. Résultats (jeu de test synthétique, 4 000 transactions, 101 fraudes)

| Modèle | PR-AUC validation | PR-AUC test | ROC-AUC test | F1 test (seuil validation) |
|---|:-:|:-:|:-:|:-:|
| Régression logistique (baseline) | 0,872 | 0,946 | 0,992 | 0,885 |
| **Random Forest (retenu)** | **0,927** | **0,962** | 0,993 | **0,909** |
| Gradient Boosting | 0,920 | 0,954 | 0,996 | 0,897 |
| Isolation Forest (non supervisé) | — | 0,814 | 0,982 | — |

Modèle retenu (seuil de décision interne 0,35) : précision **0,880**, rappel **0,941**, F1 **0,909**, faux positifs 13 / 3 899 légitimes (0,33 %), 6 fraudes manquées sur 101. Au seuil d'alerte de l'application (score ≥ 60) : précision 0,966, rappel 0,842, 16 fraudes manquées.

Par canal (test) : web (62 fraudes) précision 0,95 / rappel 0,97 ; mobile (33) 0,83 / 0,88 ; autres canaux : trop peu de positifs (≤ 4) pour conclure.

## 3. Lecture critique — à lire impérativement

- Ces scores sont **très favorables parce que les fraudes sont synthétiques** : elles ont été fabriquées avec des motifs nets (rafales, montants atypiques, nouvel appareil). Un jeu réel contient des fraudes plus subtiles, des étiquettes bruitées et une dérive : **les performances réelles seront inférieures**. Seule la fraude « discrète » injectée (≈ 13 % des événements) est volontairement difficile.
- Le score n'est **pas une probabilité calibrée** ; c'est un indice de priorisation.
- Peu de positifs dans certains segments : intervalles de confiance larges, aucune conclusion d'équité possible sans données réelles.
- Les « facteurs » sont calculés par **occlusion** (remplacement d'un groupe de variables par sa valeur médiane d'entraînement) : explication locale et approximative, pas une causalité.

## 4. Explicabilité, biais, dérive

- **Explicabilité** : règles déclenchées + facteurs du modèle affichés pour chaque alerte (`explanation_json`), avec versions.
- **Biais** : variables sensibles exclues ; analyse par canal fournie ; critère géographique désactivé par défaut ; à compléter par une analyse d'impact par segment sur données réelles.
- **Dérive** : le tableau de bord expose taux d'alerte, répartition des scores, faux positifs estimés et performances sur données étiquetées ; réentraîner après revue ; comparer chaque candidat à la version active.

## 5. Gouvernance

Entraînement → artefact versionné → enregistrement (candidat) → approbation par une autre personne → activation → retour arrière possible. Chaque score stocke `model_version` ; l'artefact embarque son schéma de variables (refus de chargement si incompatible) et la version de scikit-learn utilisée.
