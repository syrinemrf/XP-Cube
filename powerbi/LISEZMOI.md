# AttriCube : tableau de bord Power BI (MLOps + XP-Cube)

AttriCube réunit les deux projets dans un seul rapport Power BI :

- **MLOps** : le modèle d'attrition (v9) est servi par l'API déployée sur Cloud Run.
  À chaque actualisation, Power BI envoie les 1 470 profils à `POST /predict` et lit `GET /metadata`.
- **XP-Cube** : la somme des probabilités devient une mesure du cube ; elle est comparée aux départs observés
  dans chaque cellule avec les quatre mesures additives N, O, E, V et l'écart standardisé z.

Les données sont fictives (jeu IBM HR) : le rapport ne doit servir à aucune décision RH réelle.

| Dossier / fichier | Rôle |
|---|---|
| `AttriCube.pbip` | Fichier à ouvrir dans Power BI Desktop |
| `AttriCube.SemanticModel/` | 10 tables, 2 relations, 43 mesures DAX (table « Indicators ») |
| `AttriCube.Report/` | 5 pages, thème et logo AttriCube |
| `data/` | Fichiers CSV lus par le rapport (depuis GitHub, donc sans passerelle) |
| `logo/` | Logo en couleur et en blanc, avec et sans le nom |
| `_generateur/` | `preparer_donnees.py` (CSV), `logo.py` (logo), `generer_pbip.py` (projet Power BI), `verifier_textes.py` (contrôle des textes) |

## Pages

| Page | Question |
|---|---|
| Overview | Combien de départs le modèle attend-il, combien en observe-t-on ? |
| Live scoring | Quels employés l'API signale-t-elle, et pourquoi (SHAP) ? |
| The served model inside the cube | Les probabilités de l'API s'additionnent-elles bien dans chaque cellule ? |
| Cube audit and repair | Que laisse chaque recalibration dans les cellules (étude XP-Cube) ? |
| MLOps: the model in production | Qualité du modèle, test A/B contre le modèle précédent, dérive |

Le bandeau sous l'en-tête est vert quand les scores viennent de l'API en direct. Il passe au rouge si l'API
n'a pas répondu : le rapport affiche alors l'instantané `data/api_snapshot.csv`.

## Version mobile

Chaque page a une mise en page pour téléphone (visuels empilés sur une colonne, titres courts). Elle s'affiche
automatiquement dans l'application Power BI Mobile en mode portrait. Dans Desktop : *Affichage > Mise en page mobile*.
Un lien « Publier sur le web » ouvert dans un navigateur de téléphone montre la version bureau réduite, pas la version mobile.

`python _generateur/verifier_textes.py` mesure tous les titres, sous-titres et zones de texte (bureau et mobile) et
signale ceux qui dépasseraient de leur cadre.

## Ouvrir et actualiser (Power BI Desktop)

1. Ouvrir `AttriCube.pbip`. Si Desktop refuse le format, activer dans *Fichier > Options > Fonctionnalités en préversion*
   les formats PBIP, TMDL et PBIR, puis redémarrer.
2. Cliquer sur *Actualiser*. Pour chaque source (`raw.githubusercontent.com` et `scoring-api-…run.app`), choisir
   l'accès **Anonyme**.
3. À la question sur les niveaux de confidentialité, choisir **Public** pour les deux sources
   (ou *Options > Confidentialité > Ignorer les niveaux de confidentialité*). Sans cela, Power BI bloque
   l'envoi des profils à l'API et le bandeau reste rouge.

## Publier

1. Se connecter dans Desktop avec un **compte professionnel ou scolaire** (les adresses Gmail ou Outlook
   personnelles sont refusées par le service Power BI), puis *Publier > Mon espace de travail*.
2. Dans le service (app.powerbi.com) : *Paramètres du modèle sémantique > Informations d'identification de la source
   de données*. Pour les deux sources : authentification **Anonyme**, confidentialité **Public**, et cocher
   **Ignorer le test de connexion** pour l'API (elle n'accepte que POST sur `/predict`).
3. Activer l'*actualisation planifiée* pour que le rapport rappelle l'API tout seul.
4. Lien public : *Fichier > Incorporer un rapport > Publier sur le web*. D'après la documentation Microsoft,
   créer ce lien demande une licence Pro (un essai gratuit de 60 jours existe) et l'accord de l'administrateur.
   Sans lien public, le rapport reste visible depuis le compte qui l'a publié, ce qui suffit pour une démonstration.

## Régénérer

```
python _generateur/preparer_donnees.py     # relit les deux projets et appelle l'API (instantané de secours)
python _generateur/logo.py
python _generateur/generer_pbip.py         # réécrit AttriCube.Report et AttriCube.SemanticModel
```

Ne pas modifier à la main les fichiers générés : changer le générateur, puis relancer.
