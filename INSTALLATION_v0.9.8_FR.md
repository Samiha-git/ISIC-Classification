# Installation — ISIC Intelligence Engine v0.9.8

## Installation locale

```bash
python -m venv .venv
# Windows PowerShell : .venv\\Scripts\\Activate.ps1
# macOS/Linux : source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

L'authentification est désactivée par défaut en local. Pour l'activer, configurer `ISIC_AUTH_ENABLED=true`, `ISIC_AUTH_USERNAME` et `ISIC_AUTH_PASSWORD_HASH`.

## Déploiement hébergé

Suivre intégralement [DEPLOYMENT_GITHUB_RENDER_FR.md](DEPLOYMENT_GITHUB_RENDER_FR.md). Le service Render est configuré pour exiger l'authentification et utiliser un disque persistant. Ne pas publier la base SQLite locale ni des données réelles/confidentielles.

La base SQLite issue de la version précédente n’est volontairement pas incluse dans cette archive de déploiement. Une base vierge est créée au premier démarrage. Pour migrer des données existantes, effectuer une sauvegarde puis suivre une procédure de migration séparée ; ne pas publier la base dans GitHub.
