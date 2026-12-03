# Student Guide — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A bilingual (Arabic/French) assistant prototype that answers students' questions about procedures and programs at Al Aasriya, ESP and SupNum, with cited sources, and recommends programs from bac results using past years' admission scores.

**Architecture:** FastAPI backend over Postgres (catalog tables + pgvector chunks). A pure-Python rules engine decides eligibility. A Claude agent answers through 4 tools and never states facts that don't come from tool results. A Next.js front end provides chat, an orientation form and minimal admin pages. Data researched by Claude enters as `draft` and is invisible to students until approved.

**Tech Stack:** Python 3.11+, FastAPI, SQLAlchemy 2, psycopg 3, pgvector, Anthropic SDK, sentence-transformers (BAAI/bge-m3), pypdf, BeautifulSoup, pytest · Next.js (App Router, TypeScript, Tailwind), Playwright · Docker Compose (`pgvector/pgvector:pg16`).

**Spec:** `docs/superpowers/specs/2026-12-02-student-guide-design.md`

## Global Constraints

- Statuses: `draft | official | estimate`. Only `official` and `estimate` are ever visible to students (`VISIBLE_STATUSES = ("official", "estimate")`). An `estimate` row requires a non-empty `basis`.
- Every fact-bearing row carries `source_url`, `verified_on`, `status`, `basis`.
- Facts (deadlines, fees, cutoffs, places) come only from catalog tables via tools, never from the model's own knowledge.
- The orientation ranking may only contain programs the rules engine returned. The backend filters, rather than trusting the prompt.
- Grades are on /20. Bands: `likely` if the score is ≥ the highest of the recent years; `borderline` if it is within [lowest, highest); `unlikely` if it is below the lowest. With a single distinct cutoff value, `borderline` = within ±0.5. Recent years = the 3 most recent.
- Student grades and chat history live only in an in-memory session store (TTL 1 h), never in the database.
- Answer in the language of the question. UI locales `ar` (RTL) and `fr`.
- Banner on every student page. AR: `نموذج أولي — ليست خدمة رسمية`, FR: `Prototype — ce n'est pas un service officiel`. No ministry logos.
- Orientation disclaimer. FR: `Basé sur les résultats de {years}. Le score de cette année dépend des choix des étudiants de cette année.` AR: `استنادًا إلى نتائج {years}. تعتمد عتبة هذا العام على اختيارات طلاب هذا العام.`
- Models: chat and ranking `claude-sonnet-5-5`; eval judge `claude-haiku-5-5`. Both are set in `app/config.py`.
- Never commit `.env`.

## Review Focus

1. **Grades typed as `13,5`, or outside 0–20, or blank.** Commas are accepted as decimals. Values outside the range get a localized 422 message, not a 500. → Task 8 tests.
2. **A required subject grade is missing for some program.** That program gets band `missing_grades`, listing the subjects. The other programs are still evaluated. → Task 2 tests.
3. **A draft row slipping through indirectly.** Examples: an official rule whose cutoff rows are still draft, or an official program at a draft institution. Neither is used, neither is shown. → Task 3 tests.
4. **Re-running the CSV import after rows were approved in admin.** Approved rows are not reset to draft or overwritten unless `--overwrite` is given. → Task 3 tests.
5. **Claude API down or slow.** Chat returns a 503 with a localized "service unavailable" message. Orientation still returns the engine results, with `explanation: null`. → Tasks 7 and 8 tests.

---

## File Structure

```
student-guide/
├── docker-compose.yml               # db: pgvector/pgvector:pg16, port 5433, user/pass/db guide
├── .env.example                     # DATABASE_URL, TEST_DATABASE_URL, ANTHROPIC_API_KEY, ADMIN_API_KEY
├── backend/
│   ├── requirements.txt
│   ├── pytest.ini                   # markers: eval
│   ├── app/
│   │   ├── config.py                # Settings (pydantic-settings)
│   │   ├── main.py                  # FastAPI app, CORS, routers
│   │   ├── sessions.py              # in-memory SessionStore
│   │   ├── db/schema.sql            # all tables, extensions, constraints
│   │   ├── db/models.py             # SQLAlchemy models, engine, session_scope
│   │   ├── db/init_db.py            # python -m app.db.init_db  (applies schema.sql)
│   │   ├── orientation/engine.py    # pure rules engine
│   │   ├── catalog/repository.py    # read-side queries, visibility rules
│   │   ├── catalog/importer.py      # CSV → DB (python -m app.catalog.importer)
│   │   ├── retrieval/text.py        # normalize(), chunk()
│   │   ├── retrieval/embed.py       # Embedder protocol, BgeM3Embedder
│   │   ├── retrieval/ingest.py      # documents → chunks (python -m app.retrieval.ingest)
│   │   ├── retrieval/search.py      # hybrid search
│   │   ├── agent/tools.py           # 4 tools + run_tool
│   │   ├── agent/prompt.py          # system prompt
│   │   ├── agent/brain.py           # tool loop, rank_programs
│   │   └── api/{chat,orientation,admin}.py
│   ├── data/catalog/*.csv           # institutions, programs, admission_rules, cutoff_history, procedures
│   ├── data/documents/              # source files + sources.csv
│   ├── eval/{questions.yaml,judge.py,report.md}
│   └── tests/ (conftest.py with FakeEmbedder + fake Anthropic client, as in whatsapp-agent)
├── frontend/                        # Next.js app
│   ├── src/i18n/{index.ts,messages/ar.json,messages/fr.json}
│   ├── src/lib/api.ts
│   ├── src/components/{PrototypeBanner,StatusBadge,SourceList,ChatWindow,OrientationForm,ResultCard}.tsx
│   ├── src/app/[locale]/{layout,page}.tsx, src/app/[locale]/orientation/page.tsx
│   ├── src/app/admin/{page,cutoffs/page}.tsx
│   └── e2e/*.spec.ts
└── research/{notes-<school>.md, gaps.md}
```

**CSV columns** (shared by Task 3 and Task R). The common tail on every file is `source_url,verified_on,status,basis`. List values use `;` and procedure steps use `|`.
- `institutions.csv`: `code,name_fr,name_ar,city,website,contact_phone,contact_email` + tail
- `programs.csv`: `code,institution_code,name_fr,name_ar,degree_level,duration_years,teaching_language,annual_fee_mru,places,description_fr,description_ar` + tail
- `admission_rules.csv`: `program_code,accepted_series,selection_method,weights,min_average,exam_info_fr,exam_info_ar,application_deadline` + tail
  - `selection_method ∈ bac_ranking|exam|dossier|open`
  - `weights` is written like `moyenne:1;math:2`, where `moyenne` is the general average.
- `cutoff_history.csv`: `program_code,year,bac_series,last_admitted_score` + tail. An empty `bac_series` means the cutoff applies to all series.
- `procedures.csv`: `code,institution_code,name_fr,name_ar,steps_fr,steps_ar,documents_fr,documents_ar,deadline,office_contact` + tail. An empty `institution_code` means a ministry-level procedure.
- `documents/sources.csv`: `file,title,institution_code,language` + tail

---

### Task 1: Project skeleton and database schema

**Files:**
- Create: `docker-compose.yml`, `.env.example`, `.gitignore`, `backend/requirements.txt`, `backend/pytest.ini`, `backend/app/config.py`, `backend/app/db/schema.sql`, `backend/app/db/models.py`, `backend/app/db/init_db.py`, `backend/app/main.py`
- Test: `backend/tests/conftest.py`, `backend/tests/test_schema.py`

**Interfaces:**
- Produces:
  - `settings` with fields `database_url`, `test_database_url`, `anthropic_api_key`, `ai_model="claude-sonnet-5-5"`, `judge_model="claude-haiku-5-5"`, `ai_max_tokens=1500`, `admin_api_key`, `cors_origins="http://localhost:3000"`.
  - Models: `Institution`, `Program`, `AdmissionRule`, `CutoffHistory`, `Procedure`, `Document`, `Chunk`. Each fact table has `id, status, source_url, verified_on (date, nullable), basis`. `Chunk.embedding` is `Vector(1024)`.
  - `engine`, `session_scope()` (context manager), `apply_schema(engine)`.
  - conftest fixture `db` gives a `Session` on `TEST_DATABASE_URL`, with the schema dropped and re-applied for each test.

- [ ] **Step 1:** `git init`. Write `docker-compose.yml` (service `db`, image `pgvector/pgvector:pg16`, port `5433:5432`, POSTGRES_USER/PASSWORD/DB `guide`, plus an init script that also creates `guide_test`). Run `docker compose up -d db`. Expected: `docker compose ps` shows db healthy.
- [ ] **Step 2: Write failing tests** in `tests/test_schema.py`:
  - `test_estimate_requires_basis`: inserting `Program(status="estimate", basis=None)` raises `IntegrityError`.
  - `test_status_must_be_known`: `status="approved"` raises `IntegrityError`.
  - `test_chunk_embedding_dimension`: a `Chunk` with a 1024-float embedding round-trips. A 3-float embedding raises.
- [ ] **Step 3:** Run `cd backend && pytest tests/test_schema.py -v`. Expected: FAIL (no module `app.db.models`).
- [ ] **Step 4:** Write `schema.sql`:
  - `CREATE EXTENSION IF NOT EXISTS vector`.
  - Tables with natural-key uniques: `institution.code`, `program.code`, `admission_rule.program_id` (one rule per program), `cutoff_history(program_id, year, bac_series)`, `procedure.code`, `document.sha256`.
  - On every fact table: `CHECK (status IN ('draft','official','estimate'))` and `CHECK (status <> 'estimate' OR coalesce(basis,'') <> '')`.
  - `chunk.content_norm text` with a GIN index on `to_tsvector('simple', content_norm)`.

  Mirror the tables in `models.py`, write `apply_schema`, and have `init_db.py` call it.
- [ ] **Step 5:** Run `pytest tests/test_schema.py -v`. Expected: 3 passed.
- [ ] **Step 6:** `main.py` exposes `GET /api/health → {"ok": true}`. Check: `uvicorn app.main:app` + `curl localhost:8000/api/health` returns `{"ok":true}`.
- [ ] **Step 7: Commit** `feat: project skeleton, schema with status constraints`.

---

### Task 2: Rules engine (pure, no database)

**Files:**
- Create: `backend/app/orientation/engine.py`
- Test: `backend/tests/test_engine.py`

**Interfaces:**
- Produces:
  - `SelectionMethod(StrEnum)`: `bac_ranking, exam, dossier, open`
  - `Band(StrEnum)`: `likely, borderline, unlikely, eligible_no_history, eligible_to_apply, missing_grades`
  - `@dataclass(frozen=True) Cutoff(year: int, score: float, status: str, bac_series: str | None)`
  - `@dataclass(frozen=True) ProgramRule(program_code: str, accepted_series: frozenset[str], selection_method: SelectionMethod, weights: dict[str, float], min_average: float | None, cutoffs: tuple[Cutoff, ...])`
  - `@dataclass(frozen=True) StudentProfile(bac_series: str, grades: dict[str, float])`. The key `"moyenne"` is the general average. `__post_init__` raises `ValueError` if any grade is outside [0, 20] or if `"moyenne"` is missing.
  - `@dataclass(frozen=True) EligibilityResult(program_code: str, band: Band, score: float | None, years_used: tuple[int, ...], cutoff_min: float | None, cutoff_max: float | None, cutoff_status: str | None, missing_grades: tuple[str, ...])`
  - `compute_score(weights: dict[str, float], grades: dict[str, float]) -> float`: weighted mean, rounded to 2 decimals.
  - `evaluate(profile: StudentProfile, rules: list[ProgramRule], recent_years: int = 3, single_value_margin: float = 0.5) -> list[EligibilityResult]`

- [ ] **Step 1: Write failing tests.** Use a helper `rule(code, series="C;D", method="bac_ranking", weights={"moyenne": 1}, min_avg=None, cutoffs=[(year, score, status, series)])`.
  - `test_wrong_series_excluded`: a series-`LM` student against a `C;D` rule → `[]`.
  - `test_below_min_average_excluded`: moyenne 9.5, `min_avg=10` → `[]`.
  - `test_likely_at_or_above_highest`: cutoffs 2023:12.0, 2024:12.8, 2025:12.4. Score 12.8 → `likely`, `cutoff_min == 12.0`, `cutoff_max == 12.8`, `years_used == (2023, 2024, 2025)`.
  - `test_borderline_between_years`: same cutoffs, score 12.3 → `borderline`.
  - `test_unlikely_below_lowest`: score 11.9 → `unlikely`.
  - `test_exactly_on_lowest_is_borderline`: score 12.0 → `borderline`.
  - `test_single_year_margin`: one cutoff 12.0. Scores 12.5 → `borderline`, 12.51 → `likely`, 11.5 → `borderline`, 11.49 → `unlikely`.
  - `test_only_three_most_recent_years`: cutoffs for 2020–2025 → `years_used == (2023, 2024, 2025)`.
  - `test_series_specific_cutoff_preferred`: in 2025 there is a generic 12.0 and a `D`-specific 13.0. A `D` student uses 13.0 and a `C` student uses 12.0.
  - `test_no_history`: `bac_ranking` with no cutoffs → `eligible_no_history`, `score` is computed.
  - `test_exam_program`: `method="exam"` with cutoffs present → `eligible_to_apply`, `score is None`.
  - `test_missing_subject_grade`: weights `{"moyenne": 1, "math": 2}`, grades without `math` → `missing_grades`, `missing_grades == ("math",)`. Another program in the same call is still evaluated normally.
  - `test_cutoff_status_estimate_if_any_estimate`: one estimate among the used years → `cutoff_status == "estimate"`.
  - `test_ordering`: results ordered likely, borderline, eligible_to_apply, eligible_no_history, unlikely, missing_grades. Within a band, the larger `score - cutoff_max` comes first.
  - `test_grade_out_of_range`: `StudentProfile("C", {"moyenne": 21})` raises `ValueError`.
  - `test_compute_score`: `compute_score({"moyenne": 1, "math": 2}, {"moyenne": 12, "math": 15}) == 14.0`.
- [ ] **Step 2:** Run `pytest tests/test_engine.py -v`. Expected: FAIL (import error).
- [ ] **Step 3:** Implement `engine.py` with the signatures above. Pick cutoffs per year: series-specific first, otherwise generic. Then take the `recent_years` most recent years. If `cutoff_min == cutoff_max`, apply the ±margin rule.
- [ ] **Step 4:** Run `pytest tests/test_engine.py -v`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: orientation rules engine with cutoff-history bands`.

---

### Task 3: Catalog import and visibility-aware repository

**Files:**
- Create: `backend/app/catalog/importer.py`, `backend/app/catalog/repository.py`, `backend/tests/fixtures/catalog/*.csv` (small, invented, all marked status per test need)
- Test: `backend/tests/test_importer.py`, `backend/tests/test_repository.py`

**Interfaces:**
- Consumes: models (Task 1). `ProgramRule`, `Cutoff`, `SelectionMethod` (Task 2).
- Produces:
  - `import_catalog(session, folder: Path, overwrite: bool = False, dry_run: bool = False) -> ImportReport(created: int, updated: int, skipped: int, errors: list[str])`
    - CLI: `python -m app.catalog.importer <folder> [--overwrite] [--dry-run]`.
  - `VISIBLE_STATUSES`
  - `@dataclass ProgramView(code, institution_code, institution_name_fr, institution_name_ar, name_fr, name_ar, degree_level, duration_years, teaching_language, annual_fee_mru, places, description_fr, description_ar, source_url, verified_on, status)`
  - `@dataclass ProcedureView(code, institution_code, name_fr, name_ar, steps_fr: list[str], steps_ar: list[str], documents_fr: list[str], documents_ar: list[str], deadline, office_contact, source_url, verified_on, status)`
  - `load_rules(session) -> list[ProgramRule]`
  - `query_programs(session, institution_code: str | None = None, text: str | None = None, degree_level: str | None = None, limit: int = 20) -> list[ProgramView]`
  - `get_programs(session, codes: list[str]) -> dict[str, ProgramView]`
  - `find_procedures(session, text: str, institution_code: str | None = None) -> list[ProcedureView]`
  - `list_bac_series(session) -> list[str]`
  - `required_grades(session, bac_series: str) -> list[str]`: the union of weight keys over the visible rules that accept that series.

- [ ] **Step 1: Write failing tests**
  - `test_import_creates_rows`: the fixture folder imports with `errors == []`, and the counts match the fixture.
  - `test_import_reports_bad_rows`: an estimate without basis, an unknown `selection_method`, a `program_code` pointing nowhere, and `last_admitted_score="abc"` each appear in `errors` with file and line number. With `dry_run=True` nothing is written.
  - `test_reimport_keeps_approved`: import, set a program's status to `official` in the DB, re-import the same CSV (status `draft`). The row is still `official` and `skipped == 1`. With `overwrite=True` it becomes `draft`.
  - `test_drafts_invisible_everywhere`: draft program, draft procedure → absent from `query_programs` and `find_procedures`.
  - `test_official_rule_ignores_draft_cutoffs`: an official rule with one draft cutoff and one official cutoff → `load_rules` includes only the official cutoff.
  - `test_program_under_draft_institution_hidden`
  - `test_find_procedures_matches_arabic_variants`: a procedure named `التسجيل في الجامعة` is found with the query `التسجيل فى الجامعه`. This needs normalization: use `normalize` from Task 4 and implement Task 4's `text.py` first if it isn't done yet.
  - `test_required_grades`: series `D` → `["math", "moyenne", "svt"]` (sorted) for the fixture.
- [ ] **Step 2:** Run `pytest tests/test_importer.py tests/test_repository.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement the importer:
  - Upsert by natural key. Existing rows whose status ≠ `draft` are skipped unless `overwrite`.
  - Validate enums, numbers, estimate-basis, and foreign codes.
  - Collect errors as `"<file>:<line>: <message>"`.
  - Commit only if there are no errors and it isn't a dry run.
- [ ] **Step 4:** Implement the repository. Every query joins through to the institution and filters each joined row by `VISIBLE_STATUSES`. Text matching compares `normalize()`d strings.
- [ ] **Step 5:** Run the same tests. Expected: all pass.
- [ ] **Step 6: Commit** `feat: CSV catalog import and visibility-aware repository`.

---

### Task 4: Text normalization, embeddings, document ingestion

**Files:**
- Create: `backend/app/retrieval/text.py`, `backend/app/retrieval/embed.py`, `backend/app/retrieval/ingest.py`
- Test: `backend/tests/test_text.py`, `backend/tests/test_ingest.py`. Add `FakeEmbedder` to `conftest.py`: a deterministic 1024-dim vector from token hashes, L2-normalized.

**Interfaces:**
- Produces:
  - `normalize(text: str) -> str`: lowercases, removes Arabic diacritics and tatweel, maps `أإآ→ا`, `ة→ه`, `ى→ي`, strips Latin accents (NFKD), and collapses whitespace.
  - `chunk(text: str, max_chars: int = 1200, overlap: int = 200) -> list[str]`: splits on paragraph boundaries and never splits mid-word.
  - `class Embedder(Protocol): dim: int; def embed(self, texts: list[str]) -> list[list[float]]`
  - `BgeM3Embedder` (sentence-transformers `BAAI/bge-m3`, `normalize_embeddings=True`, `dim=1024`) and `get_embedder()` (cached).
  - `ingest_documents(session, folder: Path, embedder: Embedder) -> IngestReport(ingested: int, skipped: int, errors: list[str])`
    - CLI: `python -m app.retrieval.ingest <folder>`.
    - Reads `sources.csv`. Supports `.pdf` (pypdf), `.txt`/`.md`, and `.html` (BeautifulSoup text).
    - Skips files whose sha256 is already stored. A PDF with no extractable text is reported as an error (`"no text layer (scanned?)"`).

- [ ] **Step 1: Write failing tests**
  - `test_normalize_arabic`: `normalize("التَّسْجِيلُ فى الجامعة") == normalize("التسجيل في الجامعه")`.
  - `test_normalize_french`: `normalize("Inscription  Écoles") == "inscription ecoles"`.
  - `test_chunk_limits`: a 5000-char text gives chunks ≤ 1200 chars, consecutive chunks share overlap text, and no chunk starts mid-word.
  - `test_ingest_txt_and_html`: a fixture folder with one `.txt`, one `.html` and `sources.csv` → `ingested == 2`. Chunks have `content_norm` and 1024-dim embeddings, and the document carries its source fields.
  - `test_ingest_skips_duplicates`: a second run gives `skipped == 2`.
  - `test_ingest_scanned_pdf_reported`: a fixture image-only PDF → one error containing `"no text layer"`.
- [ ] **Step 2:** Run `pytest tests/test_text.py tests/test_ingest.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement the three modules to the signatures above.
- [ ] **Step 4:** Run the tests. Expected: all pass. Then run `python -c "from app.retrieval.embed import get_embedder; print(len(get_embedder().embed(['test'])[0]))"`. Expected: `1024` (downloads the model the first time).
- [ ] **Step 5: Commit** `feat: Arabic/French normalization, chunking, document ingestion`.

---

### Task 5: Hybrid search

**Files:**
- Create: `backend/app/retrieval/search.py`
- Test: `backend/tests/test_search.py`

**Interfaces:**
- Consumes: `normalize`, `Embedder` (Task 4), `VISIBLE_STATUSES` (Task 3).
- Produces:
  - `@dataclass ChunkHit(text: str, document_title: str, institution_code: str | None, source_url: str, verified_on: date | None, status: str, score: float)`
  - `search(session, query: str, embedder: Embedder, k: int = 6, institution_code: str | None = None) -> list[ChunkHit]`
    - Runs two rankings, each top 20: vector cosine (`<=>`) and `ts_rank` of `to_tsvector('simple', content_norm)` against `plainto_tsquery('simple', normalize(query))`.
    - Merges them with reciprocal rank fusion (k=60) and returns the top `k`.
    - Only chunks of visible documents are returned.

- [ ] **Step 1: Write failing tests** (FakeEmbedder; documents ingested in the test):
  - `test_keyword_hit_on_acronym`: the query `"SupNum frais"` returns a chunk containing `SupNum` first.
  - `test_arabic_variant_query`: the query `التسجيل فى الجامعه` finds a chunk written `التسجيل في الجامعة`.
  - `test_draft_documents_excluded`
  - `test_institution_filter`
  - `test_empty_query_returns_empty`
- [ ] **Step 2:** Run `pytest tests/test_search.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement `search`.
- [ ] **Step 4:** Run the tests. Expected: all pass.
- [ ] **Step 5: Commit** `feat: hybrid vector + keyword search`.

---

### Task 6: Agent tools and system prompt

**Files:**
- Create: `backend/app/agent/tools.py`, `backend/app/agent/prompt.py`
- Test: `backend/tests/test_tools.py`

**Interfaces:**
- Consumes: the repository (Task 3), `search` (Task 5), `evaluate` and `StudentProfile` (Task 2).
- Produces:
  - `@dataclass SourceRef(title: str, url: str, status: str, verified_on: str | None)`
  - `@dataclass ToolContext(session, embedder, profile: StudentProfile | None = None, sources: list[SourceRef] = field(default_factory=list), used: list[str] = field(default_factory=list), eligibility: list[EligibilityResult] | None = None)`
  - `TOOLS: list[dict]`, Anthropic tool schemas for:
    - `search_documents(query, institution_code?)`
    - `query_programs(institution_code?, text?, degree_level?)`
    - `check_eligibility(bac_series?, grades?)`: falls back to `ctx.profile` when omitted. If neither is given, it returns an error telling the model to ask for the bac series and grades.
    - `get_procedure(text, institution_code?)`
  - `run_tool(ctx: ToolContext, name: str, tool_input: dict) -> tuple[str, bool]`: returns a JSON string and an `is_error` flag. Every returned fact carries `source_url`, `status` and `verified_on`. Every hit with a source appends a `SourceRef`, deduplicated by url.
  - `build_system(lang_hint: str | None) -> str`. The prompt must state:
    - answer in the question's language;
    - state facts only from tool results and cite them;
    - say when a value is an estimate;
    - if no tool result supports an answer, say so and give the relevant `office_contact`/website from the catalog;
    - for orientation in chat, ask 2–3 short questions about interests before ranking, mention only programs returned by `check_eligibility`, and always include the disclaimer with the years;
    - politely redirect off-topic requests;
    - never claim to be an official ministry service.

- [ ] **Step 1: Write failing tests**
  - `test_query_programs_tool_returns_sources`: the output JSON contains `status` and `source_url`, and `ctx.sources` grows.
  - `test_check_eligibility_uses_session_profile`: with `ctx.profile` set, empty input → results for the visible rules, and `ctx.eligibility` is set.
  - `test_check_eligibility_without_profile_asks`: `is_error is True` and the message mentions the bac series.
  - `test_check_eligibility_bad_grade`: grade 25 → `is_error is True`, with no exception raised.
  - `test_unknown_tool`: `is_error is True`.
  - `test_get_procedure_excludes_drafts`
  - `test_system_prompt_rules`: `build_system("ar")` contains the key sentences (an assert per rule, matching stable phrases defined as constants in `prompt.py`).
- [ ] **Step 2:** Run `pytest tests/test_tools.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement the two modules.
- [ ] **Step 4:** Run the tests. Expected: all pass.
- [ ] **Step 5: Commit** `feat: agent tools with source tracking, system prompt`.

---

### Task 7: Brain, session store, chat API

**Files:**
- Create: `backend/app/agent/brain.py`, `backend/app/sessions.py`, `backend/app/api/chat.py`. Modify `backend/app/main.py` (router).
- Test: `backend/tests/test_brain.py`, `backend/tests/test_chat_api.py`. Add the fake Anthropic client to conftest, following whatsapp-agent's `text_response`/`tool_response` SimpleNamespace pattern, with a scripted queue of responses.

**Interfaces:**
- Consumes: `TOOLS`, `run_tool`, `ToolContext`, `SourceRef`, `build_system` (Task 6).
- Produces:
  - `@dataclass AgentReply(text: str, sources: list[SourceRef], tools_used: list[str])`
  - `class AIUnavailable(Exception)`
  - `Brain(client=None)`
    - `.respond(ctx: ToolContext, history: list[dict], user_message: str) -> AgentReply`: at most 6 tool rounds. Raises `AIUnavailable` on `anthropic.APIError` or timeout (client `timeout=30`, `max_retries=2`).
  - `@dataclass SessionState(history: list[dict], profile: StudentProfile | None, last_seen: float)`
  - `SessionStore(ttl_seconds=3600)` with `.get(session_id) -> SessionState` (creates on miss, purges expired) and `.clear(session_id)`. Module-level singleton `sessions`.
  - `POST /api/chat`
    - Body `ChatIn{session_id: str (8..64 chars), message: str (1..2000 chars), lang: "ar" | "fr" | None}`.
    - Returns `ChatOut{reply: str, sources: list[SourceRef]}`.
    - History keeps the last 20 turns, as text only.

- [ ] **Step 1: Write failing tests**
  - `test_brain_runs_tool_then_answers`: the scripted fake does a `query_programs` tool_use, then text → `reply.text` is the text, `sources` is non-empty, and `tools_used == ["query_programs"]`.
  - `test_brain_stops_after_max_steps`: 7 tool_use responses → empty text and no exception.
  - `test_brain_api_error_raises_unavailable`
  - `test_chat_endpoint_roundtrip`: the response has `reply` and `sources` with `status`. A second message in the same session sends the earlier turns to the fake.
  - `test_chat_ai_down_returns_503_localized`: with `lang="ar"`, the 503 body `detail` is the Arabic unavailable message. With `lang="fr"` it's the French one.
  - `test_session_expiry`: with TTL 0, a new state is created on the next get.
  - `test_message_too_long_422`
- [ ] **Step 2:** Run `pytest tests/test_brain.py tests/test_chat_api.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement. The `Brain` tool loop follows `whatsapp-agent/app/agent/brain.py:respond`.
- [ ] **Step 4:** Run the tests. Expected: all pass.
- [ ] **Step 5: Commit** `feat: agent brain, in-memory sessions, chat endpoint`.

---

### Task 8: Orientation API with filtered LLM ranking

**Files:**
- Create: `backend/app/api/orientation.py`. Modify `backend/app/agent/brain.py` (add `rank_programs`).
- Test: `backend/tests/test_orientation_api.py`

**Interfaces:**
- Consumes: `evaluate` (Task 2), `load_rules`, `get_programs`, `list_bac_series`, `required_grades` (Task 3), `sessions` (Task 7).
- Produces:
  - `Brain.rank_programs(results: list[EligibilityResult], programs: dict[str, ProgramView], interests: str, lang: str) -> Ranking(order: list[str], reasons: dict[str, str])`
    - Asks for JSON `{"order": [...], "reasons": {code: text}}`.
    - Drops codes not in `results`, then appends any result codes missing from `order` in engine order.
  - `GET /api/bac-series → list[str]`
  - `GET /api/required-grades?bac_series=D → list[str]`
  - `POST /api/orientation`
    - Body `OrientationIn{session_id, bac_series, grades: dict[str, str | float], interests: str = "" (≤ 500 chars), lang: "ar" | "fr"}`. Grade strings accept a comma decimal.
    - Returns `OrientationOut{results: list[ResultOut], explanation_available: bool, disclaimer: str}`.
    - `ResultOut` = `ProgramView` fields + `band`, `score`, `years_used`, `cutoff_min`, `cutoff_max`, `cutoff_status`, `missing_grades`, `reason: str | None`.
    - Stores the profile in the session. The `disclaimer` is the Global Constraints text with `{years}` filled in, e.g. `2023–2025` (min–max over all `years_used`). It is empty if no year was used.

- [ ] **Step 1: Write failing tests**
  - `test_orientation_returns_engine_bands`: fixture rules and a profile → bands match `evaluate` for the same inputs.
  - `test_ranking_cannot_add_ineligible_program`: the fake ranker returns `["NOT-ELIGIBLE", "B", "A"]` → result codes are `["B", "A", …]`, `NOT-ELIGIBLE` is absent, and the count equals the engine count.
  - `test_ranking_missing_codes_appended`
  - `test_comma_decimal_accepted`: `"13,5"` is parsed as 13.5.
  - `test_grade_out_of_range_422_localized`: `"21"` gives a 422 with the French message when `lang="fr"`.
  - `test_ai_down_still_returns_results`: with the ranker raising `AIUnavailable` → 200, engine order kept, every `reason is None`, `explanation_available is False`.
  - `test_profile_saved_in_session_for_chat`: after orientation, `check_eligibility` with no input in chat uses that profile.
  - `test_disclaimer_years`: cutoffs 2023–2025 → the FR disclaimer contains `2023–2025`.
  - `test_required_grades_endpoint`
- [ ] **Step 2:** Run `pytest tests/test_orientation_api.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the tests. Expected: all pass.
- [ ] **Step 5: Commit** `feat: orientation endpoint with engine-bounded ranking`.

---

### Task 9: Admin API

**Files:**
- Create: `backend/app/api/admin.py`
- Test: `backend/tests/test_admin_api.py`

**Interfaces:**
- Produces (all of these require the header `X-Admin-Key == settings.admin_api_key`, otherwise 401):
  - `GET /api/admin/entries?table=<t>&status=<s>`, where `t ∈ institutions|programs|admission_rules|cutoffs|procedures|documents`. Returns rows with `id`, a short `label`, the fact fields and the source fields.
  - `PATCH /api/admin/<t>/<id>`, body `{status?, basis?, last_admitted_score?, source_url?}`.
    - `last_admitted_score` is only allowed for `cutoffs`.
    - Moving to `official` or `estimate` sets `verified_on = today`.
    - Estimate without basis → 422 with the message.
    - Returns the updated row.

- [ ] **Step 1: Write failing tests**
  - `test_requires_key`
  - `test_list_drafts`
  - `test_approve_sets_verified_on`
  - `test_estimate_without_basis_422`
  - `test_edit_cutoff_score_and_status_changes_orientation`: change a cutoff from estimate 13.0 to official 12.0 → the next `POST /api/orientation` shows `cutoff_status == "official"` and a different band. This is demo step 5.
  - `test_unknown_table_404`
  - `test_score_field_rejected_on_programs`
- [ ] **Step 2:** Run `pytest tests/test_admin_api.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement with a whitelist map from table name to (model, editable fields).
- [ ] **Step 4:** Run the tests. Expected: all pass. Then run the full suite `pytest`. Expected: all pass (the eval suite is skipped).
- [ ] **Step 5: Commit** `feat: admin API for review and approval`.

---

### Task 10: Front end — shell, i18n/RTL, banner, chat page

**Files:**
- Create: the Next.js app in `frontend/` (`npx create-next-app@latest frontend --ts --tailwind --app --src-dir`), `src/i18n/index.ts`, `src/i18n/messages/{ar,fr}.json`, `src/lib/api.ts`, `src/components/{PrototypeBanner,StatusBadge,SourceList,ChatWindow}.tsx`, `src/app/[locale]/layout.tsx`, `src/app/[locale]/page.tsx`, `src/app/page.tsx` (redirect to `/ar`)
- Test: `frontend/e2e/chat.spec.ts` (Playwright, API mocked with `page.route`)

**Interfaces:**
- Consumes: `POST /api/chat` (Task 7).
- Produces:
  - `getMessages(locale: "ar" | "fr")`
  - `api.chat(sessionId, message, lang)`, `api.orientation(...)`, `api.bacSeries()`, `api.requiredGrades(series)`
  - `sessionId` kept in `sessionStorage` (crypto.randomUUID)
  - `<StatusBadge status verifiedOn />` shows "Officiel/رسمي" or "Estimation/تقدير" with the date.
  - A locale switcher in the header.

- [ ] **Step 1: Write failing e2e tests**
  - `/ar has rtl and banner`: `html[dir=rtl][lang=ar]` and the exact AR banner text are visible.
  - `/fr has ltr and banner`
  - `chat shows reply with sources and badges`: the mocked reply has one `estimate` source → the badge text `Estimation` and the link href are shown.
  - `chat shows unavailable message on 503`
  - `locale switch keeps page`
- [ ] **Step 2:** Run `cd frontend && npx playwright test e2e/chat.spec.ts`. Expected: FAIL.
- [ ] **Step 3:** Implement. Use Tailwind logical properties (`ms-`/`me-`, `ps-`/`pe-`) so the layout mirrors in RTL. Use an Arabic-capable font (Noto Naskh Arabic / Noto Sans via `next/font`).
- [ ] **Step 4:** Run the e2e tests. Expected: all pass.
- [ ] **Step 5: Commit** `feat: bilingual RTL shell and chat page`.

---

### Task 11: Front end — orientation page

**Files:**
- Create: `src/app/[locale]/orientation/page.tsx`, `src/components/{OrientationForm,ResultCard}.tsx`. Add a nav link in the layout.
- Test: `frontend/e2e/orientation.spec.ts`

**Interfaces:**
- Consumes: `GET /api/bac-series`, `GET /api/required-grades`, `POST /api/orientation` (Task 8).

- [ ] **Step 1: Write failing e2e tests**
  - `form asks only required grades`: choosing series `D` (mocked `required-grades → ["moyenne","math","svt"]`) shows exactly those 3 inputs.
  - `results render bands, years and disclaimer`: the mocked result shows a `likely` card with `2023–2025` and an estimate badge, an `eligible_to_apply` card with no band chip, and the disclaimer text.
  - `missing_grades card lists subjects`
  - `422 shows localized error under the field`
  - `results without explanation still render`: all `reason: null` → cards render and there is no empty-reason placeholder.
- [ ] **Step 2:** Run `npx playwright test e2e/orientation.spec.ts`. Expected: FAIL.
- [ ] **Step 3:** Implement. The card shows the program name in the locale, the institution, the band chip, "your score X / past cutoffs min–max", the status badge, the reason, and the source link.
- [ ] **Step 4:** Run the e2e tests. Expected: all pass.
- [ ] **Step 5: Commit** `feat: orientation page`.

---

### Task 12: Front end — minimal admin

**Files:**
- Create: `src/app/admin/page.tsx` (drafts per table, approve as official / as estimate with a basis input), `src/app/admin/cutoffs/page.tsx` (editable score + status), `src/app/admin/layout.tsx` (admin key prompt kept in `sessionStorage`, French UI)
- Test: `frontend/e2e/admin.spec.ts`

**Interfaces:**
- Consumes: the admin API (Task 9).

- [ ] **Step 1: Write failing e2e tests**
  - `asks for key and lists drafts`
  - `approve as estimate requires basis`: the button is disabled while the basis is empty.
  - `edit cutoff sends PATCH with score and status`
- [ ] **Step 2:** Run `npx playwright test e2e/admin.spec.ts`. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the e2e tests. Expected: all pass.
- [ ] **Step 5: Commit** `feat: minimal admin pages`.

---

### Task R: Research and draft the data (parallel track; can start right after Task 3)

This is not code. Claude does the research and the user checks every row.

**Files:**
- Create: `backend/data/catalog/*.csv`, `backend/data/documents/*` + `sources.csv`, `research/notes-una.md`, `research/notes-esp.md`, `research/notes-supnum.md`, `research/notes-ministry.md`, `research/gaps.md`

- [ ] **Step 1:** For each school (Al Aasriya, ESP, SupNum) and the ministry, search public sources in French and Arabic: official sites, published orientation and admission lists, communiqués, registration notices and fee announcements. Priority order: (1) past years' admission results per program and series; (2) accepted bac series and score formulas; (3) selection method (confirm SupNum's); (4) programs; (5) procedures (first-year registration, scholarships, diploma equivalence, re-registration); (6) fees and deadlines. Write findings with URLs into `research/notes-<school>.md`.
- [ ] **Step 2:** Fill the CSVs.
  - Every row has `status=draft` and a real `source_url`.
  - Numbers are copied as published, never computed or guessed.
  - Anything not found stays empty and goes into `research/gaps.md` as one line per gap (what is missing, where it was looked for).
  - Save the source documents (PDF/HTML/text) into `data/documents/` with `sources.csv`.
- [ ] **Step 3:** Run `cd backend && python -m app.catalog.importer data/catalog --dry-run`. Expected: `errors: []`. Then run the real import and `python -m app.retrieval.ingest data/documents`. Expected: no errors, except scanned PDFs, which are listed in `gaps.md` for manual transcription.
- [ ] **Step 4:** Hand over to the user for review: a summary of counts per school, the gaps list, and the questions for local knowledge. The user approves rows in the admin (Task 12), or with the API before Task 12 exists.
- [ ] **Step 5: Commit** `data: draft catalog and documents for UNA, ESP, SupNum`.

---

### Task 13: Evaluation set and runner

**Files:**
- Create: `backend/eval/questions.yaml`, `backend/eval/judge.py`, `backend/tests/test_eval.py`; `backend/eval/report.md` is generated.

**Interfaces:**
- Consumes: the chat and orientation endpoints (Tasks 7, 8) on the real DB, with approved data only.
- Produces:
  - `questions.yaml` items: `{id, lang: ar|fr, kind: fact|procedure|orientation|unanswerable, question, expected_answer, expected_source_contains, profile?}`. About 30 items with roughly equal AR and FR, at least 5 `unanswerable`, at least 5 `orientation` and 3 Hassaniya-phrased.
  - `judge(question, expected_answer, reply, client) -> Verdict(correct: bool, refused: bool, note: str)` using `settings.judge_model`.

- [ ] **Step 1:** Draft `questions.yaml` from the approved data only, then hand it to the user to check the expected answers. Commit only after the user confirms.
- [ ] **Step 2: Write `test_eval.py`**, marked `@pytest.mark.eval` and skipped unless `RUN_EVAL=1`. It asserts:
  - correct ≥ 85% of answerable items;
  - every answered item has ≥ 1 source with `expected_source_contains` among the source URLs;
  - 100% of `unanswerable` items have `refused == True`;
  - 0 orientation results whose code is outside `evaluate()` for the same profile.

  It writes `eval/report.md` with a per-item table and totals.
- [ ] **Step 3:** Run `RUN_EVAL=1 pytest tests/test_eval.py -v`. Fix failures in the prompt, tools or data, never by changing the expected answers without the user's agreement. Expected: pass.
- [ ] **Step 4: Commit** `test: evaluation set and runner, report`.

---

### Task 14: Demo readiness

**Files:**
- Create: `README.md` (setup, data workflow, demo script), `scripts/demo_check.sh`

- [ ] **Step 1:** Write `README.md`:
  - `docker compose up -d db`
  - `python -m app.db.init_db`, then the importer, then ingest
  - `uvicorn app.main:app`, then `npm run dev`
  - the data workflow (research → draft → admin approval)
  - the 5-step demo script from the spec
- [ ] **Step 2:** `scripts/demo_check.sh` runs `pytest` (backend), `npx playwright test` (frontend) and `RUN_EVAL=1 pytest tests/test_eval.py`. Expected: all green.
- [ ] **Step 3:** Walk through the 5-step demo manually in the browser, in AR and FR. For each step, check: the banner is visible, the sources are linked, estimates are labelled, and the year disclaimer is shown. Note any issue and fix it before the rehearsal.
- [ ] **Step 4: Commit** `docs: README and demo check`.

---

## Cut order if late (from spec)

1. Task 12 reduced to the drafts list + approve only. The cutoffs page is replaced by the API.
2. Task 5 becomes vector-only: drop the FTS ranking and RRF, and keep the tests that don't depend on keywords.
3. Task 13 set shrinks to 20 questions.

Never cut: status/source labels, Task 2, Task 3's visibility rules.

---

## Amendment A — rank-based orientation (spec amendment 2026-12-03)

These tasks replace the score-based orientation path. They supersede the following, wherever they conflict:
- Task 2: the grade/score interfaces;
- Task 3: the `admission_rules`/`cutoff_history` CSV columns, and `required_grades`;
- Task 8: `grades` input, `/api/required-grades`, the `score`/`cutoff_*`/`missing_grades` fields;
- Task 11: the grade inputs;
- Task 12: the cutoffs page's score field;
- Review Focus items 1–2.

**Global Constraint change.** The FR disclaimer becomes `Basé sur les résultats de {years}. Le seuil de cette année dépend des choix des étudiants de cette année.` The AR disclaimer is unchanged.

**Removed (no dead paths left behind):**
- `compute_score`
- `Band.missing_grades`
- `StudentProfile.grades`
- `/api/required-grades`
- `repository.required_grades`
- the grade parser, which is replaced by a rank parser

### Task 15: Backend — rank model (schema, engine, import, API, tools)

**Files:**
- Modify:
  - `backend/app/db/schema.sql`
  - `backend/app/db/models.py`
  - `backend/app/orientation/engine.py`
  - `backend/app/orientation/grades.py` → rename to `backend/app/orientation/rank.py`
  - `backend/app/catalog/importer.py`
  - `backend/app/catalog/repository.py`
  - `backend/app/api/orientation.py`
  - `backend/app/agent/tools.py`
  - `backend/app/agent/prompt.py`
  - `backend/app/api/admin.py` (cutoff editable fields)
  - `backend/eval/judge.py` (orientation `profile` shape)
  - `backend/tests/test_eval.py`
  - affected tests and fixtures
- Data: change the headers of `backend/data/catalog/admission_rules.csv` and `cutoff_history.csv`. Both are currently header-only.

**Interfaces (Produces):**
- **Schema.**
  - `cutoff_history`:
    - drop `last_admitted_score`;
    - add `last_admitted_rank integer NOT NULL CHECK (> 0)`, `first_admitted_rank integer NULL CHECK (> 0)`, `capacity integer NULL CHECK (>= 0)`, `is_full boolean NOT NULL`;
    - `bac_series` becomes `NOT NULL`;
    - CHECK `first_admitted_rank IS NULL OR first_admitted_rank <= last_admitted_rank`.
  - `admission_rule`: `weights` and `min_average` are dropped.
- **CSV headers.**
  - `cutoff_history.csv`: `program_code,year,bac_series,first_admitted_rank,last_admitted_rank,capacity,is_full,source_url,verified_on,status,basis`. `is_full` is `true` or `false`.
  - `admission_rules.csv`: `program_code,accepted_series,selection_method,exam_info_fr,exam_info_ar,application_deadline,source_url,verified_on,status,basis`. `accepted_series` is `;`-separated.
- **Engine types and functions.**
  - `Cutoff(year: int, bac_series: str, last_rank: int, is_full: bool, status: str, first_rank: int | None = None, capacity: int | None = None, source_url: str | None = None, verified_on: date | None = None)`
  - `ProgramRule(program_code, accepted_series: frozenset[str], selection_method, cutoffs: tuple[Cutoff, ...])`
  - `StudentProfile(bac_series: str, rank: int)`. `__post_init__` raises `ValueError` if `rank < 1`.
  - `EligibilityResult(program_code, band, rank: int | None, years_used, filled_years, unfilled_years, rank_best: int | None, rank_worst: int | None, cutoff_status, cutoffs_used)`
    - `rank_best` = the smallest last rank among filled years.
    - `rank_worst` = the largest last rank among filled years, or `None` if any used year was not filled.
  - `evaluate(profile, rules, recent_years=3, single_value_margin_pct=0.10, single_value_margin_min=5)`
    - Bands follow the spec amendment.
    - Order: likely, borderline, eligible_to_apply, eligible_no_history, unlikely.
    - Within a band, ascending `rank − rank_best`, with `rank_best is None` first.
- **Rank parser.** `parse_rank(value) -> int` accepts `"1234"`, `"1 234"` and `1234`. It rejects bool, None, blank, non-integers and values < 1 with `ValueError`.
- **Repository.** `load_rules(session)` builds the new `Cutoff`s, using only visible rows and the existing visibility rules. `list_bac_series` returns the union of `accepted_series` in visible rules.
- **API.**
  - `POST /api/orientation` body: `OrientationIn{session_id, bac_series, rank: str | int, interests: str = "", lang}`.
  - Each `ResultOut` carries `band, rank, years_used, filled_years, unfilled_years, rank_best, rank_worst, cutoff_status, cutoffs` (per-year `{year, last_rank, first_rank, capacity, is_full, status, source_url}`), `reason`.
  - An invalid rank gives a localized 422:
    - FR: `Le rang doit être un nombre entier supérieur ou égal à 1.`
    - AR: `يجب أن تكون الرتبة عددًا صحيحًا أكبر من أو يساوي 1.`
- **Tools.** The `check_eligibility` tool input is `{bac_series, rank}`. When omitted, the session profile is used. Each cutoff is cited with its own source, as before.
- **Prompt.** Mentions rank, not grades. Says a lower rank is better, and that a year where the program did not fill means every applicant of that series was admitted.

- [ ] **Step 1: Failing engine tests** (`tests/test_engine.py`, rewritten for ranks). Helper: `rule(code, series="M;SN", method="bac_ranking", cutoffs=[(year, series, last_rank, is_full, status)])`.
  - `test_wrong_series_excluded`: an LO student against an `M;SN` rule → `[]`.
  - Filled years 2024:400, 2025:450, 2026:445, series SN:
    - rank 400 → `likely` (rank_best 400, rank_worst 450);
    - rank 420 → `borderline`;
    - rank 450 → `borderline`;
    - rank 451 → `unlikely`.
  - `test_unfilled_year_not_limiting`: 2025 filled at 300, 2026 not filled at 500.
    - rank 300 → `likely`; rank 301 → `borderline`; rank 5000 → `borderline`. It is never `unlikely`.
    - `rank_worst is None`, `unfilled_years == (2026,)`.
  - `test_never_filled_is_likely`: every year is unfilled → rank 99999 → `likely`.
  - `test_single_value_margin`: one filled year at 445, so the margin is max(5, ⌈44.5⌉) = 45.
    - 400 → `borderline`; 399 → `likely`; 490 → `borderline`; 491 → `unlikely`.
    - Small value 12 (margin 5): 17 → `borderline`; 18 → `unlikely`; 6 → `likely`.
  - `test_only_three_most_recent_years`
  - `test_series_specific_only`: cutoffs for M only, SN student → `eligible_no_history`.
  - `test_exam_program_eligible_to_apply`
  - `test_cutoff_status_estimate_if_any_estimate`
  - `test_ordering`
  - `test_rank_must_be_positive`: `StudentProfile("SN", 0)` raises.
  - `test_parse_rank`: `"1 234"` → 1234. `"12.5"`, `"0"`, `""` and `True` raise.
- [ ] **Step 2:** Run the tests and confirm they fail. Then implement the engine and parser.
- [ ] **Step 3:** Schema, models, importer and repository.
  - Update `test_schema.py`, `test_importer.py` and `test_repository.py`. The fixture CSVs use the new headers.
  - Keep every existing visibility and overwrite test, adapted to the new columns.
  - New importer tests: `is_full` must be `true`/`false` (anything else is a row error); `first_admitted_rank > last_admitted_rank` is a row error.
- [ ] **Step 4:** Orientation API, tools, prompt, admin editable cutoff fields (`last_admitted_rank`, `first_admitted_rank`, `capacity`, `is_full`, `status`, `basis`, `source_url`) and the eval profile shape `{bac_series, rank}`.
  - Update `test_orientation_api.py`: replace the grade tests with `test_rank_with_space_accepted` and `test_rank_invalid_422_localized` (FR and AR).
  - Update `test_tools.py`, `test_admin_api.py` and `test_eval_runner.py`.
- [ ] **Step 5:** Run the full backend suite and confirm it all passes. Grep for leftover `grade`, `score`, `weights`, `min_average`, `missing_grades` and `required_grades` in `backend/app` and `backend/tests`. Nothing may remain except English prose unrelated to orientation.
- [ ] **Step 6: Commit** `feat: rank-based orientation (ministry published ranks)`.

### Task 16: Front end — rank-based orientation and admin cutoffs

**Files:**
- Modify:
  - `frontend/src/components/OrientationForm.tsx`
  - `frontend/src/components/ResultCard.tsx`
  - `frontend/src/app/[locale]/orientation/page.tsx`
  - `frontend/src/app/admin/cutoffs/page.tsx`
  - `frontend/src/lib/api.ts`
  - `frontend/src/lib/adminApi.ts`
  - `frontend/src/i18n/messages/{fr,ar}.json`
  - `frontend/e2e/orientation.spec.ts`
  - `frontend/e2e/admin.spec.ts`

**Interfaces:** consumes Task 15's API shapes exactly.

- [ ] **Step 1: Form.**
  - Fields: a bac-series select from `GET /api/bac-series`, a rank number input (integer ≥ 1) and optional interests. Remove the grade inputs and the required-grades fetch.
  - Hint text:
    - FR: `Votre rang dans votre série, tel qu'affiché sur la plateforme d'orientation du ministère.`
    - AR: `رتبتك في شعبتك كما تظهر في منصة التوجيه التابعة للوزارة.`
  - Series labels: `M` Mathématiques / الرياضيات, `SN` Sciences naturelles / العلوم الطبيعية, `TM` Filière technique / الشعبة التقنية, `TS` Génie électrique / الهندسة الكهربائية, `LO` Lettres originales / الآداب الأصلية, `LM` Lettres modernes / الآداب العصرية, `LA` Langues / اللغات.
- [ ] **Step 2: Result card.**
  - Show one row per year used.
  - A filled year:
    - FR: `{year} : dernier admis au rang {last_rank} (complet)`
    - AR: `{year}: آخر مقبول في الرتبة {last_rank} (مكتمل)`
  - A year that did not fill:
    - FR: `{year} : places non remplies — tous les candidats de la série admis`
    - AR: `{year}: لم تكتمل المقاعد — قُبل جميع مترشحي الشعبة`
  - Each row has its status badge and source link, as in the per-year rows from R12. Keep the band labels and the disclaimer.
- [ ] **Step 3: Admin cutoffs page.**
  - Edit `last_admitted_rank`, `first_admitted_rank`, `capacity`, `is_full` (checkbox), `status` and `basis`.
  - Keep the R10 rule (approval needs an http(s) source) and the R11 rule (`blocked_by`).
- [ ] **Step 4: e2e.**
  - Update the orientation specs: series + rank → bands; an invalid rank → localized error; unfilled-year text; RTL in AR.
  - Update the admin cutoffs spec.
  - Run `npm run build` and `npx playwright test`; all must pass.
- [ ] **Step 5: Commit** `feat(frontend): rank-based orientation form and results`.

### Task 17: Ministry rank data → catalog CSVs

**Files:**
- Create:
  - `research/mesrs/lic_{2024,2025,2026}.json`: the raw public responses, already downloaded to the scratchpad by the controller.
  - `backend/app/catalog/mesrs.py`: a converter CLI.
  - `backend/tests/test_mesrs.py`
  - `backend/data/catalog/mesrs_program_map.csv`
- Modify:
  - `backend/data/catalog/cutoff_history.csv`
  - `backend/data/catalog/admission_rules.csv`
  - `backend/data/catalog/programs.csv`: only to add ministry programs missing from the catalog, and to add official AR/FR names where ours are flagged R13.
  - `research/notes-ministry.md`

**Interfaces:**
- Consumes the Task 15 CSV headers.
- `python -m app.catalog.mesrs <json_dir> --map data/catalog/mesrs_program_map.csv --out data/catalog/ [--verified-on 2026-12-03]`
  - It rewrites `cutoff_history.csv` and the `bac_ranking` rows of `admission_rules.csv` from the JSON.
  - It is deterministic and idempotent.
- `mesrs_program_map.csv`: `program_code,mesrs_degree_code,match_basis`. One row per catalog program that appears in the ministry data. `match_basis` says why the match is right (identical names, same faculty).
- **Each `cutoff_history` row:**
  - one per (program, year, series) from `ranks[]`;
  - `year` = the start year of `academic_year` (2026-2027 → 2026);
  - `status=draft`, `source_url=https://etudiants-mesrs.app/affectations-stats`;
  - `basis="API publique /api/affectations/stats/lic/{param}/ consultée le {verified_on} ; capacité {capacity}, {n} orientés"`.
- **Each `admission_rules` row:**
  - `accepted_series` = the sorted union of series with `capacity > 0` across the fetched years;
  - `selection_method=bac_ranking`, `status=draft`;
  - its basis names the years.
- **ESP:** its programs keep `exam`. The converter never touches non-mapped programs.

- [ ] **Step 1: Converter tests**, with a small JSON fixture:
  - the mapping is applied;
  - an unmapped degree is skipped and reported;
  - `is_full` and ranks are copied exactly;
  - the year is derived from `academic_year`;
  - `accepted_series` union, ignoring capacity 0;
  - the output is idempotent (byte-identical on a second run);
  - the importer's dry run accepts the output.
- [ ] **Step 2: Mapping.** Build `mesrs_program_map.csv` for every UNA (`university_code` UNKC) and SupNum degree in the 2026 file. Match by name and faculty.
  - Where the ministry lists a program the catalog lacks, add it to `programs.csv` as `draft`, with ministry names (AR/FR), `source_url=https://etudiants-mesrs.app/affectations-stats` and a basis.
  - Where a catalog program is flagged `TRADUCTION À VÉRIFIER (R13)` and the ministry gives the official name, use the ministry name, cite it, and drop the flag.
  - Never guess a match. If unsure, leave it unmapped and list it in the report.
- [ ] **Step 3:** Run the converter, then the importer dry run, then the real import with `--overwrite` (the rows are draft). Report the counts per school and per year.
- [ ] **Step 4: Commit** `data: ministry published ranks 2024–2026 for UNA and SupNum (draft)`.
