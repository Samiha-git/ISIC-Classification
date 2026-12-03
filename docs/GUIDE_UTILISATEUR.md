# ISIC Intelligence Engine — Guide utilisateur (v0.7)

## 1. Ce que fait l'outil, et ce qu'il ne fait pas
ISIC Intelligence Engine fonctionne **en local** (ni cloud, ni service d'IA externe). Il aide à classer des activités économiques, à rattacher une classification nationale à l'ISIC, à comparer les révisions de l'ISIC et à mesurer la qualité des données.
**Règle d'or :** tout ce que produit le moteur est une *suggestion*. Seuls les enregistrements acceptés ou corrigés par un expert (statuts *validated* / *modified*) comptent comme approuvés. Un score de similarité n'est pas une probabilité.

## 2. Installation et lancement
    pip install -r requirements.txt
    streamlit run app.py
Navigation : la page **Accueil** présente les modules sous forme de cartes numérotées (étape 1 = Données de référence) ; cliquez sur une carte pour l'ouvrir. Quand un module est ouvert, la barre horizontale en haut affiche tous les modules (celui ouvert est agrandi) ; le bouton 🏠 ramène à l'Accueil. Langue : bascule **EN | FR** en haut à droite. Les noms de colonnes des exports restent en anglais (schéma stable).

## 3. Première configuration (page Données de référence)
Les structures officielles ISIC Rév.4 et Rév.5 ainsi que la table de correspondance UNSD Rév.4→Rév.5 sont incluses dans `data/official_sources/` et les copies de référence sont disponibles dans `data/references/`. Les mises à jour doivent être obtenues auprès de l'UNSD (https://unstats.un.org/unsd/classifications/Econ).
**Méthode la plus simple — le dossier de référence.** Copiez vos fichiers dans `data/references/` puis (re)lancez l'application : elle les charge automatiquement, une fois, et seulement si un fichier change. Le nom du fichier doit contenir la révision : `ISIC_Rev5_structure.csv`, `ISIC_Rev4_structure.csv`, `ISIC_Rev5_notes.csv`, `ISIC_Rev4_to_Rev5_correspondence.xlsx`. La page Données de référence indique ce qui a été reconnu, chargé ou rejeté, avec un bouton *Relire le dossier*. Les CSV à séparateur `;` (Excel en français) sont acceptés.
**Mise à jour :** la base de données est dans `data/`. Une nouvelle version décompressée dans un nouveau dossier démarre vide (les références se rechargent automatiquement, pas l'historique de validation). Pour tout conserver, copiez l'ancien dossier `data/` dans le nouveau, ou définissez la variable d'environnement `ISIC_DATA_DIR` vers un dossier permanent.
Sinon, importez manuellement :

1. **Structure** Rév.5 et Rév.4 : CSV/Excel avec `code, title` (facultatif `parent_code, level`). Les lignes de section doivent précéder leurs divisions.
2. **Notes explicatives** (facultatif, recommandé) : `code` + colonnes `includes` / `excludes` / `explanatory`, ou `code, note_type, text`.
3. **Correspondance Rév.4→Rév.5** (page ISIC Rév.4 vs Rév.5) : la table officielle.
4. **Modèle sémantique** (facultatif, hors ligne) : voir le README (v0.5). Nécessaire pour comparer des descriptions en français/arabe à des intitulés anglais.
Chaque import enregistre nom de fichier, URL, date et SHA-256 (*Traçabilité des sources*).

## 4. Utilisation courante
**Classer une activité** (Classification ISIC → Individuel) : saisissez une description, choisissez la révision (Rév.5 par défaut) et la langue. Vous obtenez des candidats classés avec score, confiance (Élevée/Moyenne/Faible), justification, notes, et **Accepter / Modifier / Rejeter**. Modifier vérifie que le code existe dans la révision. Chaque décision est enregistrée dans la piste d'audit.
**Classer un fichier** (En lot) : importez un Excel/CSV, choisissez les colonnes identifiant et description, lancez, téléchargez en CSV/Excel. Les résultats restent *suggested* tant qu'ils ne sont pas revus.
**Revue** (Validation des classifications → File de revue) : filtrez par confiance, sélectionnez, acceptez ou rejetez en lot. *Valider un jeu de données* contrôle des codes existants (existence, niveau, hiérarchie, révision) et signale les descriptions vides, génériques, dupliquées ou incohérentes.
**Mapping d'une classification nationale** : import → mapping (avec table officielle en option) → revue. Les types (un-à-un, un-à-plusieurs, plusieurs-à-un, partielle, proche, aucune) sont des *propositions* ; un code national peut avoir plusieurs codes ISIC.
**Comparer les révisions** : le module propose une comparaison globale par classe, groupe, division ou section, avec filtres par type de changement et type GSIM. L’**explorateur intelligent de codes** permet de rechercher une section, division, groupe ou classe depuis Rév.4 ou Rév.5, de parcourir sa hiérarchie et d’afficher les classes correspondantes dans l’autre révision. Les relations un-à-un, scission, fusion et plusieurs-à-plusieurs sont calculées à partir des liens officiels au niveau classe. Les types et descriptions GSIM restent affichés comme métadonnées de la source UNSD. Les résultats filtrés et l’analyse d’un code peuvent être exportés en CSV ou Excel. Sans table officielle, la comparaison globale par code est limitée et le précise.
**Qualité** : les indicateurs sont calculés uniquement à partir des résultats stockés ; propositions automatiques et enregistrements validés sont séparés ; export du rapport Excel.

## 5. Lire la confiance
- **Élevée** : correspondance exacte, ou score élevé avec marge nette *et* preuve lexicale, sans alerte d'exclusion.
- **Moyenne / Faible** : plausible mais ambigu : examinez tous les candidats.
- **Non concluant** : aucun candidat n'atteint la similarité minimale. Le moteur ne force pas un code.
- Un appariement purement sémantique est plafonné à Moyenne. Une alerte d'*exclusion* signifie que les notes officielles orientent peut-être ailleurs (« voir 0114 »).

## 6. Calibrer avant de s'y fier (Paramètres → Calibration)
Importez 200 enregistrements ou plus déjà codés par des experts. L'outil donne l'exactitude Top-1/Top-3, le taux de non-concluant, l'exactitude observée par niveau de confiance, recommande des seuils pour une précision visée et les vérifie sur une moitié de contrôle. « Appliquer » enregistre `data/calibration.json`. Refaites la calibration si la configuration change (notes, couche sémantique).

## 7. Limites
Non implémentés : règles au-delà des notes d'inclusion/exclusion ; traduction des messages d'erreur techniques et des libellés de graphiques. La qualité dépend des références installées et de la qualité des descriptions. Validez sur votre propre registre avant tout usage en production.

## 8. Dépannage
*Référence non installée* → importez la structure. *Tous les codes invalides* → réimportez la structure en gardant les sections avant leurs divisions. *Français/arabe « non concluant »* → installez le modèle multilingue ou importez les intitulés dans cette langue. *Rien ne change après Accepter* → rechargez l'onglet.
