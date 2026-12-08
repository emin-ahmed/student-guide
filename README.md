# Student Guide — orientation assistant for Mauritanian higher education

> **Prototype — not an official service.** This project is a demonstration prepared for the
> Mauritanian Ministry of Higher Education. It carries no ministry logo or branding, and
> figures marked *estimate* are not official.

Today a new bac holder has to piece together information from the ministry website, each
university's website and scattered announcements, in Arabic and French. Student Guide puts it
in one place. It is a bilingual (Arabic / French) assistant that:

1. **Guides students through procedures**: registration, required documents, deadlines,
   offices to contact.
2. **Answers questions about schools and programs**: Université de Nouakchott (UNA), École
   Supérieure Polytechnique (ESP) and Institut Supérieur du Numérique (SupNum).
3. **Shows which programs a student can aim for**, from their bac series and their national
   rank, based on the ministry's published admission results of the last three years.

Every fact shown to a student comes with its **source**, the **date it was checked** and a
label, either **official** or **estimate**. When the data has no answer, the assistant says
so and points to the right office instead of guessing.

---

## Contents

- [How it works](#how-it-works)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Using the app](#using-the-app)
- [Managing the data](#managing-the-data)
- [Backups](#backups)
- [Tests and evaluation](#tests-and-evaluation)
- [Demo script](#demo-script)
- [Project layout](#project-layout)

---

## How it works

```
Student (web, AR/FR) ──► Next.js frontend ──► FastAPI backend ──► AI model, with four tools:
                                                 ├─ search_documents  procedures and regulations (hybrid search)
                                                 ├─ query_programs    catalog of schools and programs
                                                 ├─ check_eligibility rules engine (orientation)
                                                 └─ get_procedure     step-by-step checklists
Admin pages ──► review, edit and approve every fact
Postgres + pgvector ──► catalog tables, document chunks and their embeddings
```

Three rules keep the answers trustworthy:

- **Facts come from the database, never from the model's memory.** Fees, deadlines, places
  and admission ranks are read from catalog tables. The model only phrases the answer and
  cites the source it was given.
- **Orientation is calculated, not guessed.** A rules engine decides which programs a student
  is eligible for and how likely admission is. The model may reorder that list by the
  student's interests and explain it, but it cannot add, remove or move a program into a
  better category.
- **Nothing reaches students before a person approves it.** Researched data is imported as
  `draft`. A reviewer approves each row in the admin pages as `official` or `estimate`, and
  only approved rows are ever shown.

### Orientation, in short

Admission to UNA and SupNum is decided centrally by the ministry, by rank within each bac
series (M, SN, TM, TS, LO, LM, LA). A lower rank is better. For each program, the engine looks
at the last admitted rank in the three most recent years for the student's series:

| Result | When |
|---|---|
| **Likely** | The student's rank is at or better than the last admitted rank in every recent year. |
| **Borderline** | The student's rank falls within the range of recent years. |
| **Unlikely** | Every recent year filled up, and the student's rank is worse than all of them. |
| **Eligible, no history** | The series is accepted but no past results are available. |
| **Eligible to apply** | The program selects by exam or application file, so no prediction is made. |

A year in which the program did not fill up does not count against the student. In 2025 the
ministry did not publish most capacities. Those years show as *fill not published* and can
never make a program "unlikely" on their own. Each result lists the years it is based on and
reminds the student that this year's threshold depends on this year's students' choices.

ESP is not in the bac orientation list: it is entered through the CNIM competitive exam after
a preparatory cycle, and the chat explains that path.

**Stack:** FastAPI, SQLAlchemy and Postgres 16 with pgvector (backend); Next.js 15 and Tailwind
(frontend); Claude models through the Anthropic API or OpenRouter (answers); BAAI/bge-m3
embeddings, run locally (search).

---

## Quick start

**You need:** Docker, Python 3.11+, Node 18.18+, and an Anthropic or OpenRouter API key.

```bash
# 1. Database (Postgres + pgvector, on host port 5434)
docker compose up -d db

# 2. Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu   # optional: avoids the large CUDA download
pip install -r requirements.txt
cp ../.env.example .env              # then edit .env: see Configuration

python -m app.db.init_db                         # create the tables (once only)
python -m app.catalog.importer data/catalog      # import the catalog (as drafts)
python -m app.retrieval.ingest data/documents    # index the documents (first run downloads ~2.3 GB)

HF_HUB_OFFLINE=1 uvicorn app.main:app --port 8000

# 3. Frontend (in a second terminal)
cd frontend
npm install
cp .env.local.example .env.local
npm run dev                          # http://localhost:3001
```

Run every backend command **from `backend/`**: the settings file `.env` is read from the
current folder.

Then open http://localhost:3001/admin and approve the data you have checked. Until then the
student pages have nothing to show (see [Managing the data](#managing-the-data)).

---

## Configuration

`backend/.env` (copied from `.env.example`, never committed):

| Variable | What to put |
|---|---|
| `ANTHROPIC_API_KEY` | An Anthropic key (`sk-ant-…`) or an OpenRouter key (`sk-or-…`). The prefix picks the service automatically. With OpenRouter, requests are routed to Anthropic as the provider. |
| `ADMIN_API_KEY` | Any secret of your choice. It unlocks the admin pages. The placeholder `change-me` is refused. |
| `DATABASE_URL`, `TEST_DATABASE_URL` | Already set for the Docker database. Change them only if you use another database. |
| `CORS_ORIGINS` | Already set to `http://localhost:3001`. |

`frontend/.env.local` (copied from `.env.local.example`): `NEXT_PUBLIC_API_URL`, the backend
address. The default is `http://localhost:8000`.

**Embedding model.** The first document import downloads BAAI/bge-m3. On a slow connection,
add `HF_HUB_DISABLE_XET=1` to the command. Once it is downloaded, start the backend with
`HF_HUB_OFFLINE=1` so it never goes back to the network. If the model is missing, the chat
still answers from the catalog and says that document search is unavailable.

---

## Using the app

| Page | What it is |
|---|---|
| `/ar`, `/fr` | Student pages in Arabic (right to left) and French: chat and orientation form. `/` opens the Arabic version. |
| `/admin` | Review and approve every row: schools, programs, admission rules, procedures, documents. |
| `/admin/cutoffs` | Edit past admission results (ranks, capacity, whether the program filled up). |

On first use, the admin page asks for the **admin key**: enter the `ADMIN_API_KEY` from
`backend/.env`. The browser tab remembers it until it is closed.

A chat answer has 60 seconds. If the AI service is unavailable or too slow, the student sees
a "service temporarily unavailable" message in their language.

---

## Managing the data

### From research to student

1. Facts are researched from public sources (ministry, school websites, official documents)
   and written as CSV rows, each with its source URL.
2. The importer loads them into the database as **`draft`**.
3. A reviewer checks each row in `/admin` and approves it:
   - as **`official`**: needs an http(s) source;
   - or as **`estimate`**: also needs a written basis, and is labelled as an estimate for
     students.
4. Students see only `official` and `estimate` rows.

The catalog files are in `backend/data/catalog/` (`institutions.csv`, `programs.csv`,
`admission_rules.csv`, `cutoff_history.csv`, `procedures.csv`). Source documents and their
`sources.csv` are in `backend/data/documents/`. Research notes and open questions are in
`research/`.

### Importing the catalog

From `backend/`:

```bash
python -m app.catalog.importer data/catalog --dry-run    # check the files, write nothing
python -m app.catalog.importer data/catalog              # import
```

Approvals exist **only in the database**, so the importer protects them:

- By default, a row that is already approved is left as it is.
- With `--overwrite`, approved rows are updated from the CSV, unless that would change their
  status. In that case the whole import is refused and the rows are listed.
- `--overwrite --reset-approved` resets those approvals anyway. Back up first.

### Updating admission ranks from the ministry

`cutoff_history.csv` and the bac-ranking rules are generated from the ministry's public
orientation statistics, saved in `research/mesrs/lic_{year}.json`:

```bash
python -m app.catalog.mesrs ../research/mesrs --map data/catalog/mesrs_program_map.csv \
    --out data/catalog/ --verified-on YYYY-MM-DD
```

`--verified-on` is the date the files were downloaded. Then run the importer dry run and the
import.

### Adding documents

Put the files (`.pdf`, `.txt`, `.md`, `.html`) in `backend/data/documents/`. Add one line per
file to `sources.csv` with the columns `file, title, institution_code, language, source_url,
verified_on, status, basis`. Then run:

```bash
python -m app.retrieval.ingest data/documents
```

---

## Backups

Approvals are stored only in the database, so **back up before any reset**. That includes a
re-import with `--reset-approved`, a schema change, and `docker compose down -v`, which
deletes the database.

```bash
scripts/backup_db.sh                                      # → backups/guide-YYYYMMDD-HHMMSS.dump
scripts/restore_db.sh backups/guide-YYYYMMDD-HHMMSS.dump --yes
```

The restore takes a safety backup of the current state first. Set `DB_NAME=guide_test` to
target the test database. `backups/` is not committed.

---

## Tests and evaluation

```bash
cd backend && pytest                              # needs the database container running
cd frontend && npx playwright install chromium    # once
cd frontend && npx playwright test                # browser tests; the backend is mocked
```

**Evaluation** against the real model measures correct answers, cited sources, refusals when
the answer is unknown, and that no ineligible program is ever recommended. It needs approved
data and the question set `backend/eval/questions.yaml`, which is written once the data is
approved:

```bash
cd backend
EVAL_DATABASE_URL=postgresql+psycopg://guide:guide@localhost:5434/guide \
EVAL_ANTHROPIC_API_KEY=sk-... RUN_EVAL=1 pytest tests/test_eval.py
```

The results are written to `backend/eval/report.md`. `scripts/demo_check.sh` runs all three
(the evaluation only when `EVAL_DATABASE_URL` is set).

---

## Demo script

Run it in Arabic and in French, with approved data and the prototype banner visible.

1. **Procedure (Arabic):** ask how to register at the university. You get a checklist with
   the documents, the deadline and the source.
2. **Programs (French):** ask about SupNum's programs and how to apply. You get a structured
   answer with labels and sources.
3. **Orientation:** on the orientation form, enter series SN and rank 400. You get the UNA and
   SupNum programs open to SN, each with its result and one line per past year. Then ask the
   chat how to get into ESP: it explains the exam path.
4. **Unknown answer:** ask something the data does not cover. The assistant says so and gives
   the office to contact.
5. **Admin:** in `/admin/cutoffs`, change a result from *estimate* to *official*. The chat
   answer updates.

---

## Project layout

```
backend/
  app/
    agent/         AI model calls, tools, prompt, Anthropic / OpenRouter gateway
    api/           HTTP endpoints: chat, orientation, admin
    catalog/       CSV importer, ministry data converter, catalog queries
    orientation/   rules engine (eligibility and likelihood)
    retrieval/     document ingestion, embeddings, hybrid search
    db/            schema and models
  data/            catalog CSVs and source documents
  eval/            evaluation questions, judge and report
  tests/
frontend/
  src/app/         student pages (AR/FR) and admin pages
  src/components/  chat, orientation form, result cards, admin tables
  e2e/             browser tests
research/          research notes, open questions, ministry statistics
scripts/           backup, restore, full check
docs/              design document and implementation plan
```
