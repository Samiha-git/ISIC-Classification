# Installation — ISIC Intelligence Engine v0.9.7 (Windows)

1. Extraire le dossier `ISIC_Intelligence_Engine_v0.9.7` dans un emplacement de travail.
2. Ouvrir PowerShell dans ce dossier.
3. Créer un environnement Python : `py -m venv .venv`
4. Activer l'environnement : `.venv\\Scripts\\Activate.ps1`
5. Installer les dépendances : `python -m pip install --upgrade pip` puis `pip install -r requirements.txt`
6. Lancer l'application : `streamlit run app.py`

La base SQLite incluse se trouve dans `data/isic_engine.db`. Avant une mise à niveau d'une installation existante, sauvegarder cette base. Pour conserver les données lors des mises à jour, définir la variable d'environnement `ISIC_DATA_DIR` vers un dossier de données persistant avant de lancer Streamlit.

Les fichiers de référentiels détectés automatiquement doivent être placés dans `data/references/`. Le dossier `data/official_sources/` est conservé comme archive de sources mais n'est pas scanné par le chargeur automatique.

La v0.9.7 ne distribue volontairement pas le dossier `.venv` : l'environnement doit être recréé sur la machine cible afin d'éviter les dépendances à un chemin Python/Windows spécifique.
