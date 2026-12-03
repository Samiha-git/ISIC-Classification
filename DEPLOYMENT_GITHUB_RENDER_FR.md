# Déploiement GitHub + Render — ISIC Intelligence Engine v0.9.8

Cette version prépare un **pilote privé hébergé**. L'application reste une application Streamlit ; l'hébergement Render signifie que les traitements et les données du pilote s'exécutent sur l'infrastructure Render, et non exclusivement sur le poste de l'utilisateur.

## 1. Avant publication GitHub

1. Décompresser l'archive et vérifier le contenu du dossier `ISIC_Intelligence_Engine_v0.9.8/`.
2. Vérifier que `data/isic_engine.db`, les fichiers `.env`, `.streamlit/secrets.toml`, les imports utilisateurs et les données confidentielles ne sont pas ajoutés au dépôt.
3. Le `.gitignore` exclut la base SQLite et les dossiers d'exécution, mais conserve `data/references/` et les exemples explicitement synthétiques.
4. Créer un dépôt GitHub **Private** pour le pilote. Ne publier aucun jeu de données réel ou confidentiel.
5. Commit/push les fichiers de l'application, `render.yaml`, `requirements.txt` et la documentation.

Commandes depuis le dossier du projet :

```bash
git init
git add .
git status --short   # vérifier la liste avant commit
git commit -m "ISIC Intelligence Engine v0.9.8"
git branch -M main
git remote add origin https://github.com/ORG/REPOSITORY.git
git push -u origin main
```

Remplacer `ORG/REPOSITORY` par l'adresse réelle du dépôt.

## 2. Générer le hash du mot de passe

Ne pas placer le mot de passe en clair dans GitHub, le code, `render.yaml` ou un fichier versionné.

Sur un poste de confiance, dans l'environnement Python du projet :

```bash
python scripts/generate_password_hash.py
```

Saisir deux fois le mot de passe. Copier le hash généré dans un gestionnaire de secrets temporaire, puis le renseigner dans les variables d'environnement Render.

## 3. Créer le service Render

Deux options :

- Dans Render, choisir **New → Blueprint** et connecter le dépôt contenant `render.yaml`.
- Ou créer un Web Service Python en reprenant les commandes du `render.yaml`.

Le Blueprint Free prévoit :

- `pip install -r requirements.txt` comme commande de build ;
- `bash scripts/render_start.sh` comme commande de démarrage ;
- Streamlit sur `0.0.0.0:$PORT` ;
- un répertoire de travail `/tmp/isic-engine-data` ;
- `ISIC_DATA_DIR=/tmp/isic-engine-data` ;
- aucun disque persistant (compatible avec Render Free).
- authentification activée par défaut.

Le plan Free ne fournit pas de disque persistant. Les données écrites dans `/tmp/isic-engine-data` sont éphémères : elles peuvent être perdues lors d'un redémarrage, d'un redéploiement ou d'une mise en veille/réactivation du service. Les fichiers de référence livrés avec le dépôt sont recopiés au démarrage, mais les imports utilisateurs, la base SQLite et l'historique de travail ne sont pas garantis après la disparition de l'instance. Pour conserver les imports et l'historique, il faut un stockage persistant compatible ou une base de données externe.

## 4. Configurer les secrets Render

Dans **Environment**, renseigner :

| Variable | Valeur |
|---|---|
| `ISIC_AUTH_ENABLED` | `true` |
| `ISIC_AUTH_USERNAME` | Identifiant dédié au pilote |
| `ISIC_AUTH_PASSWORD_HASH` | Hash PBKDF2 généré à l'étape 2 |
| `ISIC_DEPLOYMENT_MODE` | `hosted` |
| `ISIC_DATA_DIR` | `/tmp/isic-engine-data` |

Ne pas utiliser un identifiant ou mot de passe professionnel partagé avec d'autres services. Pour plusieurs testeurs, cette version utilise un identifiant de pilote commun : prévoir une rotation du mot de passe après le pilote. Une gestion multi-utilisateur avec rôles n'est pas encore incluse.

## 5. Persistance et référentiels

Au premier démarrage, `scripts/render_start.sh` prépare le dossier de données. `security/prepare_runtime.py` copie les référentiels livrés avec l'application vers le répertoire d'exécution lorsqu'ils sont absents. Sur Render Free, la base SQLite et les fichiers importés sont stockés dans un système de fichiers éphémère : ils peuvent disparaître lors d'un redémarrage, d'un redéploiement ou d'une mise en veille/réactivation.

Le module **Data & History Management** peut produire une sauvegarde, mais une sauvegarde conservée uniquement dans le même répertoire éphémère ne constitue pas une sauvegarde durable. Télécharger les sauvegardes hors de l'instance. Pour une utilisation durable avec conservation des imports et de l'historique, utiliser un plan avec stockage persistant ou une base externe.

## 6. Contrôles avant d'envoyer le lien au collègue

- [ ] L'URL Render ouvre l'écran de connexion.
- [ ] Un mot de passe incorrect est refusé.
- [ ] Le bon identifiant/mot de passe donne accès à l'application.
- [ ] Le bouton de déconnexion ferme la session.
- [ ] Rev.4 et Rev.5 sont disponibles dans Reference Data.
- [ ] Classification unitaire et par fichier testées avec des données synthétiques.
- [ ] Mapping testé sur un petit fichier synthétique.
- [ ] Import, export, sauvegarde et redémarrage vérifiés.
- [ ] Aucun jeu de données confidentiel n'est utilisé.
- [ ] Le comportement éphémère est vérifié après redémarrage ; les imports utilisateurs ne sont pas supposés persistants sur Free.

## 7. Limites de sécurité de cette version

L'écran login protège l'accès à l'application avec un identifiant unique et un hash PBKDF2. Il ne s'agit pas d'un système d'identité d'entreprise : pas de MFA, pas de rôles, pas de comptes individuels, pas de révocation par utilisateur et pas de limitation avancée des tentatives. L'authentification repose sur l'état de session Streamlit ; la fermeture ou l'expiration de la session demande une nouvelle connexion.

Le lien Render ne doit être transmis qu'aux personnes autorisées. Pour un pilote impliquant des données sensibles ou institutionnelles, obtenir d'abord l'accord de sécurité informatique de l'organisme et utiliser des données synthétiques ou anonymisées. L'authentification applicative ne remplace pas les contrôles d'accès réseau ni les règles de protection des données.

## 8. Retour au mode local

Par défaut, l'authentification est désactivée en local (`ISIC_AUTH_ENABLED=false`). Pour tester le login en local, définir les trois variables `ISIC_AUTH_ENABLED=true`, `ISIC_AUTH_USERNAME` et `ISIC_AUTH_PASSWORD_HASH` avant `streamlit run app.py`.
