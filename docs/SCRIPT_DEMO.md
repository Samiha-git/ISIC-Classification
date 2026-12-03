# Script de démonstration — 20 minutes pour des offices nationaux de statistique (FR)

## Avant le jour J (obligatoire)
- [ ] Structures officielles **Rév.5 et Rév.4**, **notes** et **table de correspondance** importées (Données de référence). L'outil ne fournit aucune donnée officielle.
- [ ] 15–20 descriptions réelles anonymisées issues de votre registre (mélange : claires, vagues, français, arabe, une faute de frappe, une vide). Les fichiers `data/sample_*_SYNTHETIC.csv` montrent seulement le format.
- [ ] Une petite classification nationale (20–30 codes) pour l'étape de mapping.
- [ ] Si vous montrez l'arabe/le français face à des intitulés anglais : modèle multilingue installé et testé.
- [ ] Calibrez sur un jeu codé par des experts **avant** de citer une exactitude. Ne montrez jamais un chiffre non mesuré.
- [ ] Répétez hors ligne (mode avion) pour prouver le fonctionnement local. Gardez un enregistrement d'écran de secours.

## Déroulé
| Min | Écran | À dire | À faire |
|---|---|---|---|
| 0–2 | Page d'accueil | « Local d'abord : les données ne quittent jamais cet ordinateur. Tout est une suggestion tant qu'un expert n'a pas validé. » | Montrer l'indicateur hors ligne ; les sources de référence avec empreinte et date. |
| 2–6 | Classification → Individuel | « Une description, plusieurs candidats, avec une justification. » | Une activité claire (Élevée), puis une vague (Moyenne/Faible, plusieurs candidats), puis du charabia : **Non concluant — il refuse de deviner.** Accepter un candidat, Modifier un autre vers un code inexistant (refusé par le contrôle). |
| 6–9 | Individuel avec notes | « Les notes officielles d'exclusion sont utilisées. » | Un cas déclenchant l'alerte **EXCLUSION** (« voir 0114 ») ; montrer la confiance plafonnée. |
| 9–11 | En lot | « Votre fichier de registre, en une passe. » | Importer le fichier de 20 lignes, lancer, montrer la sortie à 12 colonnes, télécharger en Excel. Montrer les lignes en français/arabe (couche sémantique active/inactive). |
| 11–14 | Mapping national–ISIC | « Tout n'est pas un-à-un. » | Importer le fichier national, lancer, filtrer *One-to-many* et *Partial*. Accepter/Modifier deux lignes ; montrer la piste d'audit. |
| 14–16 | ISIC Rév.4 vs Rév.5 | « La correspondance officielle, à tous les niveaux. » | Niveau division : scissions/fusions/nouveautés ; puis niveau classe. |
| 16–18 | Validation et qualité | « Les indicateurs ne viennent que des enregistrements traités. » | Tableau de bord : propositions automatiques vs validés par un expert ; exporter le rapport. |
| 18–20 | Calibration | « On mesure avant de faire confiance. » | Montrer Top-1/Top-3, exactitude par niveau de confiance, contrôle sur échantillon de contrôle. |

## Questions probables
- **Quelle exactitude ?** « Elle dépend de votre registre. On la mesure sur des enregistrements codés par des experts et on fixe les seuils pour une précision visée. » Ne citez que des chiffres mesurés.
- **Est-ce de l'IA / des données sortent-elles ?** Appariement textuel classique plus un modèle local facultatif ; aucun service externe ; fonctionne hors ligne.
- **Est-ce officiel ?** Non. Suggestions, validation par un expert et piste d'audit ; le contenu de référence est celui de l'UNSD, importé par vous.
- **L'arabe ?** Pris en charge via le modèle multilingue facultatif ; à calibrer sur des données arabes.
- **D'autres classifications nationales ?** Toutes, par import ; le mapping est une proposition soumise aux experts.
- **Que manque-t-il ?** Les règles au-delà des notes d'inclusion/exclusion ; les libellés de graphiques et les erreurs techniques restent en anglais.

## En cas de panne
Basculer sur l'enregistrement ; dire « on teste justement les démonstrations en direct sur un poste vierge ». Ne pas improviser de résultats.
