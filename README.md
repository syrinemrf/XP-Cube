# XP-Cube : ML et cubes OLAP pour l'analyse prédictive

Mini-projet SSAS, sujet 1. Auteurs : Syrine Maaref et Mohamed Aziz Kouch, ITBS Nabeul.

On intègre un modèle d'attrition des employés dans un cube SSAS Multidimensionnel. On pose ensuite la question de recherche suivante : **une fois additionnées le long des hiérarchies du cube, les probabilités individuelles donnent-elles le bon nombre de départs dans chaque cellule ?**

## Contenu

| Dossier | Contenu |
|---|---|
| `scripts/` | Entrepôt SQL Server (schéma, chargement, vérifications), requêtes MDX, chargement des scores, bancs d'essai (SQL contre MDX, temps de traitement du cube), audit par cellule (scripts 15 à 18), étude d'échelle (19 et 20), scores MLOps dans le cube (21), groupe de mesures d'audit dans le cube et contrôle MDX contre Python (22 à 24) |
| `SSAS/` | Projet SSAS Multidimensionnel (Visual Studio / SSDT) et définition XMLA complète du cube déployé (`XP_Cube_SSAS_deploye.xmla`) |
| `data/` | Jeu IBM HR Analytics, scores et résultats de la première étude |
| `mlops/` | Lien avec le projet MLOps (modèle champion, API de scoring) |
| `compte_rendu_xpcube.tex`, `.pdf` | Compte rendu de la première étude (7 décembre 2026) |
| `requirements.txt` | Versions Python utilisées |
| `etude2/` | Étude de recherche : protocole fixé à l'avance, code, résultats, article |

## Reproduire de bout en bout

1. **Entrepôt** (SQL Server) : exécuter `scripts/01_schema.sql`, `02_import_ibm.py`, `03_remplir_dw.sql`, `04_verifications.sql`, `06_*` (dimension Jeu), `07_tables_prediction.sql`, puis `21_cube_scores_mlops_70_30.sql` (scores du pipeline MLOps).
2. **Cube** : ouvrir `SSAS/XP_Cube_SSAS/XP_Cube_SSAS.sln` dans Visual Studio (SSDT), déployer et traiter. Autre voie : exécuter `SSAS/XP_Cube_SSAS_deploye.xmla` dans SSMS, puis traiter la base.
3. **Étude 2** : `pip install -r requirements.txt`, puis les commandes de la section suivante.
4. **Audit dans le cube** : `python scripts/17_exporter_scores_etude2.py etude2/out/run`, `scripts/15_audit_cellules_dw.sql`, puis `scripts/22_ajouter_audit_cube.ps1` (ajoute au cube déployé le groupe de mesures « v Fact Audit » et les dimensions Politique et Pli ; le script est rejouable et ne modifie pas l'entrepôt). Les requêtes sont dans `scripts/18_requetes_audit.mdx`, leurs résultats dans `data/resultats_requetes_audit_mdx.txt`.
5. **Contrôle** : `scripts/23_exporter_audit_mdx.ps1` puis `python scripts/24_comparer_mdx_python.py etude2/out/run`. Résultat enregistré dans `data/audit_mdx_vs_python.csv` : sur 1 192 cellules (7 niveaux, 8 politiques, 5 plis), N et O sont identiques, et E, V et z diffèrent d'au plus 1,2 × 10⁻⁷ (arrondi des scores chargés).

Remarque sur le projet SSDT : le projet contient les deux groupes de mesures d'origine ; le groupe d'audit est ajouté par le script 22 après le déploiement. Le fichier `Dim Jeu 1.dim` est celui que le projet utilise ; `Dim Jeu.dim` est une copie non référencée.

## Étude 2 : audit et réparation de la calibration par cellule

- `etude2/PROTOCOLE.md` : le protocole, les hypothèses H1 à H5 et les tests, écrits avant les calculs de confirmation. Il n'a pas été déposé dans un registre externe : l'article parle donc d'hypothèses « fixées à l'avance » et non « préenregistrées ». Une section datée du 25/12/2026 liste les écarts et les compléments ajoutés après les résultats.
- `etude2/etude.py` : validation croisée imbriquée (5 plis, répétée), trois algorithmes (LR-lin, LR-cat, GBM) et des recalibrateurs (Platt, isotonique, CMC, MCB). Cinq jeux de données réels ou publics et des mondes semi-synthétiques (W-lin, W-cat, W-int, W-gbm, W-gbm-oof).
- `etude2/analyse.py` : tests des hypothèses, par bootstrap apparié et tests t appariés, avec correction de Holm. L'audit est calculé de trois façons : *groupé* (celle du protocole, biaisée), *par pli* (version principale) et *par pli sur des cellules communes* à toutes les méthodes (analyse de sensibilité).
- `etude2/tables.py` : tableaux LaTeX, données des figures et nombres cités dans le texte (`article/gen/nums.tex`).
- `etude2/test_etude.py` : 11 tests unitaires (roll-up exact, conditions de CMC, biais de l'audit groupé, cellules communes, etc.).
- `etude2/poster/` : poster A0 de l'article (`poster.pdf`, source `poster.tex` ; les figures viennent de `etude2/article/figures/` et de `make_poster_figures.py`).
- `etude2/article/` : article sur deux colonnes, mise en page « research article » définie dans `xpstyle.sty`, avec les QR codes du dépôt et du tableau de bord Power BI (à compiler avec XeLaTeX, le fichier `latexmkrc` le règle pour latexmk et Overleaf ; sources, `main.pdf`, figures générées par `tools/make_figures.py` et `tools/xpdiag.py`) et matériel supplémentaire (`supplement.pdf`).
- `powerbi/` : tableau de bord Power BI **AttriCube**, qui appelle l'API déployée du projet MLOps et audite ses scores comme une mesure du cube (voir `powerbi/LISEZMOI.md`).
- `etude2/out/run/` : sorties de la première exécution et scores hors échantillon. `etude2/out/run2/` : seconde exécution (mêmes graines, mesures supplémentaires, jeux Credit et Adult) et analyse finale dans `out/run2/analyse/` (2 000 tirages de bootstrap). `out/run/analyse/` garde l'analyse de la première version de l'article.
- `etude2/litterature.md` et `etude2/refs_guide.md` : état de l'art et vérification des références ; `etude2/crossref/` : notices Crossref des références.

### Reproduire

```bash
pip install -r requirements.txt
cd etude2
python -m pytest -q test_etude.py
python fetch_openml.py        # télécharge Adult et Credit (OpenML), contrôle SHA-256
python vague2.py 3            # exécute les lots de jobs2.txt pas encore faits, 3 à la fois (environ 9 h de calcul)
python analyse.py out/run 2000 ibm,comma,saudi,credit,adult
python tables.py out/run
cd article && tectonic main.tex && tectonic supplement.tex
```

Les empreintes SHA-256 des jeux de données sont vérifiées au chargement.

### Principaux résultats

- **Les métriques globales cachent de grosses erreurs par cellule.** Sur HR_comma_sep, LR-lin a un ECE de 0,038. Pourtant, ses effectifs attendus sont faux de 7,5 points en moyenne sur les membres du cube, avec une dispersion φ = 22.
- **Même constat sur deux grands jeux réels (exploratoire).** Sur Credit (29 965 lignes) et Adult (48 790 lignes), LR-lin a une dispersion φ de 13,3 et 6,4 ; Platt la laisse à 13,3 et 6,4, alors que CMC la ramène à 1,0 et 1,3.
- **Une recalibration globale ne répare rien.** Platt et isotonique laissent ces écarts presque inchangés (φ = 22 et 20 sur HR_comma_sep).
- **CMC répare l'essentiel.** CMC est un décalage log-cote régularisé par membre du cube, utilisé ici comme méthode de référence simple : il divise l'erreur par cinq et rejoint presque un modèle réentraîné. MCB répare aussi les croisements, mais seulement quand les cellules sont assez grandes. Un modèle déjà bien spécifié (GBM) n'a rien à réparer.
- **L'audit groupé est biaisé.** Additionner les scores hors échantillon des différents plis annule mécaniquement l'écart sur les cellules que le modèle a apprises. La proposition 3 de l'article le démontre, et la solution est d'auditer pli par pli. Le cube le montre aussi : sur le niveau hiérarchique, φ de LR-cat vaut 0,09 en groupé et 1,11 pli par pli (requêtes 3 et 6 du script 18).
- **8 hypothèses fixées à l'avance sur 10 sont confirmées.** H2 échoue sur HR_comma_sep (+12 %, pour une marge de 10 %) et H3 échoue sur IBM HR, où les cellules sont trop petites. Les verdicts sont les mêmes quand toutes les méthodes sont auditées sur les mêmes cellules (analyse de sensibilité), et relancer les simulations donne des résultats identiques (écart maximal 0 sur 6 960 lignes).
- **Jeu réel saoudien (exploratoire).** Les modèles y sont déjà presque calibrés par cellule (φ entre 1,1 et 1,3) et les réparations changent peu.

### Limites

Le protocole n'est pas enregistré auprès d'un tiers. Les hypothèses de confirmation portent sur des données fictives (IBM HR) ou simulées (HR_comma_sep) ; les résultats sur données réelles sont exploratoires et Credit et Adult ne sont pas des données RH. CMC n'a pas été comparé à un modèle multiniveau ni à un algorithme récent de multicalibration. Les cubes n'ont ni hiérarchie à plusieurs niveaux ni dimension temporelle. Le cube SSAS est un prototype sur 1 470 employés.

## Cube SSAS

- **Scores du projet MLOps.** Le cube utilise les scores du pipeline MLOps (dépôt `syrinemrf/mlops-cours-2026`, commit 8eaeec6 du 24/12/2026), réentraîné sur la partition d'apprentissage du cube (découpage 70/30). Le script `scripts/21_cube_scores_mlops_70_30.sql` les charge. Il sauvegarde d'abord les anciennes tables (`Sauv_*`) et contient le retour arrière en commentaire. Une requête MDX retrouve exactement les totaux de SQL.
- **Exactitude de l'audit.** Calculés en SQL dans l'entrepôt, N, O, E, V et z sont égaux aux valeurs de Python à 1e-8 près (script 15). Calculés par le cube en MDX, ils le sont à 1,2e-7 près sur 1 192 cellules (scripts 22 à 24).
- **SQL contre MDX sur les opérations OLAP.** `scripts/22_benchmark_olap_sql_vs_mdx.ps1` pose les 13 mêmes opérations (roll-up, drill-down, slice, dice, croisement, pivot, classement, mesure calculée ; texte dans `scripts/22_requetes_olap.json`) à trois moteurs : SQL sur les tables en lignes, SQL avec l'index columnstore de `scripts/22a_index_columnstore.sql`, MDX sur le cube. Les trois moteurs doivent d'abord renvoyer les mêmes nombres (`data/benchmark_olap/verification_x*.csv`, 39 sur 39). Chaque requête passe 300 fois à chaud, dans des blocs d'ordre aléatoire, et 10 fois à froid, aux tailles 1 470, 14 700 et 147 000 lignes de faits : 36 270 exécutions chronométrées (`data/benchmark_olap/brut_x*.csv`). `etude2/article/tools/make_olap.py` en tire les médianes, les rapports avec intervalle bootstrap et les tests de rang corrigés (Holm). Médiane des 13 opérations à 147 000 lignes : 136 ms en SQL, 28,9 ms avec columnstore, 5,3 ms en MDX ; à 1 470 lignes les trois moteurs répondent en 4 à 7 ms. La taille de 1,47 million de lignes n'a pas pu être mesurée de façon fiable (mémoire libre insuffisante sur le portable pendant l'essai) ; pour la refaire : `-Echelles 1000 -ChaudGrand 100`, puis relancer `make_olap.py`. L'ancien essai à 30 répétitions (`scripts/12_benchmark_sql_vs_mdx.ps1`, `data/benchmark_resultats.csv`) est conservé.
- **Passage à l'échelle.** `scripts/19_echelle_dw.sql` et `scripts/20_cloner_cube_echelle.ps1` créent des copies de l'entrepôt et du cube où chaque employé est répliqué 10, 100 ou 1 000 fois, jusqu'à 1,47 million de lignes de faits. `scripts/16_benchmark_traitement_cube.ps1` mesure les temps de traitement, enregistrés dans `data/benchmark_traitement_x*.csv` (médianes en ms) :

| Lignes | Base complète | Groupe descriptif | Groupe prédictif | Rafraîchissement des scores |
|---|---|---|---|---|
| 1 470 | 1 252 | 251 | 233 | 115 |
| 14 700 | 1 266 | 273 | 271 | 144 |
| 147 000 | 1 606 | 612 | 626 | 499 |
| 1 470 000 | 6 128 | 3 712 | 4 425 | 4 019 |

## Données

- **IBM HR Analytics Employee Attrition** : données fictives créées par IBM, diffusées sur Kaggle.
- **HR_comma_sep** : jeu Kaggle `giripujar/hr-analytics`, sous licence CC0, avec des données simulées. Les doublons exacts sont retirés avant tout découpage.
- **Default of Credit Card Clients** (Taïwan, 30 000 clients, OpenML 42477) et **Adult** (recensement américain de 1994, OpenML 1590) : données réelles publiques, téléchargées par `etude2/fetch_openml.py` et non versionnées.
- **Saudi Employee Attrition** : vraie enquête menée auprès de 1 191 employés en Arabie saoudite, diffusée sur Mendeley Data (DOI 10.17632/6z2hty8php.1, licence CC BY 4.0). Le fichier `etude2/data/saudi.csv` en est une version nettoyée (espaces et casse normalisés), produite par `etude2/prepare_saudi.py` à partir du fichier « Original Dataset of Employee Attrition.xlsx ». Les données sont anonymes.

IBM HR et HR_comma_sep sont fictifs ou simulés ; les trois autres jeux sont réels et anonymes.
