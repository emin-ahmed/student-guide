# Notes de recherche — Université de Nouakchott (ex-« Al Aasriya ») — code `UNA`

Statut : **brouillon** (tout est `status=draft`). Pages consultées le 2026-12-03.

## Nom de l'établissement — question pour l'expert

Le brief parle de « Université de Nouakchott Al Aasriya ». Les sources actuelles disent **« Université de Nouakchott » / « جامعة نواكشوط »** :
- document officiel « Offres de formation » publié le 20/07/2025 (couverture : « Université de Nouakchott — Créée en 1981 ») ;
- site https://www.univ-nkc.mr (titre « UN », email info.un@univ-nkc.mr) ;
- liste des établissements publics du ministère (https://www.mesrs.gov.mr/fr/etablissements?type=public) : « Université de Nouakchott ».
L'ancien nom subsiste sur des pages non mises à jour (https://www.univ-nkc.mr/content/licence_fr : « L'université de Nouakchott Al-Aasriya compte 24 licences fondamentales et 17 licences professionnelles » ; sites de facultés *.una.mr datés 2020-2021). J'ai gardé le code `UNA` et mis le nom actuel publié. **À confirmer.**

## Sites et accès

| Site | État au 2026-12-03 |
|---|---|
| https://www.una.mr | certificat TLS expiré — non consulté (pas de contournement) |
| https://www.univ-nkc.mr | OK — site actuel de l'université |
| https://fst.una.mr | certificat TLS invalide — non consulté |
| https://flsh.una.mr, https://fsje.una.mr, https://iup.una.mr | OK mais contenus anciens (2020-2021) ou pages vides (« en construction ») |
| http://resultats.una.mr | OK — portail de consultation des notes par faculté (pas de résultats d'orientation) |

## Sources utilisées

| Source | URL | Utilisée pour |
|---|---|---|
| « Offres de formation (1) Cycle de Licence et les études médicales », PDF bilingue, 16 pages, publié le 20/07/2025 | https://www.univ-nkc.mr/images/Pr%C3%A9sentation_formations%20UN_1753053454.pdf (annonce : https://www.univ-nkc.mr/news/aarod-altkoynat-almftoh-fy-gamaa-noakshot-amam-alnaghyn-fy-albaklorya) | 45 licences + 3 doctorats d'exercice (noms FR et AR, durée), 5 facultés |
| Avis bilingue « dates d'ouverture des inscriptions 2025-2026 » (05/10/2025) | https://www.univ-nkc.mr/news/aaalan-hol-moaaayd-fth-altsgyl-fy-gamaa-noakshot | procédures UNA-INSCRIPTION-L1 et UNA-REINSCRIPTION |
| Page contact | https://www.univ-nkc.mr/contact | email info.un@univ-nkc.mr, adresse Tevragh Zeina (aucun téléphone publié) |
| Page « Licence » | https://www.univ-nkc.mr/content/licence_fr | définition : licence = 3 ans, 6 semestres, 180 crédits |
| IUP — présentation (site 2021) | https://iup.una.mr/admission | « Titulaires du baccalauréat C (Série Mathématiques), Titulaires du baccalauréat D (Série Sciences Naturelles). Les étudiants sont orientés par le Ministère de tutelle sur la base de critères fixés par le Conseil Pédagogique de l'Institut. » — ancien ; les licences pro de l'IUP apparaissent désormais sous la FST dans le PDF 2025. Non chargé dans le CSV. |

Le PDF donne pour chaque faculté : FLSH 14 licences, FST 20, FSJP 4, FEG 7 (« Durée des études : 3 ans après le Bac »), et FMPOS : médecine 7 ans, pharmacie 6 ans, médecine dentaire 6 ans. Les chiffres « 29 000 étudiants », « 590 enseignants permanents », « 90 filières » figurent aussi dans le PDF (non chargés).

## Transcription des noms arabes

Le texte arabe extrait du PDF (pypdf) contient quelques inversions de glyphes. J'ai vérifié visuellement les pages FST (p. 9) et FEG (p. 15) rendues en image et corrigé : « تقنيات التنقيب الجيولوجي والمعدني », « تكنولوجيا الأغذية ونظم تسيير الجودة », « التسيير/… ». Les noms arabes sont donc **copiés du PDF**, pas traduits. Les préfixes « Licence fondamentale / ليسانس أساسي » et « Licence professionnelle / ليسانس مهني » reprennent les titres de rubrique du PDF.

## Ce qui manque pour UNA (voir gaps.md)

- Séries de bac admises par licence, méthode et formule d'orientation : rien de publié sur univ-nkc.mr ni sur les sites de facultés (la page « Inscription » de univ-nkc.mr est un texte « Lorem ipsum »).
- Seuils / dernier orienté par licence : non publiés par l'université (l'orientation est faite par le ministère).
- Places, frais d'inscription, langue d'enseignement par licence : non publiés.
- Procédures 2026-2027 : seul l'avis 2025-2026 a été trouvé.

## Traductions à vérifier (règle R13)

Aucune : tous les noms de programmes et de procédures UNA ont été publiés dans les deux langues (PDF bilingue, avis bilingue). Les noms des procédures sont composés à partir des intitulés de l'avis (« nouveaux bacheliers orientés par le ministère » / « حملة البكالوريا الجدد الموجهين من الوزارة », « réinscription des étudiants des cycles de la Licence et du Master » / « إعادة تسجيل طلاب مرحلتي الليصانص والماستر »).

## Codes programmes

Codes `UNA-<FACULTÉ>-<ABRÉVIATION>` choisis par Claude (pas de codes officiels publiés). Deux licences FEG portent le même intitulé « Gestion/Finance et comptabilité » : `UNA-FEG-FC` (fondamentale) et `UNA-FEG-FC-PRO` (professionnelle).
