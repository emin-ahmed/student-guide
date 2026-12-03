# Notes de recherche — Ministère (MESRS) et procédures nationales

Statut : **brouillon**. Recherche du 2026-12-03.

## Sites du ministère

| Site | État | Contenu utile |
|---|---|---|
| https://www.mesrs.gov.mr/fr | OK | annonces (surtout bourses à l'étranger), liste des établissements publics (17) et privés (10), organigramme ; contact +222 45 25 12 34, contact@mesrs.gov.mr (pied de page) |
| https://www.mesrs.gov.mr/fr/etablissement/{7,11,16} | **erreur 500** (4 essais) | fiches UN, ESP, SupNum non lisibles |
| https://www.mesrs.gov.mr/fr/textes-juridiques | OK mais **contenu factice** | références du type « Loi 2023-001 », « Arrêté 2023-321 » ; tous les PDF liés renvoient 404 — ne pas utiliser |
| https://etudiants-mesrs.app/ | application JavaScript (« Plateforme MESRS ») | vœux d'orientation, résultats d'orientation, bourses, réclamations ; page publique « Données d'orientation » (voir ci-dessous) |

Direction compétente (page https://www.mesrs.gov.mr/fr/directions) : « Direction de l'Orientation, des Bourses et de la Coopération Internationale » — « Service de l'Orientation et des Bourses ». Adresse électronique trouvée dans l'application : orientation@mesrs.gov.mr (texte statique du fichier JS public de etudiants-mesrs.app — **à confirmer** avant usage).

## Plateforme d'orientation etudiants-mesrs.app — le point le plus important

- Lancée le 08/08/2025 (Madar FR, https://fr.madar.mr/actualites/le-ministere-de-lenseignement-superieur-lance-une-plateforme-pour-guider-les-etudiants-du-baccalaureat-et-de-la-licence/).
- 2026 : vœux du vendredi soir jusqu'au dimanche 16 août 2026 au soir ; réouverture pour la session complémentaire (Madar AR, https://madar.mr/mauritanie/وزارة-التعليم-العالي-تفتح-منصة-توجيه-ا/).
- Résultats 1re session 2026 : 160 choix (131 formations nationales, 29 à l'étranger) ; orientation selon le système « جدارة » (Jadara) ; **la plateforme montre, pour chaque formation, le nombre d'orientés et le rang du premier et du dernier orienté ; le rang du dernier orienté fixe le seuil des formations pleines** ; réouverture le 23 août 2026 pour la 2e session et la réorientation (Madar, 19/08/2026 ; Sahel TV).
- Le fichier JS public de la plateforme contient une page « Données d'orientation » : « Consultez les seuils d'admission (premier et dernier rang) par formation », « Ces données sont historiques et indicatives. Les seuils varient selon les candidatures et les capacités de chaque campagne. » (route `/affectations-stats`). Ses données viennent d'une API ; l'appel a d'abord été refusé par le contrôle de permissions, puis **autorisé par l'utilisateur le 2026-12-03** : voir « Rangs publiés (API) » ci-dessous.
- **Conséquence pour l'application** : les seuils officiels sont des **rangs**, pas des notes /20. Le modèle `cutoff_history.last_admitted_score` (note /20) ne correspond pas. Un communiqué du ministère (Al-Thawabit, 22/10/2026) cite pour une école « الرتبة 1367 بمعدل عام بلغ 11.05 » : le rang et la moyenne générale du dernier orienté — la plateforme publie donc peut-être aussi la moyenne. **À vérifier dans un navigateur.**

## Rangs publiés (API) — chargés en `draft` le 2026-12-03

- Source : `GET https://etudiants-mesrs.app/api/affectations/stats/lic/{année}/` (public, sans authentification ; données de la page « Données d'orientation », https://etudiants-mesrs.app/affectations-stats). Appel autorisé par l'utilisateur, lecture seule. Réponses brutes, non modifiées : `research/mesrs/lic_2024.json`, `lic_2025.json`, `lic_2026.json` (`{année}` = 2026 → rentrée 2026-2027).
- Forme : une liste de formations (`degree_code`, libellés FR/AR, `institution_code`, `university_code`, `academic_year`) ; pour chacune, `ranks[]` par série du bac (`bac_serie` ∈ M, SN, TM, TS, LO, LM, LA) avec `capacity`, `is_full`, `first_rank`, `last_rank`, `total_affected_students`. Rangs comptés **dans la série**.
- Couverture : Université de Nouakchott (`UNKC` = notre `UNA`) 25 / 44 / 51 formations en 2024 / 2025 / 2026 ; SupNum 3 / 5 / 5. **ESP absente** (accès par le concours CNIM).
- Conversion : `python -m app.catalog.mesrs ../research/mesrs --map data/catalog/mesrs_program_map.csv --out data/catalog/ --verified-on 2026-12-03` (depuis `backend/`). Une ligne `cutoff_history` par (programme, année, série) ; une règle `bac_ranking` par programme, `accepted_series` = séries ayant eu une capacité publiée > 0 **ou** au moins un orienté (`total_affected_students` > 0) dans les années chargées (ruling R19). `--verified-on` est obligatoire (date de récupération des JSON). Tout en `draft`.
- Correspondance formation ministère → programme du catalogue : `backend/data/catalog/mesrs_program_map.csv`, une ligne par programme avec la raison (même faculté, même nom). **Aucune correspondance devinée.**

### Observations sur les données

- **2025 : capacités non publiées (ruling R19, spec 2026-12-03b).** 75 des 102 lignes UNA/SupNum de 2025 ont `capacity = 0` alors que des étudiants ont été orientés et que `is_full = true` (ex. SUPNUM-DSI, série SN : capacité 0, 49 orientés, rangs 16 à 483). Ici 0 veut dire « capacité non publiée », et `is_full` (orientés ≥ capacité) n'apporte alors aucune information. En 2024, en 2026 et dans les lignes 2025 à capacité publiée, `is_full == (orientés ≥ capacité)` exactement.
  - Stockage : une ligne source à capacité 0 avec au moins un orienté est écrite avec `capacity` et `is_full` **vides** (NULL en base = remplissage inconnu) ; sa base dit « capacité non publiée (0 dans la source) ; remplissage inconnu ; N orientés ». Les rangs sont recopiés tels quels ; le JSON brut reste dans `research/mesrs/`. 64 lignes chargées sont dans ce cas (les 11 autres appartiennent à des formations non appariées).
  - Moteur : une année à remplissage inconnu limite « probable » (son dernier rang compte pour le meilleur rang) mais ne rend jamais à elle seule un programme « peu probable ».
  - `accepted_series` : une série compte si elle a eu une capacité publiée > 0 **ou** au moins un orienté. Les 4 séries qui n'avaient d'orientés qu'en 2025, à capacité 0, sont donc acceptées : UNA-FEG-GE LO (535 orientés), UNA-FLSH-LITFR LO (40), UNA-FST-GM TM (4), UNA-FST-TPGM TM (2). Elles n'ont pas de capacité en 2026 ; si cela veut dire qu'elles sont fermées en 2026, c'est une question pour l'expert.
- **2024 : troncs communs.** En 2024, la FST et la FEG orientaient vers des L1 communes (« Licence Biologie - Géologie », « Licence Physique - Chimie », « Licence Mathématiques - Physique - Informatique », « Licence Économie - Gestion ») qui n'existent plus en 2025-2026 et n'ont pas d'équivalent au catalogue : non chargées.
- **Renommages probables à la FST** : les codes ministère `UNFST-RSC`, `UNFST-DAII`, `UNFST-MIAGE` portent depuis 2025 les libellés « CYBERsécurité et ÉTHIque (CYBERETHIC) », « ARchitectures Logicielles, TECHnologies Numériques et Multimédia (ARTECH) », « Systèmes Intelligents pour la Gestion, le Management et l'Analytique (SIGMA) », alors que le PDF UNA 2025 donne « Réseaux et Systèmes Communicants », « Développement Administration Internet et Intranet », « Méthodes Informatiques Appliquée à la Gestion des Entreprises ». Noms et contenus différents : **non appariés** (question pour l'expert : renommage ou nouvelle formation ?).
- **Droit** : le ministère oriente vers « Droit (en arabe) » et « Droit (en français) » ; le catalogue a 4 licences de droit spécialisées (FSJP). **Non appariés.**
- **Finance et comptabilité (FEG)** : deux formations ministère (« Gestion: Finance et Comptabilité », « Economie-Gestion/Finance et Comptabilité ») pour deux lignes du catalogue (licence fondamentale et licence professionnelle) ; le ministère ne dit pas laquelle est laquelle. **Non appariés.**
- Libellés stables : pour chaque formation appariée, le libellé FR est le même en 2024, 2025 et 2026 (vérifié par le convertisseur).
- Programmes ajoutés au catalogue depuis le ministère (absents du PDF UNA 2025) : UNA-FST-MIPA, UNA-FST-GRN, UNA-FST-BVM (FST, nouveaux en 2026), UNA-FSJP-MPCP (FSJP, nouveau en 2026), UNA-ENA-ARC (École nationale d'architecture, 2025-2026).
- Noms officiels SupNum : le ministère publie les noms arabes des 5 licences SupNum ; ils remplacent nos traductions (R13 levée pour ces 5 lignes). Pour DSI, le libellé FR du ministère est « Développement des systèmes d'information » (SupNum écrit « Développement des systèmes informatiques ») : `name_fr` garde celui de SupNum, à confirmer.

## Formule d'orientation (source secondaire, à confirmer)

L'Authentique (2023), « Les tracasseries des décisions d'orientation et de bourse… », dit reprendre « le site du ministère » (http://www.lauthentic.info/Print_article/print_page/689) :
- Textes : décret 2009-162 du 29/04/2009 (crée la Commission Nationale des Bourses, CNB), modifié par 2015-165, 2020-042, 2021-096 ; arrêtés 2009-1915, 323-2016, **2017-420** (critères d'orientation des bacheliers vers les établissements nationaux), **2017-424** (critères d'attribution des bourses).
- « L'orientation du bachelier est fonction de 3 critères : son classement (moyenne d'orientation), de l'ordre de ses vœux et la capacité de chaque filière. »
- CNB1 (orientation + bourses à l'étranger et établissements à accès limité : « la faculté de médecine, l'ESP et l'ISSM de Nouadhibou ») : « La formule d'orientation est la suivante : (3M1 + 2M2 + M3 + MG) / 7 », M1, M2, M3 = notes des 1re, 2e, 3e « matière de base », MG = moyenne générale. Seuls les bacheliers C, D et TMGM admis à la 1re session peuvent avoir une bourse à l'étranger.
- CNB2 (établissements à accès ouvert) : « La moyenne d'orientation varie selon les filières. Elle n'a plus la même formule. Chaque filière a une formule de calcul propre déterminée par le conseil scientifique de l'établissement d'accueil, transmise annuellement à la Direction de l'Orientation et des Bourses. »
- Les « matières de base » par série ne sont pas données → impossible d'écrire des `weights` sans deviner. **Aucune règle d'admission créée.**
- AMI (agence officielle, 06/08/2015, https://www.ami.mr/Depeche-40273.html) : moyenne d'orientation calculée « انطلاقا من معادلة معروفة لدى الطلاب محددة في الاستمارة الموزعة على الطلاب ».

## Séries du bac relevées (aucune liste officielle complète trouvée)

| Code | Libellé publié | Source |
|---|---|---|
| C | « baccalauréat C (Série Mathématiques) » | https://iup.una.mr/admission (2021) ; SupNum (C, D, T) |
| D | « baccalauréat D (Série Sciences Naturelles) » ; « باكالوريا العلوم الطبيعية » | IUP ; communiqué MESRS cité par Al-Thawabit (22/10/2026) |
| T | « Bac C, D et T pour le Bac mauritanien » (libellé de T non donné) | fiches SupNum |
| TMGM | « bacheliers des filières C, D et TMGM » | L'Authentique (2023) ; Essahraa (2018) |
Les séries littéraires (LM, LO…) n'ont été trouvées dans aucune source consultée. **Question pour l'expert : liste et libellés officiels des séries (T vs TMGM ?).**

## Clés de poids (`weights`)

Aucune règle d'admission n'ayant été créée, aucune clé n'est utilisée. Rien à ajouter à la liste standard.

## Procédures nationales

- **MIN-ORIENTATION-BAC** — d'après Madar (AR, août 2026) + plateforme ; voir procedures.csv.
- **MIN-EQUIVALENCE** — l'équivalence des diplômes étrangers relève du **ministère de la Fonction publique** (Commission d'Évaluation des Diplômes, CED), pas du MESRS ; les évaluations ne deviennent définitives que par arrêté conjoint Fonction publique + Enseignement supérieur (décret 2015-158, art. 11). Source primaire utilisée : recueil « Règlements d'application » (version 23/06/2021) du ministère de la Fonction publique, https://fonctionpublique.gov.mr/sites/default/files/2023-10/reglements_d_application_version_2021.pdf (14,6 Mo, 223 p.) — pages 48-53 : décret n°2015-158 du 01/10/2015 et arrêté n°1611 du 26/10/2015 (règlement intérieur de la CED, art. 2 : liste des 10 pièces ; art. 4 : traduction, dépôt au secrétariat central). Extrait joint dans `data/documents/min_equivalence_decret_2015-158_arrete_1611_extrait_fr.txt` (le PDF complet n'est pas joint : trop lourd). Non joignables le 2026-12-03 : https://procedures.gov.mr/ar/procedure/606 (fiche « معادلة الشهادات », délais dépassés, 4 essais), www.mouadala.gov.mr (plateforme citée par l'arrêté), et le PDF séparé du décret 2015-158 (404).
- **Portée de MIN-EQUIVALENCE** : décret 2015-158, art. 2 — la CED donne un avis pour permettre de « se présenter aux concours externes et/ou d'accès à un corps de la fonction publique … ou un emploi des collectivités territoriales ou d'exercer une profession exigeant un titre ou une formation déterminée ». Ce n'est pas, d'après ce texte, l'équivalence académique pour poursuivre des études ; l'organisme compétent pour celle-ci n'a pas été trouvé (question pour l'expert). Le nom FR/AR et la 1re étape de la ligne le disent.
- **Bourses nationales** : gérées par le MESRS (SupNum, page Frais et bourses) ; critères (arrêté 2017-424) non trouvés en texte officiel. La plateforme a des pages « Consultation des résultats de bourse » et « Réclamation » (JS). Pas de procédure publiée trouvée → pas de ligne MIN-BOURSE (voir gaps.md).

## Traductions à vérifier (règle R13)

- MIN-ORIENTATION-BAC : nom FR « Orientation des nouveaux bacheliers sur la plateforme du ministère (2026) » et **étapes FR** traduits par Claude depuis l'article arabe de Madar (les étapes AR sont copiées de l'article). Les dates (16 août 2026) sont celles de l'article.
- MIN-EQUIVALENCE : nom AR « معادلة شهادة أجنبية (لجنة تقييم الشهادات — الوزارة المكلفة بالوظيفة العمومية) » traduit par Claude (source en français) ; étapes et pièces en arabe laissées vides.
