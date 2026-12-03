# Lacunes (gaps) — données non trouvées dans les sources publiques

Une ligne par lacune : ce qui manque — où j'ai cherché. Recherche du 2026-12-03.

## Transversal (ministère / plateforme d'orientation)

- Seuils d'admission (cutoffs) par formation et par série pour 2024, 2025, 2026 (UNA, ESP, SUPNUM) — la plateforme du ministère https://etudiants-mesrs.app/ a une page publique « Données d'orientation » (« Consultez les seuils d'admission (premier et dernier rang) par formation ») mais elle est rendue en JavaScript ; lire ses données demandait d'appeler l'API de la plateforme, ce que le contrôle de permissions a refusé. Non contourné. À relever à la main dans un navigateur (route `/affectations-stats`).
- Les seuils publiés par le ministère sont des **rangs** (rang du premier et du dernier orienté), pas des notes /20 — sources : articles Madar (2026-08-19) et Sahel TV sur les résultats d'orientation 2026. `cutoff_history.last_admitted_score` attend une note /20 : aucune ligne ne peut être remplie à partir d'un rang.
- Formule de la moyenne d'orientation par formation (matières, coefficients) — non publiée sur les sites des établissements ni sur mesrs.gov.mr ; un article de presse (L'Authentique, 2023) dit que « chaque filière a une formule de calcul propre déterminée par le conseil scientifique de l'établissement d'accueil, transmise annuellement à la Direction de l'Orientation et des Bourses ». Sans formule, aucune ligne `admission_rules` n'a été créée (le champ `weights` est obligatoire).
- Texte de l'arrêté 2017-420 (critères d'orientation des bacheliers) et de l'arrêté 2017-424 (critères de bourses) — cités par L'Authentique ; texte non trouvé en ligne (mesrs.gov.mr > Textes juridiques non exploré en détail, pages détail du site en erreur 500).
- Liste officielle des codes de séries du bac mauritanien — non trouvée sur une source officielle unique ; codes relevés au fil des pages (voir notes-ministry.md).
- Pages détail des établissements sur mesrs.gov.mr (/fr/etablissement/7, /11, /16) — erreur HTTP 500 à chaque essai (4 essais avec attente).

## SUPNUM

- SUPNUM — formule de classement / poids des matières pour l'orientation en L1 — pages Admission, fiches formation, calendrier : non publiée. Pas de règle d'admission créée.
- SUPNUM — seuils / dernier orienté 2024-2026 — site supnum.mr (admission, actualités, recherche « orientation ») : rien.
- SUPNUM-DWM — durée et langue d'enseignement — la fiche DWM n'a pas le bloc « Diplôme / Durée / Langues » des autres fiches ; laissés vides.
- SUPNUM masters — langue d'enseignement — non indiquée sur les fiches DEML et Cybersécurité.
- SUPNUM — pièces à fournir pour l'inscription en L1 — page Admission en licence : non listées.
- SUPNUM — date limite de candidature master — page master : seulement « résultats et inscription du 13 au 27 octobre 2026 » ; pas de date limite de dépôt.

## UNA (Université de Nouakchott)

- UNA — séries de bac admises par licence — univ-nkc.mr (pages Licence, Inscription, communiqués, étudiants, 12 pages de communiqués parcourues), flsh/fsje/iup.una.mr, PDF « Offres de formation » 2025 : non publiées (seul l'ancien site IUP 2021 cite les bacs C et D).
- UNA — méthode / formule d'orientation par licence — mêmes sources : non publiée. Pas de règle d'admission créée.
- UNA — seuils ou listes d'orientés 2024-2026 par licence — mêmes sources + recherches web FR/AR : non trouvés (orientation faite par le ministère ; voir section transversale).
- UNA — places (capacité d'accueil) par licence — PDF 2025 et site : non publiées.
- UNA — frais d'inscription annuels — site et avis d'inscription 2025-2026 : non publiés.
- UNA — langue d'enseignement par licence — PDF 2025 : non indiquée.
- UNA — numéro de téléphone — page contact univ-nkc.mr : aucun (seulement info.un@univ-nkc.mr) ; le +222 12 34 56 78 de fsje.una.mr est un numéro factice de gabarit, non repris.
- UNA — pièces à fournir à l'inscription — avis 2025-2026 : non listées (inscription en ligne via Tasjil/KHIDMATY).
- UNA — calendrier d'inscription 2026-2027 — communiqués univ-nkc.mr : seul l'avis 2025-2026 (05/10/2025) trouvé.
- UNA — offres de master (document « (2) » de la série « Offres de formation ») — non trouvé ; seul le volet (1) Licence et études médicales a été publié en 2025.
- UNA — www.una.mr et fst.una.mr — certificat TLS expiré/invalide ; non consultés.

## ESP

- ESP — résultats / listes d'admis du CNIM (2024-2026) et notes — www.esp.mr (annonces chargées par API, non appelée) ; recherches web FR/AR (résultats parasités par l'ESP de Dakar) : non trouvés.
- ESP — dates d'inscription au CNIM — page Admission : « pendant la période d'inscription annoncée », sans date.
- ESP — durée du cycle d'ingénieur — non écrite explicitement (programme par « year1/year2/year3 » sur les pages départements) ; laissée vide.
- ESP — places par département, frais, langue d'enseignement — site ESP : non publiés.
- ESP — téléphone — champ vide sur le site ; non trouvé ailleurs (fiche ESP sur mesrs.gov.mr en erreur 500).
- ESP — règle d'admission — l'accès est par concours (CNIM) après 2e année de prépa ou 3e année de licence ; aucune série de bac ni pondération publiée → pas de ligne `admission_rules` (l'importateur exige `accepted_series` et `weights`).
- ESP — voie d'accès depuis le bac (prépa IPGEI, orientation ministérielle CNB1 ?) — non documentée sur le site ESP ; ipgei.mr non exploré (hors périmètre des 3 établissements).

## Ministère / procédures nationales

- MIN — procédure de bourse nationale (étapes, pièces, calendrier, montants) — mesrs.gov.mr (annonces : seulement bourses à l'étranger), etudiants-mesrs.app (pages JS « Consultation des résultats de bourse », non lisibles sans API), recherche web : rien d'officiel ; seule une description secondaire (L'Authentique 2023 : sessions CNB1-CNB4, quotas, critères) → pas de ligne MIN-BOURSE.
- MIN — textes officiels sur mesrs.gov.mr/fr/textes-juridiques — contenu factice (références « 2023-xxx », PDF en 404).
- MIN — calendrier d'orientation 2026 complet (dates de la 2e session, réorientation, inscription) — seulement par la presse (Madar, Sahel TV) ; pas de communiqué sur mesrs.gov.mr.
- MIN — procédure de réorientation (changer de filière) — pages JS de la plateforme (« reorient ») ; aucune description publique lisible.
- MIN — orientation des titulaires d'un bac étranger — mentionnée par Madar/L'Authentique ; pas de procédure détaillée.
- MIN — fiche officielle « معادلة الشهادات » https://procedures.gov.mr/ar/procedure/606 (et /fr/) — site sans réponse le 2026-12-03 (4 essais curl + WebFetch) ; délais, frais éventuels et texte arabe de la procédure d'équivalence non relevés.
- MIN — plateforme www.mouadala.gov.mr (formulaire d'équivalence cité par l'arrêté 1611) — sans réponse.
- MIN — décret 2015-158 en PDF séparé sur fonctionpublique.gov.mr — 404 ; texte lu dans le recueil 2021 à la place.
- MIN-EQUIVALENCE — étapes et pièces en arabe — source uniquement en français ; colonnes AR vides.
- MIN — organisme compétent pour l'équivalence académique (poursuite d'études) d'un diplôme étranger — non trouvé ; la CED (Fonction publique) ne couvre, selon le décret 2015-158 art. 2, que les concours/emplois publics et professions réglementées.
