# Student guide (prototype)

> **Prototype — not an official service.** A bilingual (Arabic/French) student-guidance
> assistant built to pitch to the Mauritanian Ministry of Higher Education. It carries no
> ministry logos or branding. Figures marked "estimate" are not official.

Stack: FastAPI backend (`backend/`), Next.js 15 frontend (`frontend/`), Postgres + pgvector
(Docker), Claude for answers, BAAI/bge-m3 embeddings run locally.

## Requirements

Docker, Python 3.11+, Node 18.18 or newer (Next.js 15), an Anthropic API key or an OpenRouter key.

## Setup (top to bottom)

### 1. Database

```bash
docker compose up -d db
```

Container `student-guide-db`, Postgres with pgvector, on host port **5434** (5433 is taken by
another project on this machine). Databases: `guide` (dev) and `guide_test` (tests).
Credentials: `guide` / `guide`.

### 2. Backend environment

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu   # optional: CPU torch, skips the multi-GB CUDA download
pip install -r requirements.txt
cp ../.env.example .env      # .env must live in backend/
```

`app/config.py` reads `.env` **relative to the current working directory**, so always start
the backend (and every `python -m app...` command below) from `backend/`. `.env` is
git-ignored; never commit it. Edit it and set:

- `ANTHROPIC_API_KEY`: your key. An Anthropic key (`sk-ant-...`) calls Anthropic directly. An
  OpenRouter key (`sk-or-...`) is recognised by its prefix and goes through OpenRouter's
  Anthropic-compatible API (`app/agent/gateway.py`): same models under OpenRouter's names
  (`anthropic/claude-sonnet-5.5`), routing pinned to Anthropic as provider, and no Anthropic
  server-side fallback beta. Nothing else to set.
- `ADMIN_API_KEY`: any secret other than the placeholder `change-me` (the admin API rejects it).

Defaults already match the Docker setup (`DATABASE_URL`, `TEST_DATABASE_URL`,
`CORS_ORIGINS=http://localhost:3001`).

### 3. Create the schema (once)

```bash
python -m app.db.init_db       # from backend/
```

**Run this once only.** `apply_schema` is not idempotent: on a database that already has the
tables it fails. To start over, recreate the DB (`docker compose down -v` deletes the volume,
so only do that on purpose, and **back up first**: see [Backups](#backups)).

### 4. Import the catalog

The catalog CSVs are in `backend/data/catalog/`: `institutions.csv`, `programs.csv`,
`admission_rules.csv`, `cutoff_history.csv`, `procedures.csv` (plus `mesrs_program_map.csv`,
used by the converter below). From `backend/`:

```bash
python -m app.catalog.importer data/catalog --dry-run      # validate only, writes nothing
python -m app.catalog.importer data/catalog                # import; new rows as in the CSV (draft)
```

Rows upsert by natural key (code, or program + year + series for cutoffs). Approvals made in
`/admin` live **only in the database**, so the importer protects them:

- Without `--overwrite`, a row that is already approved (`official` or `estimate`) is left as
  it is and counted as skipped.
- With `--overwrite`, approved rows take the CSV values **only if the CSV keeps their status**.
  If the CSV would change the status of any approved row (for example `official` back to
  `draft`), the import is refused: nothing is written, and the rows are listed.
- To reset those approvals anyway, back up first (`scripts/backup_db.sh`), then add
  `--reset-approved` (only accepted together with `--overwrite`):

  ```bash
  python -m app.catalog.importer data/catalog --overwrite                     # keeps approvals
  python -m app.catalog.importer data/catalog --overwrite --reset-approved    # resets them
  ```

#### Ministry ranks converter

`cutoff_history.csv` and the `bac_ranking` rows of `admission_rules.csv` are generated from
the ministry's public orientation stats (saved as `research/mesrs/lic_{year}.json`). From
`backend/`:

```bash
python -m app.catalog.mesrs ../research/mesrs --map data/catalog/mesrs_program_map.csv \
    --out data/catalog/ --verified-on YYYY-MM-DD
```

`--verified-on` is the date the JSON files were fetched (required, so a re-run never claims a
fetch it did not do). Then run the importer dry run and the import above.

Caveat (ruling R19): in 2025 the ministry left most capacities at 0 while still placing
students. Such a row is stored with capacity and `is_full` empty, meaning **fill unknown**:
the year counts towards the best (smallest) last-admitted rank, but never makes a program
"unlikely" on its own, and the student sees "remplissage non publié".

### 5. Ingest documents

```bash
python -m app.retrieval.ingest data/documents     # from backend/
```

The folder needs a `sources.csv` (columns: `file,title,institution_code,language,source_url,
verified_on,status,basis`) next to the files (`.pdf`, `.txt`, `.md`, `.html`). The first run
downloads the BAAI/bge-m3 embedding model (~2.3 GB). On a slow network try
`HF_HUB_DISABLE_XET=1 python -m app.retrieval.ingest data/documents`.

### 6. Run backend and frontend

```bash
cd backend && source .venv/bin/activate
uvicorn app.main:app --port 8000        # http://localhost:8000
```

Once the model is downloaded, start the backend with `HF_HUB_OFFLINE=1` (for the demo too),
so it never tries the network for it. The backend loads the model in the background at
startup; until it is loaded (or if it is missing) the chat still answers from the catalog
and says document search is unavailable.

```bash
cd frontend
npm install
cp .env.local.example .env.local        # NEXT_PUBLIC_API_URL, default http://localhost:8000
npm run dev                             # http://localhost:3001
```

The frontend finds the backend through `NEXT_PUBLIC_API_URL` in `frontend/.env.local`
(default `http://localhost:8000`). The backend allows CORS from `http://localhost:3001`.

Pages: `/` redirects to `/ar`; `/fr` is the French version; `/admin` is the admin
(`/admin/cutoffs` edits cutoffs). **The admin key is typed into the `/admin` page** (field
"Clé d'administration"): enter the `ADMIN_API_KEY` from `backend/.env`. The page keeps it for
the browser tab and sends it in the `X-Admin-Key` header.

A chat turn has a 60 s budget on the backend (then a localized "service unavailable"); the
browser gives up after 70 s with the same message.

## Data workflow

1. Claude researches public sources and writes CSV rows.
2. The importer loads them as `draft`.
3. A person checks each row and approves it in `/admin`. An approval needs an http(s) source
   URL; an `estimate` also needs a written basis.
4. Only `official` and `estimate` rows are shown to students (estimates are labelled).

Nothing is shown to students until it has been approved this way. The approver sees each
row's facts (names, fees, places, steps, documents, deadlines, accepted series...) next to the
approve buttons.

## Backups

Approvals exist only in the database (`guide`), not in the CSVs. **Back up before any reset**:
a re-import with `--reset-approved`, a schema change, `docker compose down -v`.

```bash
scripts/backup_db.sh                                   # -> backups/guide-YYYYMMDD-HHMMSS.dump
scripts/restore_db.sh backups/guide-YYYYMMDD-HHMMSS.dump --yes
```

Both use `pg_dump` / `pg_restore` (custom format) through `docker exec student-guide-db` and
touch no other container. `backups/` is git-ignored. The restore replaces the database's
content in one transaction and first takes a safety backup of the current state.
`DB_NAME=guide_test` targets the test database instead.

## Tests

```bash
cd backend && pytest                    # needs the db container up
cd frontend && npx playwright install chromium   # once
cd frontend && npx playwright test      # Playwright 1.48.2; API calls are mocked
```

Evaluation (real model, needs approved data and a filled `backend/eval/questions.yaml`,
which stays empty until the data is approved):

```bash
cd backend
EVAL_DATABASE_URL=postgresql+psycopg://guide:guide@localhost:5434/guide \
EVAL_ANTHROPIC_API_KEY=sk-... RUN_EVAL=1 pytest tests/test_eval.py   # sk-ant-... or sk-or-...
```

It writes `backend/eval/report.md`. One command for all three:

```bash
scripts/demo_check.sh
```

It runs backend pytest, then Playwright, then the eval only if `EVAL_DATABASE_URL` is set
(otherwise it prints `SKIPPED` and still succeeds). The eval also needs
`EVAL_ANTHROPIC_API_KEY`. It does not start or stop containers. The report says PASS only if
it graded answerable and unanswerable questions.

## Demo script

Run it in both Arabic and French, with the prototype banner visible. It needs approved data
(nothing is shown to students before approval) and the backend started with
`HF_HUB_OFFLINE=1`.

1. A student in Arabic asks how to register at the university: gets a checklist with
   documents, deadline and source.
2. Same in French about SupNum's programs and how to apply: gets a structured answer with
   labels and source.
3. On the orientation page, a bac holder of series SN with rank 400: gets the UNA and SupNum
   programs open to SN, each with its band (likely, borderline, unlikely) and one row per past
   year (last admitted rank; filled, not filled, or fill not published), with the disclaimer.
   ESP is not in this list: bac holders cannot enter ESP directly (ruling R18). Then ask the
   chat how to reach ESP: it explains the path.
4. A question with no answer in the data: the assistant says so and points to the contact
   office.
5. In the admin (`/admin/cutoffs`), change a cutoff from estimate to official: the chat answer
   updates.
