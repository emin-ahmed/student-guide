# Notes de recherche — Institut Supérieur du Numérique (SupNum) — code `SUPNUM`

Statut : **brouillon** (tout est `status=draft`). Pages consultées le 2026-12-03.
Site officiel : https://supnum.mr (WordPress, accessible sans restriction).

## Sources consultées

| Page | URL | Ce qu'on y trouve |
|---|---|---|
| Admission (vue d'ensemble) | https://supnum.mr/admission/ | 200 places en L1 2026-2027 ; 2 × 25 places en master ; 0 MRU de droits ; inscriptions licence 5-23 oct. |
| Admission en licence | https://supnum.mr/admission/licence/ | Accès en L1 « par orientation ministérielle » ; vœux sur https://etudiants-mesrs.app/ ; séries C, D et T ; capacité 2026-2027 par licence ; « Faut-il passer un test ? Non. » ; inscription administrative du 5 au 23 octobre 2026 |
| Admission en master | https://supnum.mr/admission/master/ | Recrutement sur dossier ; places 2025-2026 et 2026-2027 ; résultats et inscription du 13 au 27 octobre 2026 |
| Frais et bourses | https://supnum.mr/admission/frais-bourses/ | « Étudier à SupNum est gratuit : l'Institut ne perçoit aucun droit d'inscription » ; bourses gérées par le MESRS |
| Calendrier et règlement | https://supnum.mr/formations/calendrier-reglement/ | Inscriptions et réinscriptions 2026-2027 : licence 5-23 oct. 2026, master 13-27 oct. 2026 ; régime LMD (décret 2016-044) |
| Fiches formation (7) | https://supnum.mr/formations/... | Diplôme, durée, langue d'enseignement, séries admises par licence |
| Contacts | https://supnum.mr/contacts/ | Téléphone (+222) 45 24 45 44, contact@supnum.mr, adresse Tevragh Zeina |
| Décret 2021-208 (JO n° 1504) | https://mtnima.gov.mr/sites/default/files/2024-02/%D9%85%D8%B1%D8%B3%D9%88%D9%85%20%D8%B1%D9%82%D9%85%202021-208%20%D9%8A%D9%82%D8%B6%D9%8A%20%D8%A8%D8%A5%D9%86%D8%B4%D8%A7%D8%A1%20%D9%88%20%D8%AA%D9%86%D8%B8%D9%8A%D9%85%20%D9%88%20%D8%B3%D9%8A%D8%B1%20%D8%B9%D9%85%D9%84%20%D8%A7%D9%84%D9%85%D8%B9%D9%87%D8%AF%20%D8%A7%D9%84%D8%B9%D8%A7%D9%84%D9%8A%20%D9%84%D9%84%D8%B1%D9%82%D9%85%D9%86%D8%A9%20%28%D8%AC.%D8%B11504%29.pdf | Nom arabe officiel : « المعهد العالي للرقمنة » — vérifié dans le texte du PDF (article premier : « إنشاء مؤسسة عمومية للتعليم العالي تدعى المعهد العالي للرقمنة »), pas seulement dans le nom du fichier |

## Correspondance champ → source (programmes)

Chaque ligne de `programs.csv` cite la fiche formation. Les champs suivants viennent d'autres pages du même site :
- `places` (licences) : https://supnum.mr/admission/licence/ — « Capacité d'accueil 2026-2027 : 80 en DSI, 30 en RSS, 30 en DWM, 30 en IDS et 30 en ISCA (total 200) ».
- `places` (masters) : https://supnum.mr/admission/master/ — « Places 2026-2027 : 25 » pour chacun des deux masters.
- `annual_fee_mru = 0` : https://supnum.mr/admission/frais-bourses/ — « Droits d'inscription : Aucun. » et https://supnum.mr/admission/ — « 0 MRU de droits d'inscription ».
- `duration_years` masters = 2 : publié « 4 semestres, 120 crédits ECTS » (conversion notée dans `basis`).

## Méthode de sélection (à confirmer par l'expert)

- **Licence** : orientation ministérielle via la plateforme nationale (https://etudiants-mesrs.app/), sans test — page Admission en licence. Correspond à `bac_ranking` dans l'application, MAIS aucune formule de score (matières, coefficients) n'est publiée par SupNum ; la règle d'admission n'a donc **pas** été créée (le champ `weights` est obligatoire dans l'importateur).
- **Master** : sur dossier (`dossier`), critères « voir la plateforme ».
- **Contradiction à signaler** : la FAQ de la page Contacts (https://supnum.mr/contacts/) dit « L'admission se fait sur dossier, parfois complétée par un test ou un entretien », cite les séries « S, C, D » et « Les inscriptions débutent généralement à la fin du mois d'août ». Les pages Admission (plus précises, datées 2026-2027) disent l'inverse (orientation ministérielle, pas de test, inscriptions en octobre). J'ai retenu les pages Admission ; la page Contacts n'a pas été ajoutée aux documents pour ne pas induire les étudiants en erreur.

## Séries de bac admises (relevé, pas encore de règle dans le CSV)

| Programme | Séries publiées | Source |
|---|---|---|
| DSI, RSS, DWM | C, D, T (+ bac scientifique étranger) | fiches formation |
| IDS | **C et T seulement** (+ bac scientifique étranger) | fiche IDS — diffère de la page Admission en licence qui dit « séries C, D et T » pour toutes |
| ISCA | C, D et T | fiche ISCA |

## Autres faits relevés (non chargés dans le CSV)

- Effectifs 2025-2026 : DSI 291 (L1-L3), RSS 132, IDS 30 (L1), ISCA 33 (L1) ; DEML 40 (M1+M2) ; Cybersécurité 20 (M1).
- Les étudiantes représentent 47 % des inscrits en L1 en 2025-2026 (page Admission en licence).
- Masters : établissements d'origine des admis 2025-2026 : SupNum (DSI, RSS, DWM), ISCAE, FST, ISGI.
- Répartition des 25 places 2026-2027 par établissement d'origine (page master) : DEML — SupNum DSI 14, RSS 5, DWM 2 ; ISCAE 2 ; ISGI 1. Cybersécurité — SupNum DSI 12, RSS 8, DWM 2 ; ISCAE 1 ; FST 1 ; ISGI 1.
- Le site arabe (https://supnum.mr/ar/page-accueil-ar/) ne contient pas de noms arabes de formations (contenu en français).

## Traductions à vérifier (règle R13)

Noms publiés uniquement en français ; traduction arabe faite par Claude :
- SUPNUM-DSI : ليسانس تطوير الأنظمة المعلوماتية (DSI)
- SUPNUM-RSS : ليسانس الشبكات والأنظمة والأمن (RSS)
- SUPNUM-DWM : ليسانس تطوير الويب والوسائط المتعددة (DWM)
- SUPNUM-IDS : ليسانس هندسة البيانات والإحصاء (IDS)
- SUPNUM-ISCA : ليسانس هندسة الأنظمة المتصلة والذاتية (ISCA)
- SUPNUM-DEML : ماستر هندسة البيانات وتعلم الآلة (DEML)
- SUPNUM-CYBER : ماستر الأمن السيبراني
- Procédure SUPNUM-INSCRIPTION-L1 : القبول والتسجيل في السنة الأولى من الليسانس بالمعهد العالي للرقمنة
- Procédure SUPNUM-ADMISSION-MASTER : الترشح والتسجيل في الماستر بالمعهد العالي للرقمنة
- Procédure SUPNUM-REINSCRIPTION : التسجيل وإعادة التسجيل للسنة الجامعية 2026-2027 بالمعهد العالي للرقمنة

(Le nom arabe de l'institut, « المعهد العالي للرقمنة », n'est pas une traduction : il vient du décret 2021-208.)

Mise à jour 2026-12-03 : les noms arabes des 5 licences (DSI, RSS, DWM, IDS, ISCA) sont désormais ceux publiés par le ministère (API publique des rangs d'orientation, voir notes-ministry.md) ; le drapeau R13 est levé pour ces 5 lignes. Il reste sur les masters et les procédures.
