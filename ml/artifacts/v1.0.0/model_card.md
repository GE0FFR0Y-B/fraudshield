# Fiche modèle / Model card — v1.0.0

**Modèle retenu / Selected model :** `random_forest` (critère : PR-AUC sur la validation (jeu temporel))
**Entraîné le / Trained at :** 2026-11-14T09:45:58+00:00  |  **scikit-learn :** 1.9.1
**Schéma de variables / Feature schema :** 1.0

## Usage prévu / Intended use
Aide à la priorisation d'alertes pour des analystes. Un score élevé n'est pas une preuve de fraude ;
toute décision requiert une validation humaine. / Decision-support only; a high score is not proof of fraud.

## Données / Data
Fichier `synthetic_transactions.csv` (SHA-256 `5b249d4c41e33439…`), 20000 lignes,
502 positifs (2.51%). Découpage : temporel : 60 % les plus anciennes / 20 % / 20 % les plus récentes.
**Jeu synthétique** — ne reflète pas un environnement réel.

## Résultats (jeu de test, seuil choisi sur la validation = 0.35)
| Précision | Rappel | F1 | PR-AUC | ROC-AUC | Taux de faux positifs |
|---|---|---|---|---|---|
| 0.8796 | 0.9406 | 0.9091 | 0.9624 | 0.9931 | 0.0033 |

Matrice de confusion : TN=3886 FP=13 FN=6 TP=95

## Comparaison des candidats / Candidate comparison
| Modèle | PR-AUC validation | PR-AUC test | ROC-AUC test |
|---|---|---|---|
| logistic_regression | 0.8717 | 0.9461 | 0.9922 |
| random_forest | 0.9268 | 0.9624 | 0.9931 |
| gradient_boosting | 0.9203 | 0.9537 | 0.9961 |
| isolation_forest_unsupervised | — | 0.814 | 0.9815 |

## Analyse par canal / Segment analysis (test)
| Canal | N | Positifs | Précision | Rappel | Taux d'alerte |
|---|---|---|---|---|---|
| atm | 279 | 4 | 0.6667 | 1.0 | 0.0215 |
| mobile | 1494 | 33 | 0.8286 | 0.8788 | 0.0234 |
| pos | 525 | 2 | 0.5 | 1.0 | 0.0076 |
| transfer | 255 | 0 | None | None | 0.0 |
| web | 1447 | 62 | 0.9524 | 0.9677 | 0.0435 |

## Variables les plus influentes (occlusion moyenne, test)
- `time_since_prev_log` : 0.011
- `amount_ratio_mean` : 0.006
- `tx_count_1h` : 0.005
- `history_count` : 0.005
- `merchant_category` : 0.005
- `channel` : 0.004
- `amount_log` : 0.004
- `hour` : 0.004
- `device_new` : 0.003
- `sum_24h_log` : 0.003

## Limites / Limitations
- Données synthétiques ; recalibrer et revalider sur des données réelles et autorisées avant tout usage opérationnel.
- Aucune variable sensible (origine, genre, religion…) n'est utilisée. Le pays de transaction n'est utilisé que sous forme de « nouveauté » par rapport aux habitudes du compte.
- Surveiller la dérive des données/scores ; réentraîner uniquement après revue, versionnage et approbation.
