# Student guide (prototype)

> **Prototype — not an official service.** A bilingual (Arabic/French) student-guidance
> assistant built to pitch to the Mauritanian Ministry of Higher Education. It carries no
> ministry logos or branding. Figures marked "estimate" are not official.

Stack: FastAPI backend (`backend/`), Next.js 15 frontend (`frontend/`), Postgres + pgvector
(Docker), Claude for answers, BAAI/bge-m3 embeddings run locally.

## Requirements

Docker, Python 3.11+, Node 18+ (works), an Anthropic API key.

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
pip install -r requirements.txt
cp ../.env.example .env      # .env must live in backend/
```

`app/config.py` reads `.env` **relative to the current working directory**, so always start
the backend (and every `python -m app...` command below) from `backend/`. `.env` is
git-ignored; never commit it. Edit it and set:

- `ANTHROPIC_API_KEY`: your key.
- `ADMIN_API_KEY`: any secret other than the placeholder `change-me` (the admin API rejects it).

Defaults already match the Docker setup (`DATABASE_URL`, `TEST_DATABASE_URL`,
`CORS_ORIGINS=http://localhost:3001`).

### 3. Create the schema (once)

```bash
python -m app.db.init_db       # from backend/
```

**Run this once only.** `apply_schema` is not idempotent: on a database that already has the
tables it fails. To start over, recreate the DB (`docker compose down -v` deletes the volume,
so only do that on purpose).

### 4. Import the catalog

Put the CSVs in `data/` (repo root). Expected file names in the folder:
`institutions.csv`, `programs.csv`, `admission_rules.csv`, `cutoff_history.csv`,
`procedures.csv`.

```bash
python -m app.catalog.importer ../data --dry-run      # validate only, writes nothing
python -m app.catalog.importer ../data                # import as drafts
python -m app.catalog.importer ../data --overwrite    # also replace rows already approved
```

Without `--overwrite`, rows that are already approved are not reset.

### 5. Ingest documents

```bash
python -m app.retrieval.ingest ../data/documents
```

The folder needs a `sources.csv` (columns: `file,title,institution_code,language,source_url,
verified_on,status,basis`) next to the files (`.pdf`, `.txt`, `.md`, `.html`). The first run
downloads the BAAI/bge-m3 embedding model (~2.3 GB). On a slow network try
`HF_HUB_DISABLE_XET=1 python -m app.retrieval.ingest ...`.

### 6. Run backend and frontend

```bash
cd backend && source .venv/bin/activate
uvicorn app.main:app --port 8000        # http://localhost:8000
```

```bash
cd frontend
npm install
npm run dev                             # http://localhost:3001
```

The frontend finds the backend through `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`,
see `frontend/src/lib/api.ts`). The backend allows CORS from `http://localhost:3001`.

Pages: `/` redirects to `/ar`; `/fr` is the French version; `/admin` is the admin.
Admin calls send your `ADMIN_API_KEY` in the `X-Admin-Key` header.

## Data workflow

1. Claude researches public sources and writes CSV rows.
2. The importer loads them as `draft`.
3. A person checks each row and approves it in `/admin`. An approval needs an http(s) source
   URL; an `estimate` also needs a written basis.
4. Only `official` and `estimate` rows are shown to students (estimates are labelled).

Nothing is shown to students until it has been approved this way.

## Tests

```bash
cd backend && pytest                    # needs the db container up
cd frontend && npx playwright test      # Playwright 1.48.2; API calls are mocked
```

Evaluation (real model, needs approved data and a filled `backend/eval/questions.yaml`,
which stays empty until the data is approved):

```bash
cd backend
EVAL_DATABASE_URL=postgresql+psycopg://guide:guide@localhost:5434/guide \
EVAL_ANTHROPIC_API_KEY=sk-... RUN_EVAL=1 pytest tests/test_eval.py
```

It writes `backend/eval/report.md`. One command for all three:

```bash
scripts/demo_check.sh
```

It runs backend pytest, then Playwright, then the eval only if `EVAL_DATABASE_URL` is set
(otherwise it prints `SKIPPED` and still succeeds). It does not start or stop containers.

## Demo script

Run it in both Arabic and French, with the prototype banner visible.

1. A student in Arabic asks how to register at the university: gets a checklist with
   documents, deadline and source.
2. Same in French about SupNum's programs and how to apply: gets a structured answer with
   labels and source.
3. A science-stream bac holder with an average of 13.5: gets a ranked eligible list. Each
   Al Aasriya program shows its band and the past years it is based on. ESP programs show as
   "eligible to sit the exam".
4. A question with no answer in the data: the assistant says so and points to the contact
   office.
5. In the admin page, change a cutoff from estimate to official: the chat answer updates.
