# Données

L'écran Données gère les jeux de données du projet : un jeu par collecte (référence, mi-parcours, fin de projet, suivi), plus d'éventuels fichiers complémentaires (individus, contenants, etc.).

![Liste des jeux de données](../img/30-donnees.png)

*Figure 13. Les jeux de données du projet, avec leur collecte et leur plan d'enquête.*

Chaque carte indique la collecte, le nom, le nombre de lignes importées et après nettoyage, le nombre de colonnes et de règles, et le plan d'enquête. En haut à droite : **« Importer des données »** et, dès qu'il y a deux fichiers, **« Empiler des fichiers »** et **« Fusionner deux fichiers »**.

## Importer un fichier

![Panneau d'import](../img/35-import.png)

*Figure 14. L'import d'un fichier Kobo avec son questionnaire.*

1. **« Choisir un fichier »** : Excel (`.xlsx`, `.xlsm`, `.xls`), CSV, SPSS (`.sav`, `.zsav`) ou Stata (`.dta`).
2. **Feuille** : pour un classeur à plusieurs feuilles, l'application choisit celle qui contient les données (la plus grande) ; on peut en choisir une autre. Un aperçu des 20 premières lignes, avec toutes les colonnes, s'affiche pour vérifier que le fichier est bien lu.
3. **Nom du jeu de données** : tel qu'il apparaîtra dans l'analyse et le rapport.
4. **Collecte** : Référence, Mi-parcours, Fin de projet ou Suivi. C'est ce qui permet de comparer la référence et la fin de projet.
5. **Questionnaire** : si le classeur contient aussi le questionnaire Kobo ou ODK (feuilles `survey` et `choices` au format XLSForm), une case propose de l'utiliser. Les colonnes et les codes prennent alors leurs libellés lisibles, dans toutes les langues du questionnaire.
6. **Plan d'enquête** : voir ci-dessous.
7. **« Importer »**.

Toutes les valeurs sont gardées telles quelles, sous forme de texte. Une copie est rangée dans le fichier projet : le fichier d'origine n'est jamais modifié et n'est plus nécessaire ensuite.

Les fichiers SPSS et Stata apportent leurs propres libellés de variables et de valeurs. Les codes numériques sont écrits comme on les tape (`1` et non `1.0`).

### Plan d'enquête

| Champ | Usage |
|---|---|
| **Pondération** | La colonne des poids de sondage. Proposée automatiquement si une colonne s'appelle `weights`, `weight`, `poids`, `wt`, `survey_weight` ou `hh_weight` |
| **Strates** | Une ou plusieurs colonnes de stratification ; plusieurs colonnes sont combinées (groupe de population × région). Une colonne `strata`, `strate` ou `zone` est proposée d'office |
| **Grappes (unités primaires)** | Village, zone de dénombrement ou site, si le tirage s'est fait en grappes. Une colonne `cluster`, `psu`, `village` ou `grappe` est proposée d'office |
| **Type de pondération** | Apparaît quand une colonne de poids est choisie : voir ci-dessous |
| **Identifiant des lignes** | Une à cinq colonnes qui, ensemble, identifient une ligne de façon unique (par exemple `_uuid` dans Kobo, ou village et numéro de ménage). Sert à repérer les doublons et à apparier deux collectes |

Sans pondération ni strates ni grappes, l'échantillon est traité comme **aléatoire simple**. Le plan choisi est utilisé par tous les calculs : estimations, comparaisons, tests.

**Type de pondération.** La colonne de poids peut se lire de trois façons :

| Type | Quand le choisir | Effet |
|---|---|---|
| **Sondage** (par défaut) | Poids de tirage ou d'extrapolation | Plan d'enquête complet, avec strates et grappes |
| **Fréquence** | Chaque ligne représente plusieurs observations identiques | Les lignes sont répétées autant de fois que leur poids (arrondi), jusqu'à 2 000 000 de lignes |
| **Normalisé** | Poids mis à l'échelle pour valoir 1 en moyenne | Même calcul que le sondage ; le rapport précise qu'un effectif pondéré n'est pas un nombre d'unités dans la population |

Le type choisi est rappelé dans la section méthode du rapport.

> **Attention aux poids normalisés.** Certains poids sont mis à l'échelle pour que leur moyenne vaille 1. Ils corrigent correctement les pourcentages et les moyennes, mais un **effectif** pondéré n'est alors pas un nombre de ménages dans la population. L'application le signale dans l'onglet Qualité, et avertit si l'on compare des effectifs entre deux enquêtes dont les poids ne sont pas à la même échelle.

## Le détail d'un jeu de données

Un clic sur une carte ouvre le détail. En haut : la collecte, le nom, le fichier source, les nombres de lignes et de colonnes, le plan d'enquête, l'origine des libellés. Les boutons :

| Bouton | Action |
|---|---|
| **Paramètres** | Modifier le nom, la collecte, le plan d'enquête et l'identifiant |
| **Exporter les données nettoyées** | Enregistre un CSV (UTF-8, lisible par Excel) des données après nettoyage, pour R, Stata ou Excel |
| **Exporter en R** | Enregistre le journal de nettoyage sous forme de script R, avec les données brutes à côté (voir plus bas). Visible dès que le journal contient une règle |
| **Corbeille** | Supprime le jeu de données et son journal (refusé si un fichier fusionné ou empilé l'utilise) |
| **Ajouter un questionnaire XLSForm** | Lit les libellés depuis un questionnaire fourni à part |

Quatre onglets organisent le travail.

### Onglet Nettoyage : le journal

![Journal de nettoyage](../img/31-journal-nettoyage.png)

*Figure 15. Le journal de nettoyage : règles appliquées dans l'ordre, avec leur effet.*

Le nettoyage ne modifie jamais les données importées. Chaque correction est une **règle**, appliquée dans l'ordre à une copie. Chaque ligne du journal montre la règle en clair, sa justification et son **effet** (« 3 935 lignes retirées », « 114 valeurs modifiées »). Au survol : activer ou désactiver la règle, la monter ou la descendre, la supprimer. Le journal complet figure en annexe du rapport Word.

**« Ajouter une règle »** ouvre le panneau suivant :

![Ajout d'une règle](../img/32-regle-nettoyage.png)

*Figure 16. Une règle de recodage : la valeur « ne sait pas » devient manquante.*

Les types de règle sont rangés en trois groupes.

**Corriger**

| Type de règle | Effet | Exemple d'usage |
|---|---|---|
| **Recoder des valeurs** | Remplace une ou plusieurs valeurs par une autre, ou par « valeur manquante » | « do_not_know » devient manquant |
| **Exclure des lignes** | Retire les lignes où une colonne prend certaines valeurs (y compris « manquant ») | Retirer les ménages hors du champ de l'enquête |
| **Valeurs hors limites** | Met en manquant les nombres hors d'un intervalle ; les valeurs observées sont rappelées | Âge hors de [0 ; 110] |
| **Doublons** | Garde la première ligne de chaque groupe de lignes identiques sur les colonnes choisies | Doublons d'identifiant |
| **Nettoyer du texte** | Retire les espaces en début et en fin, réduit les espaces multiples, retire les accents, change la casse | « Lomé », « LOME » et « lome » deviennent identiques avant un recodage |

**Créer une variable**

| Type de règle | Effet | Exemple d'usage |
|---|---|---|
| **Calculer une variable** | Nouvelle colonne : somme, moyenne, minimum ou maximum de plusieurs colonnes, différence ou rapport de deux colonnes, ou nombre de colonnes qui prennent certaines valeurs | Taille du ménage = adultes + enfants ; nombre de pratiques d'hygiène déclarées « oui » |
| **Regrouper en classes** | Nouvelle colonne qui range un nombre dans des classes nommées | Groupes d'âge : moins de 18 ans, 18 à 59 ans, 60 ans et plus |
| **Dates et durées** | Nouvelle colonne : durée en minutes entre deux dates, âge en années révolues à une date, année ou mois d'une date | Durée de l'entretien à partir de `start` et `end` d'un formulaire Kobo |

**Contrôler**

| Type de règle | Effet | Exemple d'usage |
|---|---|---|
| **Contrôle de cohérence** | Repère les lignes qui remplissent des conditions incohérentes, puis les signale dans une nouvelle colonne (1 ou 0), les exclut, ou vide une colonne pour ces lignes | Plus d'enfants que de membres du ménage ; entretien de moins de 15 minutes |
| **Remplacer sous condition** | Donne une valeur (ou « manquant ») à une colonne existante ou nouvelle, là où des conditions sont remplies | Mettre « 0 » au nombre de repas manqués quand la question filtre a reçu « non » |

**Libre**

| Type de règle | Effet | Exemple d'usage |
|---|---|---|
| **Formule** | Crée une colonne, ou remplace une colonne existante, à partir d'une formule | `si(age >= 18 et sexe = "F"; 1; 0)` |
| **Filtrer les lignes** | Garde, ou retire, les lignes où une condition écrite en formule est vraie | Garder `non_manquant(consentement) et consentement = "yes"` |
| **Script R** | Pour les utilisateurs avancés : du code R reçoit la table et la modifie | Une imputation ou un recodage complexe déjà écrit en R |

Pour chaque règle, on choisit la colonne, on coche les valeurs concernées (avec leur nombre d'occurrences) ou on remplit le formulaire du type choisi, et on écrit une **justification**, reprise dans le rapport.

#### Variables créées

Les règles des groupes « Créer une variable » et « Contrôler » peuvent ajouter une colonne. Son nom s'écrit en lettres sans accent, chiffres, `_` et point, commence par une lettre, et ne doit pas déjà exister. La nouvelle colonne apparaît ensuite **dans toutes les listes de colonnes** : les règles suivantes du journal, les fiches des indicateurs, la désagrégation, les clés de fusion et le plan d'enquête. Une variable calculée peut donc servir d'indicateur, de groupe de désagrégation ou de pondération. Dans l'onglet Colonnes, elle porte la mention « créée ».

Une règle s'applique après celles qui la précèdent dans le journal. Une règle qui utilise une colonne créée plus bas attend : elle n'a pas d'effet tant que l'ordre n'est pas corrigé.

**Exemple : repérer les entretiens trop courts.** Dans l'enquête WASH du Bangladesh, une première règle « Dates et durées » calcule la durée de chaque entretien à partir des colonnes `start` et `end` du formulaire Kobo, proposées d'office quand elles existent. Les dates Kobo (avec fuseau horaire), AAAA-MM-JJ, JJ/MM/AAAA et les numéros de date d'Excel sont reconnus.

![Règle de durée](../img/41-regle-duree.png)

*Figure 17. La durée de l'entretien calculée à partir des colonnes start et end.*

Une seconde règle, de type « Contrôle de cohérence », signale les entretiens de moins de 15 minutes dans une colonne `entretien_court` :

![Contrôle de cohérence](../img/42-controle-coherence.png)

*Figure 18. Un contrôle de cohérence sur la colonne créée par la règle précédente.*

Les conditions se combinent : **« Toutes les conditions »** (et) ou **« Au moins une condition »** (ou), jusqu'à six. Les opérateurs sont : est égal à, est différent de, est parmi, n'est pas parmi (valeurs séparées par des virgules), est inférieur, inférieur ou égal, supérieur, supérieur ou égal à (pour les nombres), est manquant, est renseigné.

![Journal avec des règles avancées](../img/43-journal-avance.png)

*Figure 19. Le journal : 1 366 entretiens sur 3 576 durent moins de 15 minutes.*

Le journal montre l'effet de chaque règle : le nombre de valeurs calculées, de lignes concernées par un contrôle, de valeurs modifiées ou de lignes retirées. Signaler plutôt qu'exclure laisse la décision à l'équipe : la colonne `entretien_court` peut servir de désagrégation pour voir si les entretiens courts donnent des résultats différents, avant de décider de les exclure.

#### Écrire une formule

Les règles des groupes précédents couvrent les cas courants sans rien écrire. Quand il faut aller plus loin, la règle **Formule** crée ou remplace une colonne à partir d'une expression, comme dans Excel ou dans JASP, et la règle **Filtrer les lignes** garde ou retire les lignes selon une condition.

![Éditeur de formules](../img/45-formule.png)

*Figure 20. Une formule : le résultat est montré sur les premières lignes au fur et à mesure de la saisie.*

L'éditeur aide à écrire sans connaître la syntaxe par cœur :

- les **opérateurs** et les mots `et`, `ou`, `non`, `manquant` s'insèrent d'un clic ;
- la liste **Colonnes** insère un nom de colonne, entre crochets quand il contient des espaces ou des `/` (`[groupe/age]`, fréquent dans les exports Kobo) ;
- la liste **Fonctions** insère une fonction, avec une phrase qui dit ce qu'elle fait ;
- sous la formule, l'application montre aussitôt ce qu'elle donne sur les premières lignes : les valeurs lues et le résultat, le type du résultat, le nombre de manquants et de valeurs différentes. Pour un filtre, elle donne le nombre de lignes qui remplissent la condition.

Les formules s'écrivent en français ou en anglais (`si` ou `if`, `et` ou `and`). Les arguments sont séparés par `;` (ou `,`), les textes s'écrivent entre guillemets.

| Pour | Écrire | Exemple |
|---|---|---|
| Calculer | `+ - * / ^` | `depenses / taille_menage` |
| Comparer | `= <> < <= > >=` | `age >= 18` |
| Combiner des conditions | `et`, `ou`, `non` | `age >= 18 et sexe = "F"` |
| Choisir une valeur | `si(condition; si vrai; si faux)` | `si(revenu < 1000; "pauvre"; "non pauvre")` |
| Tester un manquant | `est_manquant(x)`, `x = manquant` | `si(est_manquant(revenu); 0; revenu)` |
| Tester une liste de valeurs | `dans(x; "a"; "b")` | `dans(statut; "refugie"; "deplace")` |
| Calculer sur une ligne | `somme`, `moyenne`, `min`, `max`, `compter` | `compter("yes"; savon; eau; latrine)` |
| Calculer sur une colonne | `moyenne_colonne`, `ecart_type_colonne` | `(age - moyenne_colonne(age)) / ecart_type_colonne(age)` |
| Travailler le texte | `minuscule`, `majuscule`, `nettoyer`, `contient`, `extraire`, `remplacer`, `&` | `nettoyer(village) & " - " & district` |
| Travailler les dates | `date`, `annee`, `mois`, `jours_entre`, `minutes_entre`, `age` | `minutes_entre(date(start); date(end))` |

Deux règles évitent les surprises. Un calcul avec une valeur manquante donne une valeur manquante, comme dans R. Une condition sur une valeur manquante n'est pas vraie : la ligne n'est ni gardée par un filtre « garder », ni retirée par un filtre « retirer ». Une condition enregistrée comme colonne vaut 1, 0, ou manquant.

![Erreur dans une formule](../img/46-formule-erreur.png)

*Figure 21. Une colonne mal orthographiée : l'erreur est signalée à sa place, avec la bonne colonne proposée.*

Une erreur est signalée en clair, à l'endroit où elle se trouve : parenthèse ou guillemet manquant, colonne ou fonction inconnue (avec le nom le plus proche), texte utilisé dans un calcul. La règle ne peut pas être enregistrée tant que la formule n'est pas correcte.

La formule n'est jamais exécutée comme un programme : l'application la lit avec son propre analyseur, qui ne connaît que les opérateurs et les fonctions ci-dessus. Une formule ouverte dans le projet d'un collègue ne peut donc rien faire d'autre que calculer une colonne. Les règles Formule et Filtre se modifient depuis le journal (icône crayon).

#### Script R

Pour les utilisateurs qui connaissent R, la règle **Script R** reçoit la table nettoyée jusqu'à cette étape dans `data`, avec les nombres déjà convertis, et doit y laisser le résultat :

```r
data$imc <- data$poids / (data$taille / 100)^2
data <- subset(data, !is.na(imc))
```

Le script peut ajouter, modifier ou retirer des colonnes et des lignes. Le journal indique ce qu'il a changé (colonnes ajoutées, lignes retirées) et garde sa sortie (ce que `print` affiche), visible sous « Voir le code ». Une erreur de R est affichée dans le journal ; la table reste alors celle de l'étape précédente. Les valeurs que le script n'a pas changées gardent leur écriture d'origine (un code `01` reste `01`).

Chaque ligne garde son numéro dans le fichier, dans la colonne `.sme_row`. Il faut la conserver si le script trie ou retire des lignes : les cellules corrigées à la main dans l'onglet Tableau retrouvent ainsi leur ligne.

Le script tourne dans un processus R séparé, sur l'ordinateur, avec les packages de R intégré (`survey`, `jsonlite`, `nanoarrow`) et ceux de la bibliothèque R personnelle s'il y en a une.

#### Code R reçu d'une autre personne

Un script R peut agir sur l'ordinateur comme n'importe quel programme. Un script ne tourne donc que si son texte exact a été écrit ou accepté **sur cet ordinateur**. Quand un projet reçu d'un collègue contient du code R qui n'a pas encore été accepté, l'application l'affiche en entier à l'ouverture et demande :

![Faire confiance au code R](../img/47-confiance.png)

*Figure 22. Le code R d'un projet reçu, montré avant toute exécution.*

- **« Faire confiance et exécuter »** : les scripts tournent, maintenant et aux prochaines ouvertures.
- **« Laisser en pause »** : les étapes Script R ne s'appliquent pas (le journal indique « En pause ») ; le reste du nettoyage et du projet fonctionne. Les règles qui utilisent une colonne créée par le script attendent.

La liste des scripts acceptés est gardée dans le dossier de l'utilisateur, jamais dans le fichier projet : un projet ne peut pas se déclarer lui-même digne de confiance. Si le script est modifié, il faut l'accepter à nouveau.

#### Exporter le journal en script R

**« Exporter en R »** enregistre deux fichiers côte à côte : le script (`Nettoyage-<nom>.R`) et les données brutes (`Nettoyage-<nom>_brut.csv`, toutes les colonnes en texte). Le script n'utilise que R de base, sans package à installer. Il lit les données brutes, applique les codes de valeur manquante puis chaque règle active dans l'ordre, avec la justification en commentaire. Les formules y sont traduites en R, les cellules corrigées à la main et les scripts R y figurent tels quels. Il produit la même table que l'application : un statisticien, un auditeur ou un bailleur peut refaire tout le nettoyage sans SuiviEvalLab, ou le poursuivre dans R.

### Onglet Qualité : le diagnostic

![Diagnostic qualité](../img/36-qualite-kobo.png)

*Figure 23. Diagnostic de l'enquête WASH du Bangladesh : doublons, réponse hors questionnaire, valeurs extrêmes.*

L'application examine les données **après nettoyage** et liste les problèmes. Rien n'est modifié sans l'accord de l'utilisateur : chaque problème qui a une correction évidente propose un bouton qui crée la règle correspondante dans le journal.

| Problème signalé | Correction proposée |
|---|---|
| Identifiant en double | Garder la première ligne |
| Lignes identiques (sans identifiant) | Retirer les doublons |
| Pondération manquante, nulle ou négative | Exclure ces lignes |
| Réponses absentes de la liste du questionnaire | Mettre en manquant |
| Texte dans une colonne de nombres | Mettre en manquant |
| Valeurs très éloignées des autres | Mettre en manquant (au-delà d'une limite proposée) |

Les **valeurs extrêmes** sont repérées au-delà de trois écarts interquartiles, sur une échelle logarithmique pour les montants très étalés (dépenses, revenus). Elles ne sont signalées que si elles sont rares (au plus 2 % des valeurs) ; au-delà, c'est la forme de la distribution, pas une erreur. Une valeur extrême n'est pas forcément fausse : un ménage de 26 personnes existe. C'est à l'utilisateur de décider.

En bas, une ligne repliée regroupe les **remarques**, souvent normales : colonnes vides, colonnes à valeur unique, questions filtrées avec beaucoup de manquants, poids normalisés.

### Onglet Tableau

![Tableau des données](../img/37-tableau.png)

*Figure 24. Le tableau des données nettoyées : une cellule corrigée à la main, un filtre et un tri.*

L'onglet affiche les données par pages de 100 lignes. La colonne **#** donne le numéro de chaque ligne dans le fichier importé ; il ne change pas quand des lignes sont retirées ou triées.

- **Corriger une cellule** : double-cliquez dessus, tapez la valeur, puis Entrée (Échap annule). Une cellule vidée devient manquante. La correction n'est pas faite dans les données importées : elle est ajoutée au **journal de nettoyage**, dans une étape « Cellules corrigées à la main » qui garde, pour chaque cellule, la ligne, la colonne, l'ancienne et la nouvelle valeur. Les corrections faites à la suite s'ajoutent à la même étape. Les cellules corrigées sont surlignées.
- **Trier** : un clic sur le titre d'une colonne trie par ordre croissant, un deuxième par ordre décroissant, un troisième revient à l'ordre du fichier. Les colonnes de nombres sont triées comme des nombres.
- **Filtrer** : écrivez une condition, par exemple `age > 60 et sexe = "F"`, puis « Filtrer ». Le filtre ne sert qu'à l'affichage et ne retire rien ; pour retirer des lignes, ajoutez une règle « Filtrer les lignes » au journal.
- **Données brutes** affiche le fichier tel qu'il a été importé, en lecture seule. **Afficher les libellés** remplace les codes par leurs libellés.

### Onglet Colonnes et libellés

![Colonnes](../img/38-colonnes.png)

*Figure 25. La liste des colonnes, avec type, manquants et libellés.*

Pour chaque colonne : son libellé, son type (nombre ou texte), la part de manquants, le nombre de valeurs distinctes et, pour les nombres, le minimum et le maximum. Les colonnes créées par le journal suivent les colonnes importées, avec la mention « créée ». Un champ de recherche filtre les colonnes.

Un clic sur **« Ajouter »** ou sur un libellé ouvre la saisie des libellés :

![Saisie des libellés](../img/39-libelles.png)

*Figure 26. Libellés d'une colonne et de ses valeurs.*

On y saisit le libellé de la colonne et ceux de chaque valeur (jusqu'à 40 valeurs). Les libellés sont enregistrés dans la langue de l'interface. Ils servent à l'affichage, dans l'analyse et dans le rapport ; **les calculs utilisent toujours les codes**.

## Fusionner deux fichiers

Les exports Kobo séparent souvent les données en plusieurs feuilles : une ligne par ménage d'un côté, une ligne par membre du ménage (ou par contenant d'eau, par enfant) de l'autre. La fusion rattache à chaque ligne du fichier principal la ligne correspondante de l'autre fichier.

![Fusion de deux fichiers](../img/40-fusion.png)

*Figure 27. Chaque contenant d'eau rattaché à son ménage.*

1. **Fichier principal** : celui qui donne une ligne par ligne du résultat (les individus, les contenants).
2. **Fichier à rattacher** : celui où chaque ligne du fichier principal trouve au plus une ligne (le ménage).
3. **Clés** : la colonne qui relie les deux. Pour un export Kobo, `_parent_index` et `_index` sont proposées automatiquement.
4. **Lignes sans correspondance** : les garder (avec des colonnes vides) ou les retirer.
5. Le **contrôle** s'affiche avant toute création : combien de lignes trouvent leur correspondance, combien n'en trouvent pas, combien de colonnes sont ajoutées, lesquelles sont renommées parce qu'elles existent déjà (suffixe `_2`).
6. **« Créer le fichier fusionné »**.

Le fichier fusionné ne contient pas de copie des données : il est **recalculé à partir des deux fichiers nettoyés**. Une correction faite dans le fichier des ménages se retrouve donc dans le fichier fusionné. Il a son propre journal de nettoyage. S'il n'a pas de pondération, il reprend le plan d'enquête du fichier des ménages.

Si la clé se répète dans le fichier à rattacher, la fusion est **refusée** : elle dupliquerait des lignes sans prévenir. C'est le cas de l'enquête de suivi WASH du Bangladesh, où deux versions du questionnaire ont été mises bout à bout et où les numéros de ménage recommencent à 1.

## Empiler des fichiers

Quand une même enquête arrive en plusieurs fichiers de même structure (un par région, par mois ou par équipe d'enquêteurs), **« Empiler des fichiers »** les met les uns sous les autres dans un seul jeu de données.

![Empilement de fichiers](../img/44-empiler.png)

*Figure 28. Empiler deux fichiers : le contrôle indique les colonnes absentes de l'un ou de l'autre.*

1. Cochez au moins deux **fichiers à empiler**. Le nombre de lignes après nettoyage de chacun est rappelé.
2. Le **contrôle** s'affiche aussitôt : nombre total de lignes et de colonnes et, pour chaque fichier, les colonnes qu'il n'a pas. Les colonnes sont associées **par leur nom** ; une colonne absente d'un fichier reste vide pour ses lignes. Une liste de colonnes manquantes inattendue signale souvent une question renommée entre deux versions du questionnaire.
3. Donnez un nom et choisissez la collecte, puis **« Créer le fichier empilé »**.

Le fichier empilé commence par une colonne `source_file`, qui indique le fichier d'origine de chaque ligne et peut servir de désagrégation. Comme un fichier fusionné, il ne contient pas de copie des données : il est **recalculé à partir des fichiers nettoyés**, et a son propre journal. Il reprend le plan d'enquête du premier fichier coché.
