# FraudShield — Sécurité, conformité et gouvernance

## 1. Mesures implémentées

| Domaine | Mesure | Où |
|---|---|---|
| Authentification | Mots de passe **Argon2id** ; politique (≥ 10 car., majuscule, minuscule, chiffre, pas l'identifiant) ; jetons JWT signés à durée limitée ; **révocation** à la déconnexion ; comparaison à temps quasi constant (hash factice si compte inconnu) | `core/security.py`, `api/auth.py` |
| Force brute | Verrouillage 15 min après 5 échecs ; limiteur de débit par IP (connexion 20/min, mot de passe oublié 5/min) | `api/auth.py`, `core/ratelimit.py` |
| Session | Expiration sur **inactivité** configurable ; renouvellement tant que l'utilisateur est actif | `auth/AuthContext.tsx`, `/auth/refresh` |
| Autorisation | **RBAC côté serveur** sur chaque route, moindre privilège, séparation des responsabilités (l'admin ne traite pas les alertes ; l'auditeur est en lecture seule) | `api/deps.py::require` |
| Données personnelles | Identifiants de compte/appareil **pseudonymisés** à la source ; **masquage** (`ACC-•••12`) pour les rôles sans `transactions:view_refs` | `api/serializers.py` |
| Fichiers importés | Taille bornée (lecture limitée), détection de **type réel** (signatures binaires, NUL), encodage UTF-8, nom de fichier assaini, **jamais écrits sur disque ni exécutés** | `services/importer.py`, `api/imports.py` |
| Injection | Requêtes ORM paramétrées (pas de SQL concaténé) ; validation Pydantic ; **neutralisation des formules CSV** à l'export | `services/reports.py` |
| Journalisation | **Audit chaîné** (SHA-256) vérifiable ; pas de secrets dans les journaux ; erreurs internes non divulguées | `services/audit.py`, `core/errors.py` |
| En-têtes / CORS | `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Cache-Control: no-store` sur l'API, HSTS en production ; CSP stricte dans Nginx ; CORS restreint | `main.py`, `frontend/nginx.conf` |
| Secrets | Variables d'environnement ; refus de démarrer en production avec une clé faible ; `.env` ignoré par Git | `core/config.py` |
| Intégrité des alertes | Pas de suppression ; historique en ajout seul ; réouverture motivée | `services/alerts.py` |
| Gouvernance ML | Registre de versions ; **approbation par une autre personne** ; activation tracée ; retour arrière ; scores liés à la version | `services/model_registry.py` |
| Chaîne logicielle | Dépendances figées ; `pip-audit` / `npm audit` dans la CI ; conteneur non-root | `requirements.txt`, CI, Dockerfile |

## 2. Risques résiduels et limites (à traiter avant un usage réel)

1. **Jeton en `sessionStorage`** : exposé en cas de XSS ; la CSP et l'absence de HTML injecté (React échappe par défaut) limitent le risque. Pour un déploiement sensible, passer à un cookie `HttpOnly` + `SameSite` avec protection CSRF.
2. **Pas de MFA** (authentification multifacteur) : à ajouter pour les rôles admin/superviseur.
3. **Limiteur de débit et verrou d'audit en mémoire par processus** : en multi-instances, utiliser Redis (limiteur) et un verrou consultatif PostgreSQL (chaîne d'audit).
4. **Chiffrement au repos** non géré par l'application : à assurer au niveau base/disque/sauvegardes.
5. **Aucune purge automatique** appliquant la durée de conservation (paramètre indicatif seulement).
6. **Détection de virus** sur les fichiers non implémentée (les fichiers ne sont jamais exécutés ni stockés).
7. Le journal d'audit est protégé contre l'altération *détectable* (chaînage) mais un attaquant maître de la base pourrait recalculer toute la chaîne : exporter régulièrement l'empreinte finale vers un support externe.
8. Les routes de déconnexion/rafraîchissement stockent des jetons révoqués : purge opportuniste des expirés (à planifier pour gros volumes).

## 3. Conformité et protection des données (RGPD / lois locales)

Le projet **ne fournit pas de conseil juridique**. Points d'attention pour un déploiement réel :

- **Base légale et finalité** : prévention de la fraude ; documenter l'intérêt légitime ou l'obligation applicable. Réaliser une **AIPD** (analyse d'impact) car il y a profilage.
- **Minimisation** : seules les colonnes nécessaires sont importées ; références pseudonymisées ; pas de données de santé, opinions, origine, etc.
- **Décision automatisée** : le système **ne bloque aucune opération et ne sanctionne personne** ; chaque alerte requiert un examen humain avec motif. Prévoir une procédure de contestation côté métier.
- **Droits des personnes** (accès, rectification, effacement) : la désactivation (pas de suppression) et la conservation de l'audit exigent une politique de rétention/anonymisation à définir avec le DPO.
- **Hébergement / transferts** : choisir un hébergement conforme aux exigences locales (localisation, sous-traitants).
- **Biais** : les critères géographiques (`R-GEO-01`) sont désactivés par défaut et soumis à justification ; aucune variable sensible n'entre dans le modèle ; surveiller les taux d'alerte par segment (canal, pays, tranche de montant) avant mise en production, avec jeu réel.

## 4. Menaces principales (modèle simplifié)

| Menace | Contre-mesure |
|---|---|
| Vol de compte / force brute | Politique de mots de passe, verrouillage, limitation, audit des échecs |
| Élévation de privilèges | RBAC serveur par route, tests de refus (`test_rbac_enforced_server_side`) |
| Import malveillant (fichier piégé, CSV injection, gros fichier) | Contrôle de type/taille/lignes, traitement en mémoire, neutralisation à l'export |
| Falsification de l'historique | Alertes sans suppression, évènements en ajout seul, audit chaîné |
| Mise en production d'un mauvais modèle | Registre, approbation par un tiers, retour arrière, repli sur les règles |
| Fuite de données personnelles | Pseudonymisation, masquage par rôle, pas de données sensibles dans les journaux |
