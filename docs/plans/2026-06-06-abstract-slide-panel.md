# Abstract + Slide-in Detail Panel Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add a `papers` table to Supabase, populate it during extraction, and replace the Streamlit expander list with clickable cards that open a Notion-style slide-in detail panel showing the paper abstract and sibling failure records.

**Architecture:** A new `papers` table holds one abstract per arxiv paper; `failure_records` already stores `arxiv_id` as the join key. The extraction pipeline upserts into `papers` before inserting failure records. The Streamlit UI splits into a persistent left-column list (clickable cards) and a right-column detail panel that renders when `st.session_state["selected_id"]` is set, with CSS injected for the slide-in transition.

**Tech Stack:** Supabase (PostgreSQL via Python client), Streamlit, existing `pipeline/extract.py` and `app/app.py`.

---

### Task 1: Create `papers` table in Supabase

**Files:**
- Create: `supabase/migrations/001_create_papers.sql`

No automated test for schema creation — verify manually via Supabase dashboard.

**Step 1: Write the SQL migration**

Create the file `supabase/migrations/001_create_papers.sql`:

```sql
CREATE TABLE IF NOT EXISTS papers (
  arxiv_id  TEXT PRIMARY KEY,
  title     TEXT,
  abstract  TEXT,
  authors   TEXT[],
  pdf_url   TEXT
);
```

**Step 2: Run the migration in Supabase**

Go to the Supabase dashboard → SQL Editor, paste and run the migration. Verify the `papers` table appears in Table Editor.

**Step 3: Commit**

```bash
git add supabase/migrations/001_create_papers.sql
git commit -m "feat: add papers table migration"
```

---

### Task 2: Upsert into `papers` during extraction

**Files:**
- Modify: `pipeline/extract.py`
- Test: `tests/test_extract.py`

**Step 1: Write the failing test**

Add to `tests/test_extract.py`:

```python
from unittest.mock import MagicMock, patch, call
from pipeline.extract import extract_from_paper

def test_extract_from_paper_upserts_papers_table():
    """extract_from_paper must upsert a row into papers before inserting failure records."""
    supabase = MagicMock()
    # already_extracted returns False so we proceed
    supabase.table.return_value.select.return_value.eq.return_value.limit.return_value.execute.return_value.data = []
    # Claude returns one valid record
    claude = MagicMock()
    claude.messages.create.return_value.stop_reason = "end_turn"
    claude.messages.create.return_value.content = [MagicMock(text='[{"failure_type": "Hardware Failure", "robot_task": "navigation", "cause": "motor burned", "source": "Sec 3", "source_type": "arxiv"}]')]

    paper = {
        "arxiv_id": "2401.00001",
        "title": "Test Paper",
        "abstract": "This paper studies robot failures.",
        "authors": ["Alice", "Bob"],
        "pdf_url": "https://arxiv.org/pdf/2401.00001",
        "relevant_text": "Motor burned during navigation test.",
    }

    extract_from_paper(paper, claude, supabase)

    # Verify upsert was called on the papers table
    calls = supabase.table.call_args_list
    table_names = [c.args[0] for c in calls]
    assert "papers" in table_names
```

**Step 2: Run test to verify it fails**

```
pytest tests/test_extract.py::test_extract_from_paper_upserts_papers_table -v
```

Expected: FAIL — `papers` upsert not yet implemented.

**Step 3: Implement the upsert in `extract_from_paper`**

In `pipeline/extract.py`, inside `extract_from_paper`, add the upsert immediately after the `already_extracted` early-return check (around line 66, before the Claude API call):

```python
    # Upsert paper metadata (abstract, title, authors, pdf_url)
    paper_row = {
        "arxiv_id": arxiv_id,
        "title": paper.get("title"),
        "abstract": paper.get("abstract"),
        "authors": paper.get("authors"),
        "pdf_url": paper.get("pdf_url"),
    }
    try:
        supabase_client.table("papers").upsert(paper_row, on_conflict="arxiv_id").execute()
    except Exception as e:
        log.warning(f"Failed to upsert paper metadata for {arxiv_id}: {e}")
```

**Step 4: Run test to verify it passes**

```
pytest tests/test_extract.py::test_extract_from_paper_upserts_papers_table -v
```

Expected: PASS

**Step 5: Run full test suite**

```
pytest -v
```

Expected: all tests pass.

**Step 6: Commit**

```bash
git add pipeline/extract.py tests/test_extract.py
git commit -m "feat: upsert paper metadata into papers table during extraction"
```

---

### Task 3: Add `load_paper` to the Streamlit app

**Files:**
- Modify: `app/app.py`

**Step 1: Add `load_paper` cached function**

In `app/app.py`, after the existing `load_records()` function (around line 34), add:

```python
@st.cache_data(ttl=300)
def load_paper(arxiv_id: str) -> dict | None:
    client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
    result = client.table("papers").select("*").eq("arxiv_id", arxiv_id).limit(1).execute()
    return result.data[0] if result.data else None
```

No unit test needed — this is a thin Supabase wrapper identical in shape to `load_records`.

**Step 2: Commit**

```bash
git add app/app.py
git commit -m "feat: add load_paper cached function for abstract lookup"
```

---

### Task 4: Replace expanders with clickable cards

**Files:**
- Modify: `app/app.py`

**Step 1: Add CSS for card styling and slide-in panel**

At the top of `main()`, inject CSS via `st.markdown`:

```python
    st.markdown("""
    <style>
    .card-btn button {
        width: 100%;
        text-align: left;
        background: #1e1e2e;
        border: 1px solid #333;
        border-radius: 8px;
        padding: 12px 16px;
        margin-bottom: 6px;
        cursor: pointer;
        color: inherit;
    }
    .card-btn button:hover {
        border-color: #666;
        background: #2a2a3e;
    }
    div[data-testid="column"]:nth-child(2) {
        animation: slideIn 0.2s ease;
    }
    @keyframes slideIn {
        from { transform: translateX(30px); opacity: 0; }
        to   { transform: translateX(0);   opacity: 1; }
    }
    </style>
    """, unsafe_allow_html=True)
```

**Step 2: Replace the results rendering loop**

Find the existing `for r in results:` loop (around line 87) that uses `st.expander`. Replace the entire block with:

```python
    selected_id = st.session_state.get("selected_id")

    if selected_id:
        list_col, detail_col = st.columns([2, 1])
    else:
        list_col = st.container()
        detail_col = None

    with list_col:
        for r in results:
            label = f"**{r.get('failure_type', '—')}** — {r.get('robot_task', '—')}  \n{r.get('paper_title', 'Unknown paper')[:80]}"
            with st.container():
                st.markdown('<div class="card-btn">', unsafe_allow_html=True)
                if st.button(label, key=f"card_{r['id']}"):
                    st.session_state["selected_id"] = r["id"]
                    st.rerun()
                st.markdown('</div>', unsafe_allow_html=True)
```

**Step 3: Commit**

```bash
git add app/app.py
git commit -m "feat: replace expanders with clickable card buttons"
```

---

### Task 5: Render the slide-in detail panel

**Files:**
- Modify: `app/app.py`

**Step 1: Add detail panel rendering after the list loop**

Immediately after the `with list_col:` block, add:

```python
    if detail_col is not None:
        selected_record = next((r for r in records if r["id"] == selected_id), None)
        with detail_col:
            if st.button("✕ Close", key="close_panel"):
                st.session_state.pop("selected_id", None)
                st.rerun()

            if selected_record:
                arxiv_id = selected_record.get("arxiv_id")
                paper = load_paper(arxiv_id) if arxiv_id else None

                st.subheader(selected_record.get("paper_title", "Unknown paper"))
                if arxiv_id:
                    st.markdown(f"[View on arXiv](https://arxiv.org/abs/{arxiv_id})")

                if paper and paper.get("abstract"):
                    st.markdown("**Abstract**")
                    st.markdown(paper["abstract"])

                st.divider()
                if selected_record.get("cause"):
                    st.markdown(f"**Cause:** {selected_record['cause']}")
                if selected_record.get("attempted_solutions"):
                    st.markdown(f"**Attempted solutions:** {selected_record['attempted_solutions']}")
                if selected_record.get("outcome"):
                    st.markdown(f"**Outcome:** {selected_record['outcome']}")
                if selected_record.get("keywords"):
                    st.markdown(f"**Keywords:** {', '.join(selected_record['keywords'])}")

                # Sibling records from same paper
                if arxiv_id:
                    siblings = [r for r in records if r.get("arxiv_id") == arxiv_id and r["id"] != selected_id]
                    if siblings:
                        st.divider()
                        st.markdown(f"**Other failures from this paper ({len(siblings)})**")
                        for s in siblings:
                            if st.button(
                                f"{s.get('failure_type', '—')} — {s.get('robot_task', '—')}",
                                key=f"sibling_{s['id']}"
                            ):
                                st.session_state["selected_id"] = s["id"]
                                st.rerun()
```

**Step 2: Run the app and verify manually**

```
streamlit run app/app.py
```

Check:
- Results list shows as cards (not expanders)
- Clicking a card opens the right-side panel
- Panel shows title, arXiv link, abstract, cause/solutions/outcome/keywords
- "Other failures" section appears when siblings exist
- Close button dismisses panel and returns to full-width list
- Slide-in animation plays on panel open

**Step 3: Commit**

```bash
git add app/app.py
git commit -m "feat: add slide-in detail panel with abstract and sibling failures"
```

---

### Task 6: Backfill existing records into `papers` table

Existing `failure_records` rows already have `arxiv_id` and `paper_title` but no corresponding `papers` rows. The cached JSON files on disk have the abstract.

**Step 1: Run the extractor against all cached files**

```
python -m pipeline.extract
```

Since `already_extracted` checks for `failure_records` rows (not `papers` rows), it will short-circuit and skip inserting failure records — but the upsert into `papers` now happens *before* that check. **Wait** — check the order: the upsert is *after* the `already_extracted` guard in the current design. We need to move it before.

**Step 2: Move the upsert before the `already_extracted` guard**

In `pipeline/extract.py`, restructure `extract_from_paper` so the `papers` upsert happens unconditionally, before the early return:

```python
def extract_from_paper(paper: dict, claude_client, supabase_client) -> int:
    arxiv_id = paper["arxiv_id"]

    # Always upsert paper metadata regardless of whether failure records exist
    paper_row = {
        "arxiv_id": arxiv_id,
        "title": paper.get("title"),
        "abstract": paper.get("abstract"),
        "authors": paper.get("authors"),
        "pdf_url": paper.get("pdf_url"),
    }
    try:
        supabase_client.table("papers").upsert(paper_row, on_conflict="arxiv_id").execute()
    except Exception as e:
        log.warning(f"Failed to upsert paper metadata for {arxiv_id}: {e}")

    if already_extracted(supabase_client, arxiv_id):
        log.info(f"Already extracted: {arxiv_id}")
        return 0

    # ... rest of function unchanged
```

**Step 3: Update the test to reflect new order**

The test `test_extract_from_paper_upserts_papers_table` should still pass since it checks that `papers` is in the called table names. Run it:

```
pytest tests/test_extract.py -v
```

Expected: PASS

**Step 4: Run the backfill**

```
python -m pipeline.extract
```

Verify in Supabase dashboard that the `papers` table now has rows.

**Step 5: Commit**

```bash
git add pipeline/extract.py
git commit -m "fix: move papers upsert before already_extracted guard to enable backfill"
```
