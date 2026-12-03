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
