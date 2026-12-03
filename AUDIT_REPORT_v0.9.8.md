# Rapport d'audit technique — ISIC Intelligence Engine v0.9.8

## Périmètre examiné

- `config.py`
- `database/database.py` et `database/models.py`
- `core/version_manager.py`
- `core/reference_loader.py`
- `views/reference_page.py`
- `security/prepare_runtime.py`
- `app.py`, `scripts/render_start.sh`
- `render.yaml`, `requirements.txt`, documentation de déploiement
- tests de gestion des référentiels et tests de non-régression disponibles
- base SQLite et fichiers réellement présents dans `data/references/`

## Constats initiaux

1. **Chemins historiques non portables — criticité élevée.** La base fournie contenait des chemins absolus Windows issus d'une installation v0.9.2. Après déplacement, ils ne désignaient plus les fichiers courants.
2. **Métadonnées de correspondance incomplètes — criticité moyenne.** L'import de correspondance ne copiait pas le fichier et n'enregistrait pas `stored_path`.
3. **Répertoire de référence pollué — criticité élevée.** Des CSV de test (`c.csv`, `corr.csv`) et des copies redondantes se trouvaient dans le répertoire scanné automatiquement. Le chargeur pouvait choisir le mauvais fichier et retourner une erreur.
4. **Configuration Render incohérente avec Free — criticité élevée.** Le manifeste indiquait `plan: starter` et un disque persistant de 1 Go, alors que la cible annoncée était Render Free.
5. **Ouverture SQLite — amélioration de robustesse.** La construction de l'URL SQLite était manuelle et la création du répertoire parent dépendait de `config.DATA_DIR`, même pour une base personnalisée.

## Corrections apportées

- Les nouveaux `stored_path` sont enregistrés relativement au dossier de références, au format portable avec `/`.
- `auto_load()` répare les anciens chemins absolus lorsqu'il retrouve un fichier de même empreinte SHA-256. La mise à jour concerne les sources structure, notes et correspondance.
- L'import de correspondance enregistre désormais son chemin source et peut copier le fichier dans le dossier de références, comme les imports de structure et de notes.
- `Reference Data` interprète les chemins relatifs depuis `config.REFERENCE_DIR` et conserve la gestion défensive des valeurs nulles / `NaN`.
- SQLite utilise `URL.create()` et crée le répertoire parent de la base demandée.
- Les fichiers de test et copies redondantes ont été retirés de `data/references/`. Le dossier contient désormais un exemplaire canonique de chaque source officielle : Rev.4, Rev.5 et la correspondance Rev.4 → Rev.5.
- Les tests ont été alignés sur l'emplacement réel `data/references/`.
- `render.yaml` cible maintenant `plan: free`, sans disque persistant, avec `ISIC_DATA_DIR=/tmp/isic-engine-data`. La documentation précise la nature éphémère de ce stockage.

## Résultats des tests

- **55 tests réussis** sur les tests exécutables dans l'environnement d'audit.
- `tests/test_i18n.py` et `tests/test_ui_smoke.py` n'ont pas été exécutés : Streamlit n'était pas installé dans l'environnement d'audit.
- Test de chargement propre des fichiers officiels : Rev.4 = **766 catégories**, Rev.5 = **830 catégories**, correspondance = **605 paires**, **0 erreur**.
- Test de déplacement d'une base contenant des chemins Windows historiques : les chemins ont été réparés et enregistrés relativement au nouveau dossier de références.
- Test de redémarrage logique avec base existante : les référentiels déjà chargés ne sont pas réimportés et les volumes restent inchangés.

## Limites et précautions

- Le fonctionnement Windows a été audité au niveau du code et des chemins, mais l'exécution des tests a été réalisée dans un environnement Linux/Python 3.13, pas sur un poste Windows.
- Render Free ne fournit pas de disque persistant. La base SQLite, les imports utilisateurs et l'historique de travail placés sous `/tmp/isic-engine-data` peuvent être perdus lors d'une mise en veille, d'un redémarrage ou d'un redéploiement. Les référentiels livrés dans le dépôt sont recopiés au démarrage ; cela ne restaure pas les imports utilisateurs.
- Pour une conservation durable des données, il faut un stockage persistant compatible avec le plan Render choisi. Une base de données externe demanderait une adaptation de la couche de persistance, car cette version est configurée autour de SQLite.
- Les avertissements SQLAlchemy liés à `datetime.utcnow()` subsistent ; ils n'ont pas bloqué les tests.
- Les dépendances de `requirements.txt` ne sont pas toutes verrouillées par version. Un verrouillage pourra améliorer la reproductibilité des déploiements, mais n'a pas été modifié dans ce correctif.

## Fichiers modifiés

- `config.py`
- `database/database.py`
- `core/version_manager.py`
- `core/reference_loader.py`
- `views/reference_page.py`
- `render.yaml`
- `DEPLOYMENT_GITHUB_RENDER_FR.md`
- `tests/test_version_manager.py`
- `tests/test_reference_loader.py`
- `data/references/` (nettoyage des fichiers de test et doublons)
