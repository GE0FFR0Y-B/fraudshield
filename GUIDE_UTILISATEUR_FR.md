# FraudShield — Guide d'utilisation

*Plateforme d'aide à la détection des transactions suspectes — version 1.0*

> **À retenir avant de commencer.** FraudShield **aide à prioriser** des transactions à examiner. Un score élevé n'est **jamais une preuve de fraude** : il indique un risque. Toute décision est prise par une personne.
> Les données fournies avec le projet sont **synthétiques** (inventées) : aucune donnée réelle n'est utilisée.

---

## Sommaire

1. [Démarrer l'application](#1-démarrer-lapplication)
2. [Se connecter, comptes de démonstration](#2-se-connecter)
3. [Changer de langue (français / anglais)](#3-changer-de-langue)
4. [Les rôles et ce que chacun peut faire](#4-les-rôles)
5. [Visite guidée des écrans](#5-visite-guidée-des-écrans)
6. [Parcours pas à pas](#6-parcours-pas-à-pas)
7. [Comprendre un score](#7-comprendre-un-score)
8. [Exports et rapports](#8-exports-et-rapports)
9. [Questions fréquentes et dépannage](#9-questions-fréquentes-et-dépannage)
10. [Glossaire](#10-glossaire)

---

## 1. Démarrer l'application

Trois façons de lancer FraudShield. **Choisissez la première si vous débutez.**

### Option A — Lancement simple, sans Docker (recommandé pour tester)

**Prérequis :** Python 3.11 ou plus récent (<https://www.python.org/downloads/>). Sous Windows, cochez *« Add Python to PATH »* à l'installation. Node.js n'est **pas** nécessaire : l'interface est déjà compilée dans `frontend/dist`.

1. Décompressez le fichier ZIP.
2. **Windows :** double-cliquez sur `scripts\run_local.bat`.
   **Linux / macOS :** ouvrez un terminal dans le dossier et tapez `bash scripts/run_local.sh`.
3. Patientez : au premier lancement, l'installation des composants (1 à 3 minutes) puis la création de la base et des données de démonstration (environ 30 à 60 secondes) sont automatiques. Attendez de voir `Uvicorn running on http://127.0.0.1:8000`.
4. Ouvrez votre navigateur sur **<http://localhost:8000>**.
5. Pour arrêter : `Ctrl + C` dans la fenêtre noire.

Vos données sont dans le fichier `backend/data/fraudshield.db`. Pour repartir de zéro, arrêtez l'application et supprimez ce fichier.

### Option B — Docker (PostgreSQL inclus)

1. Installez Docker Desktop.
2. Copiez `.env.example` en `.env`, puis éditez `SECRET_KEY` (32 caractères aléatoires minimum) et `POSTGRES_PASSWORD`.
3. Dans le dossier du projet : `docker compose up --build`.
4. Ouvrez **<http://localhost:8080>**.

### Option C — Mode développeur (Node.js 20+ et Python)

Terminal 1 : `cd backend && SEED_DEMO_DATA=true uvicorn app.main:app --reload`
Terminal 2 : `cd frontend && npm install && npm run dev` puis ouvrez <http://localhost:5173>.

---

## 2. Se connecter

![Écran de connexion](docs/screenshots/01_connexion.png)

Saisissez votre **e-mail ou nom d'utilisateur** et votre **mot de passe**, puis *Se connecter*.

**Comptes de démonstration** (mot de passe pour tous : `FraudShield#2026`) :

| Rôle | E-mail | Nom d'utilisateur |
|---|---|---|
| Administrateur | `admin@fraudshield.local` | `admin` |
| Analyste fraude | `analyste@fraudshield.local` | `analyste` |
| Analyste fraude (2) | `analyste2@fraudshield.local` | `analyste2` |
| Superviseur | `superviseur@fraudshield.local` | `superviseur` |
| Auditeur | `auditeur@fraudshield.local` | `auditeur` |

> ⚠️ Ces comptes sont réservés à la démonstration. **Ne les conservez jamais en production** (voir le guide administrateur).

**Sécurité de la connexion**

- Après **5 échecs consécutifs**, le compte est verrouillé **15 minutes**.
- Votre session expire après une période d'**inactivité** (30 minutes par défaut, réglable par l'administrateur). Tant que vous travaillez, elle se prolonge automatiquement.
- **Mot de passe oublié ?** Cliquez sur le lien sous le formulaire, saisissez votre e-mail. Si le serveur d'envoi de courriels n'est pas configuré (cas de la démonstration), le lien de réinitialisation s'affiche dans les journaux du serveur (la fenêtre noire) — voir le guide administrateur.
- Mot de passe : 10 caractères minimum, avec majuscule, minuscule et chiffre.

---

## 3. Changer de langue

L'application est disponible en **français** et en **anglais**.

- Cliquez sur **FR** ou **EN** en haut à droite (également sur l'écran de connexion). Le changement est **immédiat**, sans rechargement ni perte de ce que vous faisiez.
- Votre choix est **mémorisé** sur votre appareil et, une fois connecté, sur votre compte : à la prochaine connexion, l'application s'ouvre dans votre langue.
- Sont traduits : menus, boutons, messages d'erreur, formats de dates et de nombres, noms des règles, explications des scores, journal d'audit et **rapport PDF** (il suit la langue active au moment de l'export).
- Un nouvel utilisateur peut recevoir sa langue par défaut à la création du compte (Administration → Utilisateurs).

---

## 4. Les rôles

Chaque compte a un ou plusieurs rôles. L'application n'affiche que les écrans autorisés, et **le serveur refuse de toute façon** une action non permise (même par un accès direct à l'API).

| Fonction | Analyste | Superviseur | Auditeur | Admin |
|---|:-:|:-:|:-:|:-:|
| Tableau de bord | ✅ | ✅ | ✅ | ✅ |
| Voir transactions et alertes | ✅ | ✅ | ✅ (références masquées) | ✅ (lecture) |
| Importer un fichier CSV | ✅ | ✅ | — | ✅ |
| Prendre en charge, commenter, conclure une alerte | ✅ | ✅ | — | — |
| Affecter à un autre analyste, rouvrir, clôturer une fraude confirmée | — | ✅ | — | — |
| Exporter rapports (PDF/CSV) | — | ✅ | ✅ | ✅ |
| Journal d'audit | — | — | ✅ | ✅ |
| Règles, seuils, utilisateurs | — | lecture (règles, seuils) | — | ✅ |
| Modèles ML : approuver | — | ✅ | — | ✅ |
| Modèles ML : activer / revenir en arrière | — | — | — | ✅ |

*Séparation des responsabilités :* l'administrateur configure la plateforme mais ne traite pas les alertes ; l'auditeur est en lecture seule.

---

## 5. Visite guidée des écrans

Le menu à gauche (bouton ☰ sur téléphone) donne accès aux écrans. En haut : la bascule **FR / EN**, votre nom et *Se déconnecter*.

### 5.1 Tableau de bord

![Tableau de bord](docs/screenshots/02_tableau_de_bord.png)

- **Période** (7, 30 ou 90 jours) en haut à droite.
- **Bandeau d'indicateurs** : transactions analysées, alertes créées, taux d'alerte, alertes ouvertes, **alertes en retard** (en rouge), taux de traitement, délai moyen de prise en charge et de clôture.
- **Évolution quotidienne** : transactions (ligne), alertes créées et clôturées (barres).
- **Niveaux de risque**, **alertes par statut**, **par canal**, **décisions des analystes** (fraude confirmée / non confirmée, part de faux positifs estimés).
- **Modèle actif** : version, précision, rappel, F1 et PR-AUC calculés sur les transactions *étiquetées* de la période.
- **Alertes prioritaires** (cliquez pour ouvrir) et **activité récente** (si vos droits le permettent).

### 5.2 Transactions

![Transactions](docs/screenshots/05_transactions.png)

Liste paginée, triable (cliquez sur un en-tête de colonne) et filtrable : recherche (identifiant ou compte), canal, niveau de risque, statut, dates, montants. Cliquez sur une ligne pour le **détail**, qui sépare clairement :

1. **Données brutes** (ce qui a été importé),
2. **Variables calculées** (déduites de l'historique du compte),
3. **Résultat du modèle** (score, règles déclenchées, facteurs du modèle, versions utilisées).

Vous pouvez **recalculer le score** (le nouveau score s'ajoute à l'historique, l'ancien est conservé).

### 5.3 Importer des données

![Aperçu d'import](docs/screenshots/06_import_apercu.png)

Voir le parcours détaillé au §6.1.

### 5.4 Centre d'alertes

![Centre d'alertes](docs/screenshots/03_centre_alertes.png)

File des transactions dont le score dépasse le seuil d'alerte (60 par défaut). Onglets **À traiter / Conclues / Clôturées / Toutes**, filtres (priorité, mes alertes, non assignées, en retard). Tri par score décroissant par défaut. Le bouton **Prendre en charge** démarre le traitement en un clic.

### 5.5 Détail d'une alerte

![Détail d'une alerte](docs/screenshots/04_detail_alerte.png)

- **Cadran de score** (0-100) avec repères des seuils de risque.
- **« Pourquoi cette alerte ? »** : règles déclenchées et facteurs du modèle (voir §7).
- **Actions** (selon vos droits), **commentaires**, **historique** complet et horodaté.

### 5.6 Investigations

Deux onglets : **En cours** (dossiers assignés, triés par échéance) et **Conclusions** (décisions enregistrées avec leur motif et leur validation).

### 5.7 Rapports

Exports PDF de synthèse, CSV des alertes (avec filtres) et CSV du journal d'audit (si autorisé).

### 5.8 Administration (selon droits)

Onglets **Utilisateurs**, **Règles**, **Paramètres**, **Modèles ML**, **Audit**. Détails dans le *guide administrateur*.

![Modèles ML en anglais](docs/screenshots/07_admin_models_en.png)

### 5.9 Mon profil

Modifier votre nom, **changer votre mot de passe**, consulter vos permissions.

### 5.10 Sur téléphone

L'interface s'adapte aux petits écrans (menu ☰, tableaux défilants).

![Vue mobile](docs/screenshots/08_mobile.png)

---

## 6. Parcours pas à pas

### 6.1 Importer et analyser un lot de transactions (analyste, superviseur, admin)

1. Menu **Importer des données**.
2. Cliquez *Choisir un fichier* (ou déposez-le) : prenez `ml/data/sample_import.csv` pour essayer (165 lignes dont 6 volontairement invalides).
3. Cliquez **Aperçu et contrôle** : **rien n'est enregistré**. Vous voyez le nombre de lignes valides/rejetées, les 10 premières lignes et la liste des erreurs (ligne, champ, explication).
4. Cliquez **Importer et analyser**. Le résultat affiche : acceptées, rejetées, analysées, alertes créées.
5. Si des lignes sont rejetées, **Télécharger le rapport d'erreurs (CSV)**, corrigez le fichier source et réimportez **uniquement** les lignes corrigées (les déjà acceptées seraient refusées comme doublons).
6. **Voir les alertes** pour traiter les nouvelles alertes.

**Format attendu** (CSV UTF-8, séparateur `,` `;` tabulation ou `|`, 5 Mo maximum) :

| Colonne | Obligatoire | Exemple / règle |
|---|:-:|---|
| `transaction_id` | ✅ | `TXN-000123` — unique (lettres, chiffres, `. _ : -`) |
| `transaction_timestamp` | ✅ | `2026-11-01T14:30:00Z` (ISO 8601 ; sans fuseau = UTC) ; pas dans le futur |
| `amount` | ✅ | `12500.50` — strictement positif |
| `currency` | ✅ | `XOF`, `EUR`… (code ISO à 3 lettres) |
| `channel` | ✅ | `web`, `mobile`, `pos`, `atm`, `transfer`, `api` |
| `account_ref` | recommandé | `ACC-12345` — **identifiant pseudonymisé**, jamais un vrai numéro |
| `merchant_category` | non | `retail`, `services`, `food`, `travel`, `electronics`, `utilities`, `other` |
| `country_code` | non | `BJ` |
| `device_ref` | non | `DEV-9876` (pseudonymisé) |
| `label_fraud` | non | `true/false/1/0/oui/non` — étiquette connue (sert uniquement aux indicateurs de performance) |

**Rejets possibles :** montant ≤ 0 ou illisible, date invalide ou future, devise inconnue, canal inconnu, identifiant déjà présent (dans le fichier ou en base), colonne obligatoire absente (le fichier entier est alors refusé). Un fichier qui n'est pas du texte CSV (image, PDF, archive, exécutable…) est refusé.

### 6.2 Traiter une alerte (analyste)

1. **Centre d'alertes** → ouvrez une alerte (ou *Prendre en charge* depuis la liste).
2. Lisez **« Pourquoi cette alerte ? »** et consultez la transaction (lien *Voir la transaction*).
3. Cliquez **Prendre en charge** puis, si besoin, **Mettre en attente** (ex. en attente du client) / **Reprendre**. Vous pouvez **Libérer** l'alerte pour qu'un autre analyste la traite.
4. Ajoutez des **commentaires** pour la traçabilité.
5. **Conclure l'investigation** : choisissez *Fraude confirmée* ou *Fraude non confirmée* et renseignez le **motif de clôture (obligatoire)**.
6. **Clôturer l'alerte** :
   - *non confirmée* → vous pouvez clôturer vous-même ;
   - *confirmée* → **validation d'un superviseur** requise (double contrôle).
7. Une alerte clôturée n'est **jamais supprimée**. Un **superviseur** peut la **rouvrir** en indiquant un motif ; la réouverture est historisée.

**Statuts :** Nouvelle → Assignée → En cours ⇄ En attente → Confirmée / Non confirmée → Clôturée.

**Délais (SLA) :** chaque alerte a une **échéance** (4 h pour *critique*, 24 h pour *élevé*, réglable). Dépassée, l'alerte passe **en retard** (affichée en rouge) et est **escaladée** automatiquement (visible dans l'historique et le tableau de bord).

### 6.3 Superviser (superviseur)

- Filtrez *Non assignées* ou *En retard* dans le Centre d'alertes ; **affectez** une alerte à un analyste depuis son détail (*Affecter à*).
- Validez les **fraudes confirmées** en clôturant les alertes concluées.
- Utilisez *Rapports* pour exporter la synthèse.
- Vous pouvez **approuver** un modèle candidat (Administration → Modèles ML), l'activation restant à l'administrateur.

### 6.4 Auditer (auditeur)

- *Administration → Audit* : filtrez par action ou auteur ; **Vérifier l'intégrité du journal** contrôle que personne n'a modifié les entrées passées (chaînage par empreintes).
- Les références de compte et d'appareil sont **masquées** (`ACC-•••12`) pour votre rôle.

---

## 7. Comprendre un score

Le **score de risque (0-100)** combine deux sources :

1. **Règles métier explicites** (ex. « fréquence anormale sur 1 heure », « montant très supérieur aux habitudes du compte »). Chaque règle déclenchée ajoute son *poids*. Les règles sont listées avec les valeurs observées.
2. **Un modèle de Machine Learning** (Random Forest, version indiquée) qui estime, d'après des variables calculées sur l'historique du compte, à quel point l'opération ressemble à des cas de fraude connus. Les **facteurs** affichés montrent les groupes de variables qui ont le plus relevé le score (valeur en points).

**Agrégation :** `score = min(100, max(règles, modèle) + 0,25 × min(règles, modèle))`. Si le modèle est désactivé ou indisponible, **les règles seules** sont utilisées (dégradation maîtrisée).

**Niveaux** (seuils initiaux de démonstration, modifiables) : Faible < 30 ≤ Modéré < 60 ≤ Élevé < 80 ≤ Critique. Une alerte est créée dès **60**.

**Traçabilité :** chaque score conserve la **version du modèle** (ex. `v1.0.0`) et la **version des règles** (ex. `rv1`) ; recalculer un score en ajoute un, l'ancien reste consultable.

**Limites à garder en tête**

- Un score élevé = **risque à examiner**, pas une preuve. Un score faible n'est pas une garantie.
- Le modèle fourni a été entraîné sur des **données synthétiques** ; ses performances affichées ne préjugent pas de résultats réels.
- Les facteurs expliquent *le calcul*, pas *la cause réelle* d'une fraude.
- Aucun critère personnel sensible (origine, genre, religion…) n'est utilisé.

---

## 8. Exports et rapports

*(Superviseur, auditeur, admin)* Menu **Rapports** :

- **Rapport de synthèse (PDF)** — dans la **langue active** (FR ou EN), avec période, auteur, date de génération, indicateurs et avertissement sur l'usage des scores.
- **Alertes (CSV)** — selon la période, le statut et la priorité choisis.
- **Journal d'audit (CSV)** — auditeur/admin.

Dans les CSV, toute cellule commençant par `=`, `+`, `-` ou `@` est préfixée d'une apostrophe pour empêcher l'exécution de formules dans Excel (*injection CSV*). Chaque export est inscrit dans le journal d'audit.

---

## 9. Questions fréquentes et dépannage

**La page ne s'ouvre pas sur localhost:8000.** Vérifiez que la fenêtre noire affiche `Uvicorn running…`. Au premier lancement, attendez la fin de la création des données de démonstration. Si le port 8000 est occupé, fermez l'autre programme.

**« python n'est pas reconnu » (Windows).** Réinstallez Python en cochant *Add Python to PATH*, ou utilisez `py -3` à la place de `python`.

**J'ai oublié mon mot de passe.** Utilisez *Mot de passe oublié* ; sans serveur d'e-mail, demandez à l'administrateur de le réinitialiser (Administration → Utilisateurs → *Réinitialiser*). En démonstration, le lien est visible dans la fenêtre noire.

**« Compte temporairement verrouillé ».** Attendez 15 minutes ou demandez à l'administrateur de le réactiver.

**Mon import est refusé : « Colonnes obligatoires manquantes ».** Vérifiez la première ligne du fichier : `transaction_id,transaction_timestamp,amount,currency,channel` doivent exister (sans faute de frappe). Enregistrez en **CSV UTF-8** depuis Excel (*CSV UTF-8 (délimité par des virgules)*).

**Toutes mes lignes sont « Transaction déjà enregistrée ».** Ce fichier (ou ces identifiants) a déjà été importé : chaque `transaction_id` doit être unique.

**Pourquoi aucune alerte après mon import ?** Aucun score n'a atteint le seuil d'alerte (60). Consultez *Transactions* pour voir les scores, ou demandez à l'administrateur d'ajuster le seuil.

**L'application est en anglais alors que je veux le français.** Cliquez **FR** en haut à droite ; le choix est mémorisé.

**Je ne vois pas le menu « Administration » / « Rapports ».** Votre rôle ne le permet pas — c'est normal. Contactez l'administrateur si vous pensez avoir besoin de ces droits.

**Mon écran affiche « Votre session a expiré ».** Période d'inactivité dépassée : reconnectez-vous.

---

## 10. Glossaire

| Terme | Signification |
|---|---|
| **Score de risque** | Note de 0 à 100 indiquant le niveau de suspicion d'une transaction. |
| **Alerte** | Transaction dont le score dépasse le seuil : elle doit être examinée. |
| **Faux positif** | Alerte pour une opération finalement légitime. |
| **Faux négatif** | Fraude non détectée. |
| **Précision** | Parmi les alertes, part de vraies fraudes. |
| **Rappel** | Parmi les vraies fraudes, part détectée. |
| **PR-AUC** | Mesure de qualité adaptée aux données très déséquilibrées (1 = parfait). |
| **Pseudonymisation** | Remplacement des identifiants réels par des codes (ex. `ACC-12345`). |
| **SLA / échéance** | Délai cible de traitement d'une alerte. |
| **Escalade** | Signalement automatique d'une alerte dont l'échéance est dépassée. |
| **Modèle candidat / actif** | Version du modèle ML en attente d'approbation / utilisée en production. |
| **Dérive** | Évolution des données qui dégrade les performances d'un modèle. |
