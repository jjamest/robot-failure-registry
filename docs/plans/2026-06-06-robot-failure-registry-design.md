# Robot Failure Registry — Design Document

**Date:** 2026-06-06
**Status:** Approved
**Scope:** Full stack, arXiv-only (GitHub Issues deferred), local dev (Hugging Face deployment deferred)

---

## Decisions Made

- **arXiv only** for this phase — GitHub Issues deferred to phase 2
- **Seed dataset** of ~50 papers to validate end-to-end before scaling to 500
- **Supabase** (hosted Postgres) for structured storage — project already provisioned
- **Staged pipeline** (Option B): three independent scripts with local JSON cache as checkpoint layer
- **Local dev** only — Hugging Face Spaces deployment deferred

---

## Project Structure

```
robot-failure-registry/
├── .env                          # SUPABASE_URL, SUPABASE_KEY, ANTHROPIC_API_KEY
├── requirements.txt
├── data/
│   └── cache/                    # Local JSON cache of fetched papers
├── pipeline/
│   ├── collect.py                # Tier 1: arXiv fetch + PDF text extraction
│   ├── extract.py                # Tier 2: Claude API extraction → Supabase
│   └── prompts.py                # Extraction prompt templates
├── app/
│   └── app.py                    # Tier 3: Streamlit frontend
├── docs/
│   ├── prd/prd.md
│   ├── taxonomy.md
│   └── plans/
└── scripts/
    └── setup_supabase.sql        # Schema creation script
```

---

## Database Schema (Supabase)

Table: `failure_records`

```sql
CREATE TABLE failure_records (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    failure_type        TEXT NOT NULL,
    robot_task          TEXT NOT NULL,
    cause               TEXT,
    attempted_solutions TEXT,
    outcome             TEXT,
    source              TEXT NOT NULL,
    source_type         TEXT NOT NULL DEFAULT 'arxiv',
    keywords            TEXT[],
    arxiv_id            TEXT,
    paper_title         TEXT,
    created_at          TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX failure_records_fts ON failure_records
    USING gin(to_tsvector('english',
        coalesce(cause,'') || ' ' ||
        coalesce(robot_task,'') || ' ' ||
        coalesce(failure_type,'')
    ));
```

Semantic search uses FAISS in-memory at app startup — embeddings are not stored in the database.

---

## Tier 1 — Data Collection (`pipeline/collect.py`)

**arXiv queries (4 keyword domains):**
- `"robot manipulation failure"`
- `"sim-to-real transfer failure"`
- `"reinforcement learning robotics failure"`
- `"motion planning failure robotics"`

**Per-paper processing:**
1. Download PDF
2. Extract text with `pdfplumber`
3. Isolate sections with headers matching: "limitation", "discussion", "future work", "failure"
4. If no matching section headers found: skip paper, log to `skipped.log`
5. Write JSON to `data/cache/<arxiv_id>.json` with fields: `arxiv_id`, `title`, `authors`, `abstract`, `relevant_text`, `pdf_url`, `fetched_at`

Idempotent: skips papers already present in cache.

---

## Tier 2 — Extraction (`pipeline/extract.py`)

**Per-paper processing:**
1. Read JSON from `data/cache/`
2. Check Supabase — skip if `arxiv_id` already extracted
3. Send `relevant_text` to Claude API with structured extraction prompt
4. Prompt returns a JSON array — one or more failure records per paper
5. Each `failure_type` must match one of the 9 taxonomy categories exactly
6. Null fields allowed; no hallucination of unsupported content
7. Write valid records to Supabase
8. On malformed JSON or invalid `failure_type`: log to `extraction_errors.log`, skip

**Prompt strategy:** Two-shot with worked examples grounded in `docs/taxonomy.md` language.

---

## Tier 3 — Frontend (`app/app.py`)

**Layout:** Single-page Streamlit app
- Text search input (top)
- Sidebar filters: failure category (multiselect, 9 types), robot task (multiselect from DB), source type
- Results as expandable cards

**Search:**
- Keyword: Supabase full-text search on `cause`, `robot_task`, `failure_type`
- Semantic: sentence-transformers query encoding → FAISS nearest-neighbor lookup
- Results merged, deduplicated, ranked (semantic score weighted higher)

**Startup:** Pulls all records from Supabase, builds FAISS index in memory. "Refresh index" button for post-extraction rebuilds.

**Each card shows:** failure type, robot task, cause, attempted solutions, outcome, link to arXiv paper.

---

## Out of Scope (This Phase)

- GitHub Issues ingestion
- Bulk extraction (500+ papers)
- Hugging Face Spaces deployment
- Formal accuracy audit
- User accounts or submission portal
