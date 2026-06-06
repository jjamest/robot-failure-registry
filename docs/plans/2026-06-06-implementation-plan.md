me# Robot Failure Registry Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build a full-stack pipeline that fetches arXiv papers, extracts structured robotics failure records via Claude API, stores them in Supabase, and serves a searchable Streamlit frontend with keyword + semantic search.

**Architecture:** Three staged scripts sharing a local JSON cache as a checkpoint layer. `collect.py` fetches papers and caches them. `extract.py` reads the cache and writes to Supabase. `app.py` reads from Supabase and serves the UI with FAISS semantic search built in memory at startup.

**Tech Stack:** Python 3.11+, `arxiv` library, `pdfplumber`, `anthropic` SDK, `supabase-py`, `sentence-transformers`, `faiss-cpu`, `streamlit`, `python-dotenv`

---

## Prerequisites (do before any task)

The `.env` currently contains:
SUPABASE_URL=<...>
SUPABASE_KEY=<...>
ANTHROPIC_API_KEY=<...>

It is ready to use. All keys and secrets are correct.

---

## Task 1: Project Scaffolding + Dependencies

**Files:**
- Create: `requirements.txt`
- Create: `pipeline/__init__.py`
- Create: `app/__init__.py`
- Create: `data/cache/.gitkeep`
- Create: `.gitignore`

**Step 1: Create the directory structure**

```bash
mkdir -p pipeline app data/cache scripts tests
touch pipeline/__init__.py app/__init__.py data/cache/.gitkeep
```

**Step 2: Create `requirements.txt`**

```
arxiv==2.1.3
pdfplumber==0.11.4
anthropic==0.40.0
supabase==2.10.0
sentence-transformers==3.3.1
faiss-cpu==1.9.0
streamlit==1.41.1
python-dotenv==1.0.1
pytest==8.3.4
pytest-mock==3.14.0
```

**Step 3: Create `.gitignore`**

```
.env
data/cache/
__pycache__/
*.pyc
.pytest_cache/
*.log
```

**Step 4: Install dependencies**

```bash
pip install -r requirements.txt
```

Expected: all packages install without error. `faiss-cpu` may take a moment.

**Step 5: Verify imports work**

```bash
python -c "import arxiv, pdfplumber, anthropic, supabase, sentence_transformers, faiss, streamlit; print('all imports OK')"
```

Expected: `all imports OK`

**Step 6: Commit**

```bash
git init
git add requirements.txt pipeline/__init__.py app/__init__.py .gitignore
git commit -m "feat: scaffold project structure and dependencies"
```

---

## Task 2: Supabase Schema

**Files:**
- Create: `scripts/setup_supabase.sql`

**Step 1: Write the SQL schema**

Create `scripts/setup_supabase.sql`:

```sql
CREATE TABLE IF NOT EXISTS failure_records (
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

CREATE INDEX IF NOT EXISTS failure_records_fts ON failure_records
    USING gin(to_tsvector('english',
        coalesce(cause,'') || ' ' ||
        coalesce(robot_task,'') || ' ' ||
        coalesce(failure_type,'')
    ));
```

**Step 2: Run the schema in Supabase**

Go to your Supabase project dashboard → SQL Editor → paste and run the contents of `scripts/setup_supabase.sql`.

Verify: the `failure_records` table appears in Table Editor with all columns.

**Step 3: Write a smoke-test that confirms the table exists**

Create `tests/test_supabase_connection.py`:

```python
import os
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()

def test_supabase_table_exists():
    url = os.environ["SUPABASE_URL"]
    key = os.environ["SUPABASE_KEY"]
    client = create_client(url, key)
    result = client.table("failure_records").select("id").limit(1).execute()
    # If table doesn't exist, supabase-py raises an exception
    assert result.data is not None
```

**Step 4: Run the smoke test**

```bash
pytest tests/test_supabase_connection.py -v
```

Expected: `PASSED`

**Step 5: Commit**

```bash
git add scripts/setup_supabase.sql tests/test_supabase_connection.py
git commit -m "feat: add supabase schema and connection smoke test"
```

---

## Task 3: Extraction Prompt (`pipeline/prompts.py`)

**Files:**
- Create: `pipeline/prompts.py`
- Create: `tests/test_prompts.py`

**Step 1: Write the failing test first**

Create `tests/test_prompts.py`:

```python
from pipeline.prompts import build_extraction_prompt

VALID_FAILURE_TYPES = [
    "Perception Failure",
    "Planning Failure",
    "Control Failure",
    "Sim-to-Real Gap",
    "Distribution Shift",
    "Reward Misspecification",
    "Data Quality Issue",
    "Hardware Failure",
    "Task Specification Failure",
]

def test_prompt_contains_all_failure_types():
    prompt = build_extraction_prompt("some paper text")
    for ft in VALID_FAILURE_TYPES:
        assert ft in prompt, f"Missing failure type in prompt: {ft}"

def test_prompt_contains_paper_text():
    text = "unique_sentinel_paper_text_xyz"
    prompt = build_extraction_prompt(text)
    assert text in prompt

def test_prompt_requests_json_array():
    prompt = build_extraction_prompt("some text")
    assert "JSON" in prompt or "json" in prompt
```

**Step 2: Run to verify it fails**

```bash
pytest tests/test_prompts.py -v
```

Expected: `ImportError` or `ModuleNotFoundError`

**Step 3: Implement `pipeline/prompts.py`**

```python
VALID_FAILURE_TYPES = [
    "Perception Failure",
    "Planning Failure",
    "Control Failure",
    "Sim-to-Real Gap",
    "Distribution Shift",
    "Reward Misspecification",
    "Data Quality Issue",
    "Hardware Failure",
    "Task Specification Failure",
]

SYSTEM_PROMPT = """You are a robotics research analyst extracting structured failure records from academic paper text.

You must classify each failure into EXACTLY one of these nine categories:
- Perception Failure: sensing/recognition pipeline produced incorrect information
- Planning Failure: planning system failed to produce a valid plan
- Control Failure: controller failed to execute a valid plan
- Sim-to-Real Gap: worked in simulation but failed on real hardware
- Distribution Shift: real-world conditions outside training distribution
- Reward Misspecification: reward function did not capture intended objective (RL only)
- Data Quality Issue: training data was insufficient, mislabeled, or unrepresentative
- Hardware Failure: physical robot components failed
- Task Specification Failure: task goal itself was defined incorrectly or ambiguously

Rules:
1. Only use the exact category names listed above — no variations, no new categories.
2. A single paper may contain multiple distinct failures — return one record per failure.
3. Leave a field null if the source text does not support it. Do not infer or hallucinate.
4. Return ONLY a valid JSON array. No prose before or after.
"""

FEW_SHOT_EXAMPLES = """
Example input:
\"We observed that our depth estimation module consistently failed on transparent objects such as glass cups, returning near-zero depth values. This caused the grasping policy to plan grasps at incorrect distances. We attempted to augment our training data with transparent object scans, which partially resolved the issue.\"

Example output:
[
  {
    "failure_type": "Perception Failure",
    "robot_task": "grasping",
    "cause": "Depth estimation module returned near-zero depth values on transparent objects",
    "attempted_solutions": "Augmented training data with transparent object scans",
    "outcome": "Partially resolved",
    "source": "Section: Limitations",
    "source_type": "arxiv",
    "keywords": ["depth estimation", "transparent objects", "grasping", "perception"]
  }
]

Example input:
\"Our policy, trained entirely in Isaac Gym, achieved 94% success in simulation. On the physical UR5 arm, success dropped to 31%. Post-hoc analysis showed that actuator latency in the real robot was not modeled in simulation. Domain randomization over latency values restored real-world performance to 78%.\"

Example output:
[
  {
    "failure_type": "Sim-to-Real Gap",
    "robot_task": "manipulation",
    "cause": "Actuator latency in physical robot not modeled in simulation",
    "attempted_solutions": "Domain randomization over actuator latency values",
    "outcome": "Partially resolved — real-world performance improved from 31% to 78%",
    "source": "Section: Discussion",
    "source_type": "arxiv",
    "keywords": ["sim-to-real", "actuator latency", "domain randomization", "Isaac Gym", "UR5"]
  }
]
"""

def build_extraction_prompt(paper_text: str) -> str:
    return f"""{SYSTEM_PROMPT}

{FEW_SHOT_EXAMPLES}

Now extract all failure records from the following paper text. Return a JSON array only.

Paper text:
{paper_text}
"""
```

**Step 4: Run tests to verify they pass**

```bash
pytest tests/test_prompts.py -v
```

Expected: all 3 tests `PASSED`

**Step 5: Commit**

```bash
git add pipeline/prompts.py tests/test_prompts.py
git commit -m "feat: add extraction prompt with two-shot examples and taxonomy"
```

---

## Task 4: Tier 1 — Data Collection (`pipeline/collect.py`)

**Files:**
- Create: `pipeline/collect.py`
- Create: `tests/test_collect.py`

**Step 1: Write the failing tests**

Create `tests/test_collect.py`:

```python
from unittest.mock import MagicMock, patch
from pipeline.collect import extract_relevant_sections, sanitize_arxiv_id

def test_extract_relevant_sections_finds_limitations():
    text = """
1 Introduction
Some intro text.

5 Limitations
Our system failed on transparent objects. We could not handle occlusion.

6 Conclusion
We presented a method.
"""
    result = extract_relevant_sections(text)
    assert "transparent objects" in result
    assert "occlusion" in result

def test_extract_relevant_sections_finds_discussion():
    text = """
4 Discussion
The failure was caused by sim-to-real gap.

5 Conclusion
Done.
"""
    result = extract_relevant_sections(text)
    assert "sim-to-real gap" in result

def test_extract_relevant_sections_returns_none_when_no_headers():
    text = "This paper presents a method for grasping. Results show 95% success rate."
    result = extract_relevant_sections(text)
    assert result is None

def test_sanitize_arxiv_id():
    assert sanitize_arxiv_id("2301.12345v2") == "2301.12345"
    assert sanitize_arxiv_id("2301.12345") == "2301.12345"
```

**Step 2: Run to verify they fail**

```bash
pytest tests/test_collect.py -v
```

Expected: `ImportError`

**Step 3: Implement `pipeline/collect.py`**

```python
import arxiv
import json
import logging
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import pdfplumber
import requests
from dotenv import load_dotenv

load_dotenv()

CACHE_DIR = Path("data/cache")
SKIPPED_LOG = Path("skipped.log")
SECTION_HEADERS = ["limitation", "discussion", "future work", "failure", "analysis"]
ARXIV_QUERIES = [
    "robot manipulation failure",
    "sim-to-real transfer failure",
    "reinforcement learning robotics failure",
    "motion planning failure robotics",
]

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)


def sanitize_arxiv_id(arxiv_id: str) -> str:
    return re.sub(r"v\d+$", "", arxiv_id)


def extract_relevant_sections(text: str) -> str | None:
    lines = text.split("\n")
    relevant_chunks = []
    in_relevant_section = False
    current_chunk = []

    for line in lines:
        lower = line.lower().strip()
        is_header = any(kw in lower for kw in SECTION_HEADERS)
        # Heuristic: a section header is short (< 60 chars) and matches a keyword
        is_section_boundary = is_header and len(line.strip()) < 60

        if is_section_boundary:
            if in_relevant_section and current_chunk:
                relevant_chunks.append("\n".join(current_chunk))
            in_relevant_section = True
            current_chunk = [line]
        elif in_relevant_section:
            # Stop collecting if we hit a new non-relevant section header
            if len(line.strip()) < 60 and line.strip() and line.strip()[0].isdigit():
                relevant_chunks.append("\n".join(current_chunk))
                in_relevant_section = False
                current_chunk = []
            else:
                current_chunk.append(line)

    if in_relevant_section and current_chunk:
        relevant_chunks.append("\n".join(current_chunk))

    if not relevant_chunks:
        return None

    return "\n\n".join(relevant_chunks)


def download_and_extract(paper: arxiv.Result) -> dict | None:
    arxiv_id = sanitize_arxiv_id(paper.entry_id.split("/")[-1])
    cache_path = CACHE_DIR / f"{arxiv_id}.json"

    if cache_path.exists():
        log.info(f"Cache hit: {arxiv_id}")
        return None  # already cached, skip

    pdf_url = paper.pdf_url
    try:
        response = requests.get(pdf_url, timeout=30)
        response.raise_for_status()
    except Exception as e:
        log.warning(f"Failed to download PDF for {arxiv_id}: {e}")
        _log_skipped(arxiv_id, paper.title, f"PDF download failed: {e}")
        return None

    pdf_path = CACHE_DIR / f"{arxiv_id}.pdf"
    pdf_path.write_bytes(response.content)

    try:
        with pdfplumber.open(pdf_path) as pdf:
            full_text = "\n".join(
                page.extract_text() or "" for page in pdf.pages
            )
    except Exception as e:
        log.warning(f"Failed to extract text from {arxiv_id}: {e}")
        _log_skipped(arxiv_id, paper.title, f"PDF text extraction failed: {e}")
        pdf_path.unlink(missing_ok=True)
        return None
    finally:
        pdf_path.unlink(missing_ok=True)

    relevant_text = extract_relevant_sections(full_text)
    if relevant_text is None:
        log.info(f"No relevant sections found, skipping: {arxiv_id}")
        _log_skipped(arxiv_id, paper.title, "No matching section headers found")
        return None

    record = {
        "arxiv_id": arxiv_id,
        "title": paper.title,
        "authors": [str(a) for a in paper.authors],
        "abstract": paper.summary,
        "relevant_text": relevant_text,
        "pdf_url": pdf_url,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }
    cache_path.write_text(json.dumps(record, indent=2, ensure_ascii=False))
    log.info(f"Cached: {arxiv_id} — {paper.title[:60]}")
    return record


def _log_skipped(arxiv_id: str, title: str, reason: str):
    with open(SKIPPED_LOG, "a") as f:
        f.write(f"{arxiv_id}\t{title[:80]}\t{reason}\n")


def collect(max_results: int = 50):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    client = arxiv.Client()
    seen_ids = set()
    collected = 0

    for query in ARXIV_QUERIES:
        if collected >= max_results:
            break
        per_query = max_results // len(ARXIV_QUERIES)
        search = arxiv.Search(
            query=query,
            max_results=per_query * 2,  # fetch extra to account for skips
            sort_by=arxiv.SortCriterion.Relevance,
        )
        for paper in client.results(search):
            if collected >= max_results:
                break
            arxiv_id = sanitize_arxiv_id(paper.entry_id.split("/")[-1])
            if arxiv_id in seen_ids:
                continue
            seen_ids.add(arxiv_id)
            result = download_and_extract(paper)
            if result:
                collected += 1
            time.sleep(1)  # be polite to arXiv

    log.info(f"Collection complete. {collected} papers cached.")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--max", type=int, default=50)
    args = parser.parse_args()
    collect(max_results=args.max)
```

**Step 4: Run tests to verify they pass**

```bash
pytest tests/test_collect.py -v
```

Expected: all 4 tests `PASSED`

**Step 5: Commit**

```bash
git add pipeline/collect.py tests/test_collect.py
git commit -m "feat: add Tier 1 arXiv collection and PDF section extraction"
```

---

## Task 5: Tier 2 — Extraction (`pipeline/extract.py`)

**Files:**
- Create: `pipeline/extract.py`
- Create: `tests/test_extract.py`

**Step 1: Write the failing tests**

Create `tests/test_extract.py`:

```python
import json
from unittest.mock import MagicMock, patch
from pipeline.extract import parse_claude_response, validate_record

VALID_FAILURE_TYPES = [
    "Perception Failure", "Planning Failure", "Control Failure",
    "Sim-to-Real Gap", "Distribution Shift", "Reward Misspecification",
    "Data Quality Issue", "Hardware Failure", "Task Specification Failure",
]

def test_parse_claude_response_valid():
    raw = json.dumps([{
        "failure_type": "Perception Failure",
        "robot_task": "grasping",
        "cause": "Depth sensor failed on transparent surfaces",
        "attempted_solutions": None,
        "outcome": None,
        "source": "Section: Limitations",
        "source_type": "arxiv",
        "keywords": ["depth", "transparent"],
    }])
    records = parse_claude_response(raw)
    assert len(records) == 1
    assert records[0]["failure_type"] == "Perception Failure"

def test_parse_claude_response_with_markdown_fence():
    raw = '```json\n[{"failure_type": "Control Failure", "robot_task": "locomotion", "cause": "Gain instability", "attempted_solutions": null, "outcome": null, "source": "Sec 4", "source_type": "arxiv", "keywords": []}]\n```'
    records = parse_claude_response(raw)
    assert len(records) == 1

def test_parse_claude_response_invalid_json():
    records = parse_claude_response("not json at all")
    assert records == []

def test_validate_record_rejects_invalid_failure_type():
    record = {
        "failure_type": "Unknown Failure",
        "robot_task": "grasping",
        "source": "Sec 5",
        "source_type": "arxiv",
    }
    assert validate_record(record) is False

def test_validate_record_accepts_valid():
    record = {
        "failure_type": "Hardware Failure",
        "robot_task": "navigation",
        "source": "Sec 3",
        "source_type": "arxiv",
    }
    assert validate_record(record) is True

def test_validate_record_rejects_missing_required_fields():
    record = {"failure_type": "Hardware Failure"}
    assert validate_record(record) is False
```

**Step 2: Run to verify they fail**

```bash
pytest tests/test_extract.py -v
```

Expected: `ImportError`

**Step 3: Implement `pipeline/extract.py`**

```python
import json
import logging
import os
import re
from pathlib import Path

import anthropic
from dotenv import load_dotenv
from supabase import create_client

from pipeline.prompts import build_extraction_prompt

load_dotenv()

CACHE_DIR = Path("data/cache")
ERROR_LOG = Path("extraction_errors.log")

VALID_FAILURE_TYPES = {
    "Perception Failure", "Planning Failure", "Control Failure",
    "Sim-to-Real Gap", "Distribution Shift", "Reward Misspecification",
    "Data Quality Issue", "Hardware Failure", "Task Specification Failure",
}

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)


def parse_claude_response(raw: str) -> list[dict]:
    # Strip markdown fences if present
    raw = re.sub(r"^```(?:json)?\s*", "", raw.strip())
    raw = re.sub(r"\s*```$", "", raw.strip())
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return data
        return []
    except json.JSONDecodeError:
        return []


def validate_record(record: dict) -> bool:
    required = {"failure_type", "robot_task", "source", "source_type"}
    if not required.issubset(record.keys()):
        return False
    if record["failure_type"] not in VALID_FAILURE_TYPES:
        return False
    return True


def already_extracted(supabase_client, arxiv_id: str) -> bool:
    result = (
        supabase_client.table("failure_records")
        .select("id")
        .eq("arxiv_id", arxiv_id)
        .limit(1)
        .execute()
    )
    return len(result.data) > 0


def extract_from_paper(paper: dict, claude_client, supabase_client) -> int:
    arxiv_id = paper["arxiv_id"]

    if already_extracted(supabase_client, arxiv_id):
        log.info(f"Already extracted: {arxiv_id}")
        return 0

    prompt = build_extraction_prompt(paper["relevant_text"])

    try:
        message = claude_client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=4096,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = message.content[0].text
    except Exception as e:
        log.warning(f"Claude API error for {arxiv_id}: {e}")
        _log_error(arxiv_id, paper.get("title", ""), f"Claude API error: {e}")
        return 0

    records = parse_claude_response(raw)
    if not records:
        log.warning(f"No parseable records for {arxiv_id}")
        _log_error(arxiv_id, paper.get("title", ""), "Unparseable Claude response")
        return 0

    inserted = 0
    for record in records:
        if not validate_record(record):
            log.warning(f"Invalid record in {arxiv_id}: {record.get('failure_type')}")
            _log_error(arxiv_id, paper.get("title", ""), f"Invalid failure_type: {record.get('failure_type')}")
            continue

        record["arxiv_id"] = arxiv_id
        record["paper_title"] = paper.get("title")

        try:
            supabase_client.table("failure_records").insert(record).execute()
            inserted += 1
        except Exception as e:
            log.warning(f"Supabase insert failed for {arxiv_id}: {e}")
            _log_error(arxiv_id, paper.get("title", ""), f"Supabase insert error: {e}")

    log.info(f"Extracted {inserted} records from {arxiv_id}")
    return inserted


def _log_error(arxiv_id: str, title: str, reason: str):
    with open(ERROR_LOG, "a") as f:
        f.write(f"{arxiv_id}\t{title[:80]}\t{reason}\n")


def extract_all():
    claude_client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    supabase_client = create_client(
        os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"]
    )

    cache_files = sorted(CACHE_DIR.glob("*.json"))
    log.info(f"Found {len(cache_files)} cached papers")

    total = 0
    for path in cache_files:
        paper = json.loads(path.read_text())
        total += extract_from_paper(paper, claude_client, supabase_client)

    log.info(f"Extraction complete. {total} total records inserted.")


if __name__ == "__main__":
    extract_all()
```

**Step 4: Run tests to verify they pass**

```bash
pytest tests/test_extract.py -v
```

Expected: all 6 tests `PASSED`

**Step 5: Commit**

```bash
git add pipeline/extract.py tests/test_extract.py
git commit -m "feat: add Tier 2 Claude extraction pipeline with Supabase writes"
```

---

## Task 6: Tier 3 — Streamlit Frontend (`app/app.py`)

**Files:**
- Create: `app/app.py`
- Create: `app/search.py`

This tier has no unit tests (UI logic) but has an integration test for the search module.

**Step 1: Write failing test for search module**

Create `tests/test_search.py`:

```python
from unittest.mock import MagicMock
from app.search import keyword_filter, merge_results

def test_keyword_filter_matches_cause():
    records = [
        {"id": "1", "cause": "depth sensor failure on glass", "failure_type": "Perception Failure", "robot_task": "grasping"},
        {"id": "2", "cause": "motor burnout", "failure_type": "Hardware Failure", "robot_task": "locomotion"},
    ]
    result = keyword_filter(records, "depth sensor")
    assert len(result) == 1
    assert result[0]["id"] == "1"

def test_keyword_filter_case_insensitive():
    records = [{"id": "1", "cause": "Depth Sensor Error", "failure_type": "Perception Failure", "robot_task": "grasping"}]
    result = keyword_filter(records, "depth sensor")
    assert len(result) == 1

def test_merge_results_deduplicates():
    a = [{"id": "1", "score": 0.9}, {"id": "2", "score": 0.7}]
    b = [{"id": "1", "score": 0.8}, {"id": "3", "score": 0.6}]
    merged = merge_results(a, b)
    ids = [r["id"] for r in merged]
    assert ids.count("1") == 1
    assert len(merged) == 3
```

**Step 2: Run to verify they fail**

```bash
pytest tests/test_search.py -v
```

Expected: `ImportError`

**Step 3: Implement `app/search.py`**

```python
from __future__ import annotations
import numpy as np


def keyword_filter(records: list[dict], query: str) -> list[dict]:
    q = query.lower()
    fields = ["cause", "failure_type", "robot_task", "attempted_solutions", "outcome", "paper_title"]
    return [
        r for r in records
        if any(q in (r.get(f) or "").lower() for f in fields)
    ]


def merge_results(
    semantic_results: list[dict],
    keyword_results: list[dict],
) -> list[dict]:
    seen = {}
    # Semantic results get priority (higher score)
    for r in semantic_results:
        seen[r["id"]] = r
    for r in keyword_results:
        if r["id"] not in seen:
            seen[r["id"]] = r
    return list(seen.values())


def build_faiss_index(records: list[dict], model):
    import faiss
    texts = [
        " ".join(filter(None, [
            r.get("failure_type"), r.get("robot_task"),
            r.get("cause"), r.get("attempted_solutions"),
        ]))
        for r in records
    ]
    if not texts:
        return None, []
    embeddings = model.encode(texts, show_progress_bar=False).astype(np.float32)
    faiss.normalize_L2(embeddings)
    index = faiss.IndexFlatIP(embeddings.shape[1])
    index.add(embeddings)
    return index, texts


def semantic_search(
    query: str,
    records: list[dict],
    index,
    model,
    top_k: int = 20,
) -> list[dict]:
    import faiss
    if index is None or not records:
        return []
    q_emb = model.encode([query], show_progress_bar=False).astype(np.float32)
    faiss.normalize_L2(q_emb)
    distances, indices = index.search(q_emb, min(top_k, len(records)))
    results = []
    for dist, idx in zip(distances[0], indices[0]):
        if idx < 0:
            continue
        r = dict(records[idx])
        r["score"] = float(dist)
        results.append(r)
    return results
```

**Step 4: Run tests to verify they pass**

```bash
pytest tests/test_search.py -v
```

Expected: all 3 tests `PASSED`

**Step 5: Implement `app/app.py`**

```python
import os
import streamlit as st
from dotenv import load_dotenv
from supabase import create_client
from sentence_transformers import SentenceTransformer

from app.search import build_faiss_index, semantic_search, keyword_filter, merge_results

load_dotenv()

FAILURE_TYPES = [
    "Perception Failure", "Planning Failure", "Control Failure",
    "Sim-to-Real Gap", "Distribution Shift", "Reward Misspecification",
    "Data Quality Issue", "Hardware Failure", "Task Specification Failure",
]

st.set_page_config(page_title="Robot Failure Registry", layout="wide")


@st.cache_resource
def load_model():
    return SentenceTransformer("all-MiniLM-L6-v2")


@st.cache_data(ttl=300)
def load_records():
    client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
    result = client.table("failure_records").select("*").execute()
    return result.data


def build_index(records):
    model = load_model()
    index, _ = build_faiss_index(records, model)
    return index


def main():
    st.title("Robot Failure Registry")
    st.caption("A searchable database of documented robotics failures from academic papers.")

    records = load_records()

    if "faiss_index" not in st.session_state or st.sidebar.button("Refresh index"):
        st.session_state["faiss_index"] = build_index(records)

    # --- Sidebar filters ---
    st.sidebar.header("Filters")
    selected_types = st.sidebar.multiselect("Failure category", FAILURE_TYPES)
    all_tasks = sorted({r["robot_task"] for r in records if r.get("robot_task")})
    selected_tasks = st.sidebar.multiselect("Robot task", all_tasks)

    # --- Search input ---
    query = st.text_input("Search failures", placeholder="e.g. depth sensor failure grasping")

    # --- Apply filters ---
    filtered = records
    if selected_types:
        filtered = [r for r in filtered if r.get("failure_type") in selected_types]
    if selected_tasks:
        filtered = [r for r in filtered if r.get("robot_task") in selected_tasks]

    # --- Search ---
    if query.strip():
        model = load_model()
        sem_results = semantic_search(query, filtered, st.session_state["faiss_index"], model)
        kw_results = keyword_filter(filtered, query)
        results = merge_results(sem_results, kw_results)
    else:
        results = filtered

    st.write(f"**{len(results)} results**")

    for r in results:
        with st.expander(f"{r.get('failure_type', '—')} — {r.get('robot_task', '—')} | {r.get('paper_title', 'Unknown paper')[:80]}"):
            if r.get("cause"):
                st.markdown(f"**Cause:** {r['cause']}")
            if r.get("attempted_solutions"):
                st.markdown(f"**Attempted solutions:** {r['attempted_solutions']}")
            if r.get("outcome"):
                st.markdown(f"**Outcome:** {r['outcome']}")
            if r.get("arxiv_id"):
                st.markdown(f"**Source:** [{r.get('paper_title', r['arxiv_id'])}](https://arxiv.org/abs/{r['arxiv_id']})")
            if r.get("keywords"):
                st.markdown(f"**Keywords:** {', '.join(r['keywords'])}")


if __name__ == "__main__":
    main()
```

**Step 6: Commit**

```bash
git add app/search.py app/app.py tests/test_search.py
git commit -m "feat: add Tier 3 Streamlit frontend with keyword and semantic search"
```

---

## Task 7: End-to-End Smoke Run

**Goal:** Run all three tiers with a small batch (5 papers) and confirm records appear in the frontend.

**Step 1: Run collection with 5 papers**

```bash
python -m pipeline.collect --max 5
```

Expected: 1–5 JSON files appear in `data/cache/`. Check `skipped.log` for any skipped papers.

**Step 2: Run extraction**

```bash
python -m pipeline.extract
```

Expected: records inserted to Supabase. Check Supabase Table Editor to confirm rows exist in `failure_records`.

**Step 3: Launch the app**

```bash
streamlit run app/app.py
```

Expected: app opens at `http://localhost:8501`. Records are visible. Search works.

**Step 4: Run the full test suite**

```bash
pytest tests/ -v
```

Expected: all tests pass.

**Step 5: Commit**

```bash
git add .
git commit -m "chore: verify end-to-end pipeline smoke run passes"
```

---

## Task 8: Seed Run (50 papers)

**Goal:** Populate the database with the full seed dataset.

**Step 1: Run collection at full seed scale**

```bash
python -m pipeline.collect --max 50
```

Expected: `data/cache/` contains up to 50 JSON files. Review `skipped.log` to understand skip rate.

**Step 2: Run extraction on full cache**

```bash
python -m pipeline.extract
```

Expected: 50–150+ records in Supabase (multiple records per paper is common). Check `extraction_errors.log` for any failures.

**Step 3: Verify in the app**

```bash
streamlit run app/app.py
```

Try searches: "depth sensor", "sim-to-real", "locomotion", "reward hacking". Verify results are relevant and cards display correctly.

**Step 4: Commit**

```bash
git commit -m "chore: seed database with 50 arXiv papers"
```

---

## Running the Full Test Suite

```bash
pytest tests/ -v
```

Tests covered:
- `tests/test_supabase_connection.py` — DB connectivity
- `tests/test_prompts.py` — prompt structure
- `tests/test_collect.py` — section extraction logic
- `tests/test_extract.py` — Claude response parsing and validation
- `tests/test_search.py` — search merge and keyword filter logic
