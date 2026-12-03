# Design — Student Guidance Assistant (pitch prototype for the Ministry of Higher Education)

## Context / intent
Students in Mauritania today have to go through the ministry website, each university's website and scattered PDFs and announcements (in Arabic and French) to learn about procedures, programs and admission. No central orientation platform exists publicly (unlike Senegal's Campusen or Burkina's Campusfaso).
The goal is **one assistant** that:
1. guides students through administrative procedures,
2. answers questions about universities and their programs,
3. recommends programs that fit a student's bac results.

**Why now:** the user is building a **prototype to pitch to the ministry**. The ministry is not yet a partner, so data comes from public sources. Success means the ministry says yes to the project and agrees to provide official data.

## Goals (prototype)
- A demo where both halves matter equally:
  - **Orientation:** a new bac holder enters their bac series and grades and gets a ranked, explained list of programs they are eligible for.
  - **One place:** any question about procedures, deadlines or programs at the covered schools gets a correct answer, in Arabic or French, with the official source cited.
- Depth over breadth: **3 schools covered thoroughly** (the pitch is in about a month):
  - Université de Nouakchott Al Aasriya: admits through the bac, so it carries the orientation demo.
  - ESP: admits through a competitive exam, so it covers that case.
  - Institut Supérieur du Numérique (SupNum): the user's choice. Its selection method is to be confirmed in week-1 research.
  - ISCAE is out.
- Every fact visibly carries its **source, its "verified on" date and an "official / estimate" label**. Gaps in public data are shown, not hidden. The pitch line: "give us the official data and every estimate becomes official."
- Admin pages that show the ministry how they would maintain the data themselves.

## Non-goals (v1)
- Covering all institutions. Private universities come later.
- WhatsApp channel. Later, reusing `/home/emin/Documents/AI Projects/whatsapp-agent`.
- Deadline reminders and notifications. Mentioned in the pitch as a roadmap item.
- Student accounts or logins. Grades live only in the session.
- General chit-chat or tutoring. Off-topic questions get a polite redirect.
- Automated crawling of every university website. Ingestion is curated: documents are added deliberately.

## Anti-goals (failure even if it "works")
- Stating a wrong deadline, fee or cutoff as fact. Facts come only from catalog tables, never from the model's memory.
- Recommending a program the student isn't eligible for. The LLM can only rank and explain within the set the rules engine returns.
- Answering a factual question without a source. If no source is found, say "I don't know" and point to the contact office.
- Looking like an official ministry service. No ministry logos or branding, and a visible "Prototype — not an official service" banner. Data labelled "demo/estimate" where it applies.
- Arabic as a second-class language: the RTL layout and the answer quality must hold up in Arabic.

## Constraints
- Bilingual Arabic + French. Students may write in either, or mix them, and answers come back in the language of the question. UI supports RTL.
- Partly public data with gaps (the user's answer). Cutoff scores are often missing.
- **Data work:** Claude researches public sources and drafts the catalog, procedures and test answers, each with its source. **The user checks every entry.** Drafts have status `draft` and are never shown to students until the user approves them.
- **Timeline: pitch in about 1 month.** See "Order of work" below.
- Built by the user. Reuse the stack they already know: **FastAPI + Postgres + Next.js + Anthropic SDK** (as in whatsapp-agent and authenti-score).
- Student grades are personal data. Don't persist them beyond the session in the prototype.

## Approaches considered
- **A — Catalog + document search + rules engine (CHOSEN).** Structured Postgres tables for schools, programs, admission rules, fees and deadlines. pgvector document search for procedures and regulations. A rules engine that decides eligibility. Claude orchestrates through tools. Chosen because it is the only option where orientation is a verifiable calculation and facts can't be hallucinated, and because the admin pages answer the ministry's "who maintains this?" question.
- **B — Document search only.** Faster to demo (about a week), but cutoffs and deadlines extracted from scraped text are error-prone, and orientation becomes LLM opinion. Rejected.
- **C — Off-the-shelf chatbot platform with uploaded docs.** Rejected: no orientation logic, and the ministry doesn't own the system or the data.

## Design (as decided)
### Architecture
```
Student ─► Next.js web app (AR/FR, RTL) ─► FastAPI ─► Claude agent with tools:
             ├─ search_documents(query, lang, school?) → procedure/regulation chunks + source URLs
             ├─ query_programs(filters)                → catalog rows (with source, verified_on, status)
             ├─ check_eligibility(bac_series, grades)  → rules engine → eligible programs + band + reasons
             └─ get_procedure(name, school?)           → structured checklist (steps, documents, deadline, office)
Admin (Next.js pages, simple password): CRUD on schools/programs/rules/procedures/documents, each with source + verified_on + status
Postgres: catalog tables + pgvector chunks
```

### Data model (core)
- `institution` (names AR/FR, city, website, contacts)
- `program` (institution, names AR/FR, degree level, duration, language of instruction, fees, places, description)
- `admission_rule` (program, accepted bac series, score formula/weights, any minimum average, selection method such as bac ranking, competitive exam, application file or open)
- `cutoff_history` (program, year, bac series, last admitted score, source, status), with one row per past year.
  - **Why history and not a single cutoff (from the user):** cutoffs are not fixed. Each year they come out of that year's students' choices. They are usually stable from year to year, so past years' results are the basis for prediction.
  - Aim for the last 2–3 years per program where public lists exist.
- `procedure` (name AR/FR, scope: ministry or institution, steps, required documents, deadline, office/contact)
- `document` + `chunk` (source URL/file, language, embedding)
- **Every fact-bearing row:** `source_url`, `verified_on`, `status ∈ {draft, official, estimate}`. `draft` = researched by Claude, not yet checked by the user, never shown to students. `estimate` also requires a written `basis` (for example, "read from a 2025 results list shared on social media").

### Orientation logic
1. The student gives their bac series and grades (general average plus the subject grades the rules need).
2. The rules engine filters by accepted series. The result depends on how the program selects (decided in the builder check):
   - **Selection on bac results, past results available:** compute the program's score formula and compare it to the past years' last-admitted scores.
     - Above every recent year's score: `likely`.
     - Within the range of recent years: `borderline`.
     - Below every recent year's score: `unlikely`.
     - With only one year of data, anything within ±0.5 points of it is `borderline` (*my call*).
     - The answer always shows the years used and says: *"Based on 2024–2025 results. This year's score depends on this year's students' choices."*
   - **Selection on bac results, no past results:** result is `eligible: no past results available`. Never guess.
   - **Competitive exam or application file** (for example, ESP): result is `eligible to apply / sit the exam`, plus the date and how selection works. No chance-of-admission band.
3. The LLM asks 2–3 interest questions and then ranks and explains **only within the eligible set**, citing the rule and its status.

### Language & retrieval
- Claude for chat and orientation. *My call:* the latest Sonnet for answers.
- Multilingual embeddings that handle Arabic + French. *My call:* BGE-M3 run locally, which also supports the "data stays in the country" argument. Combine with keyword search (hybrid), because names, acronyms and program codes matter.

### Evaluation (also a pitch asset)
- A test set of about 30 questions (AR + FR, procedures, programs, orientation cases, unanswerable ones), each with an expected answer and source. Claude drafts it and the user checks it.
- Standard Arabic + French are what v1 is built and tested for. Hassaniya works as well as it happens to, with a handful of test examples (*my call*).
- Measure: correct answers, sources cited, refusals when the answer is unknown, and zero ineligible recommendations. Show the scores in the pitch.

### Demo script (success criterion)
1. A student in Arabic asks how to register at the university → gets a checklist with documents, deadline and source.
2. Same in French about SupNum's programs and how to apply → gets a structured answer with labels and source.
3. A science-stream bac holder with an average of 13.5 → gets a ranked eligible list. Each Al Aasriya program shows its band and the past years it's based on. ESP programs show as "eligible to sit the exam".
4. A question with no answer in the data → the assistant says so and points to the contact office.
5. In the admin page, change a cutoff from estimate to official → the chat answer updates.

## Order of work (about 4 weeks, *my call*)
1. **Week 1:** Claude researches public sources for the 3 schools and the ministry (priority: past years' admission lists and results), and fills draft catalog/procedure entries with sources. In parallel: project skeleton, database schema, document ingestion, and the rules engine with its unit tests.
2. **Week 2:** Claude agent and its 4 tools; chat UI in Arabic and French with RTL; orientation form.
3. **Week 3:** the user checks the drafted data and the test set; run the evaluation and fix the failures.
4. **Week 4:** minimal admin (view entries, edit a cutoff and its status, approve drafts), prototype banner, demo rehearsal.

**Cut first if late:** admin beyond editing cutoffs and approving drafts → hybrid keyword search (vector-only) → test set down to 20 questions. Never cut: source/status labels and the rules engine.

## Left to the builder
- Exact schema details, chunking strategy, prompt wording, UI layout and styling.
- How to pick documents for ingestion and how to transcribe catalog data (manual entry plus an import from CSV/Excel is fine).
- Hosting for the demo (a local laptop or a small VPS are both fine).
- Project folder name. *Suggestion:* `/home/emin/Documents/AI Projects/student-guide`.

## After approval
1. Create the project folder and save this design as `docs/superpowers/specs/2026-12-02-student-guide-design.md`.
2. Write the step-by-step implementation plan (writing-plans skill) before any code is written.

## Verification
- The evaluation set runs as an automated test (`pytest`), with thresholds on correctness, citation and refusal behaviour.
- Rules-engine unit tests cover eligibility edge cases: wrong series, score exactly on a past cutoff, score between two years' cutoffs, only one year of data, no past results, and exam-based programs.
- Manual run-through of the five-step demo script in both languages, in the browser.

## Amendment 2026-12-03 — rank-based orientation (user decision)

**What research found.** Bac holders are assigned to programs centrally, by the ministry, on etudiants-mesrs.app.
- The ministry publishes each program's past results per **bac series** and per year:
  - the **first and last admitted rank**;
  - the **capacity**;
  - whether the program **filled** (`is_full`).
  This data is on the public page "Données d'orientation" (`/affectations-stats`), served by `GET https://etudiants-mesrs.app/api/affectations/stats/lic/{year}/`. `{year}` = 2026 gives the 2026-2027 intake.
- No school publishes a scoring formula, and there are no last-admitted averages out of 20.
- Ranks are counted **within the bac series**. The series codes are `M, SN, TM, TS, LO, LM, LA`.

**Decision (the user's).** Orientation switches from scores to ranks, matching the ministry's own model. The user authorized Claude to fetch the public stats endpoint. Use is read-only, limited to the covered schools; rows enter as `draft`, with the source.

**What changes in this design:**
- **Student input:** bac series + their **orientation rank in that series**, plus optional interests. Grades are no longer asked for. Students can look their rank up on the ministry platform ("Situer mon rang").
- **`cutoff_history` holds per year and per series:**
  - `last_admitted_rank` (required)
  - `first_admitted_rank`
  - `capacity`
  - `is_full`
  - the usual source, status and basis
- **`admission_rule`:**
  - `accepted_series` = the series that had a capacity in the published years (derived, with a basis).
  - `selection_method = bac_ranking` for ministry-assigned programs.
  - Weights and minimum average are no longer used.
- **Bands (lower rank = better), over the 3 most recent years for the student's series:**
  - A year where the program **did not fill** does not limit: everyone in that series who chose it was admitted.
  - **Not filled in every recent year:** `likely`.
  - **Otherwise:**
    - `likely` if rank ≤ the smallest last-admitted rank among filled years;
    - `unlikely` if every recent year filled and rank > the largest one;
    - `borderline` in between.
  - **One distinct value V, every year filled:** `borderline` within ±max(5, ⌈10% of V⌉) of V (*my call*, the rank analogue of ±0.5/20).
  - No rows for the series → `eligible_no_history`.
  - Exam or application file (ESP) → `eligible_to_apply`, as before.
- **Disclaimer.**
  - FR: `Basé sur les résultats de {years}. Le seuil de cette année dépend des choix des étudiants de cette année.`
  - AR: unchanged.
- **ESP** has no direct bac entry: it is the CNIM exam after a prep cycle or a licence. It stays `eligible_to_apply` with how selection works.

### Amendment 2026-12-03b — unpublished capacities (ruling R19, from the Task 17 review)
- **What the 2025 data shows.** The ministry left most capacities at **0** in 2025 while still placing students. There, 0 means "capacity not published". Its `is_full` (placed ≥ capacity) then carries no information. In 2024, in 2026, and in 2025 rows with a published capacity, `is_full == (placed ≥ capacity)` holds exactly.
- **Storage.** A source capacity of 0 with students placed is stored as `capacity = NULL` and `is_full = NULL`, which means **fill unknown**. The basis says so. The raw JSON stays in `research/mesrs/`.
- **Bands.** A year with unknown fill:
  - limits `likely`: its last rank counts towards the best (smallest) rank;
  - can never by itself make a program `unlikely`, so `rank_worst` is `None` when any used year is unknown or unfilled;
  - is never "filled" for the single-value margin rule.

  Results report `unknown_fill_years` alongside `filled_years` and `unfilled_years`.
- **Accepted series.** A series counts as accepted if it had a published capacity > 0 **or** at least one placed student in the fetched years.
- **Display.** A year with unknown fill shows:
  - FR: `{year} : dernier admis au rang {last_rank} (remplissage non publié)`
  - AR: `{year}: آخر مقبول في الرتبة {last_rank} (لم يُنشر اكتمال المقاعد)`
- **ESP (ruling R18).** ESP gets no bac-orientation rule: bac holders cannot sit the CNIM exam directly. ESP is answered through the chat and the procedures. Demo step 3 shows the UNA and SupNum bands; asking the chat how to reach ESP covers ESP.
