# Notes de recherche — École Supérieure Polytechnique (ESP) — code `ESP`

Statut : **brouillon** (tout est `status=draft`). Consulté le 2026-12-03.

## Accès au site

- https://www.esp.mr : une première requête sans en-têtes de navigateur a reçu « 406 Not Acceptable » (Mod_Security) ; avec des en-têtes de navigateur normaux le site répond (200). Pas d'autre contournement.
- Le site est une application Angular : le HTML ne contient pas le texte ; les textes affichés (FR, AR, EN) sont dans le fichier public https://www.esp.mr/main-IYEJ3TP5.js. J'ai lu ce fichier (texte statique uniquement). Les contenus chargés dynamiquement (annonces, événements, résultats du concours) passent par une API que je n'ai pas appelée.
- Les URL citées dans les CSV (https://www.esp.mr/admission, /formation, /contact) ont été ouvertes ; elles affichent ces textes dans un navigateur.
- Document sauvegardé : `data/documents/esp_site_admission_departements_extrait.txt` — chaînes copiées telles quelles depuis le fichier JS (aucune reformulation).

## Faits relevés

- **Méthode d'admission** : « L'accès en première année du cycle d'ingénieur de l'ESP se fait à travers l'admission au Concours National d'Ingénieurs de Mauritanie (CNIM). Ce concours est ouvert à des étudiants âgés de (26) vingt-six ans au plus selon deux voies : » voie 1 = étudiants inscrits en 2e année d'un cycle préparatoire ; voie 2 = étudiants inscrits en 3e année de licence. → `exam`, mais **pas d'accès direct après le bac** : un bachelier doit d'abord faire une prépa (ex. IPGEI, Institut Préparatoire aux Grandes Écoles d'Ingénieurs, membre du Groupe Polytechnique, http://ipgei.mr/) ou une licence.
- Étapes : inscription en ligne au concours sur le site de l'ESP ; épreuves écrites (mathématiques, physique, chimie, et techniques selon la filière) ; entretien pour les présélectionnés ; résultats publiés sur le site.
- Pièces : formulaire d'inscription, copie CNI ou passeport, relevés de notes des deux dernières années, certificat de scolarité de l'année en cours, deux photos d'identité.
- Six départements (codes du site) : GC-HE, GE, GM, IRT, MPG, SID — noms FR et AR copiés de la liste « Nos Départements / أقسامنا ».
- Contact : contact@esp.mr ; adresse « Sebkha, Nouakchott, Mauritanie » ; le champ téléphone du site est vide (un texte « (+222) 00 00 00 00 » apparaît ailleurs : gabarit, non repris).
- Tutelle : « Groupe Polytechnique (GP) … double tutelle du Ministère chargé de la Défense Nationale et du Ministère chargé de l'Enseignement Supérieur » (site ESP et liste des établissements publics du MESRS).
- Autres établissements du Groupe Polytechnique présentés sur le site (non chargés) : IPGEI, ISM-BTPU, IS2M, ISME.

## Variantes de noms arabes sur le même site (à trancher par l'expert)

| Code | Liste « أقسامنا » (retenue) | Cartes « برامجنا » | Menu |
|---|---|---|---|
| GC-HE | الهندسة المدنية والهيدروليكية والبيئية | الهندسة المدنية | |
| IRT | علوم الحاسوب والشبكات والاتصالات | المعلوماتية والشبكات والاتصالات | |
| MPG | التعدين والنفط والغاز | المناجم والبترول والغاز | المعادين والنفط والغاز |

## Sources secondaires vues (non utilisées pour les CSV)

- Wikipédia FR « École supérieure polytechnique de Nouakchott » (via recherche) : ancienne règle « bac série mathématiques ou technique, 21 ans au plus au 31 décembre ». Contredit le site actuel (CNIM, 26 ans) — non retenue.
- Article de presse (L'Authentique, 2023) : l'ESP fait partie des « établissements à accès limité » orientés lors de la 1re session de la Commission nationale des bourses (CNB1). À rapprocher : c'est probablement l'orientation vers la prépa (IPGEI), pas vers le cycle d'ingénieur. **Question pour l'expert.**

## Ce qui manque (voir gaps.md)

- Durée du cycle d'ingénieur (les pages départements montrent un programme « year1 / year2 / year3 », mais la durée n'est pas écrite explicitement) ; places ; frais ; langue d'enseignement ; dates du CNIM ; résultats/listes d'admis du CNIM.
- Pas de règle d'admission dans `admission_rules.csv` : l'accès est par concours après prépa/licence, pas par série de bac ; l'importateur exige `accepted_series` (séries de bac) et `weights`, qui n'ont pas de sens publié ici.

## Traductions à vérifier (règle R13)

Aucune traduction : noms FR et AR publiés par le site. Les noms de programmes sont composés : « Cycle d'ingénieur — <département> (<code>) » / « سلك الهندسة — <القسم> (<code>) » (« سلك الهندسة » vient du texte arabe d'admission). Le nom de la procédure ESP-CNIM est composé à partir des phrases d'admission FR/AR.
