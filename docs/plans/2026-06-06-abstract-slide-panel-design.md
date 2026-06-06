# Design: Paper Abstract + Slide-in Detail Panel

**Date:** 2026-06-06

## Goal

Add paper abstracts to the registry and surface them in a Notion-style slide-in detail panel, keeping the results list always visible.

## Database Schema

New `papers` table in Supabase:

```sql
CREATE TABLE papers (
  arxiv_id  TEXT PRIMARY KEY,
  title     TEXT,
  abstract  TEXT,
  authors   TEXT[],
  pdf_url   TEXT
);
```

`failure_records` already stores `arxiv_id` — this becomes the implicit foreign key. `paper_title` is kept in `failure_records` for backward compatibility.

## Pipeline Changes

In `pipeline/extract.py`, `extract_from_paper` upserts a row into `papers` before inserting failure records, using `arxiv_id` as the conflict key. The abstract comes from `paper["abstract"]` which is already cached in the JSON by `collect.py` (from `paper.summary`). The `_ALLOWED` whitelist for `failure_records` is unchanged.

## UI Layout

- Results list: `st.expander` replaced with styled clickable `st.button` cards.
- Clicking a card sets `st.session_state["selected_id"]`.
- Page splits into two columns (`[2, 1]` ratio) when a record is selected; full-width list otherwise.
- **Left column:** always rendered results list.
- **Right column (detail panel):**
  - Close button (`×`) clears `selected_id`
  - Paper title + arXiv link
  - Abstract (from `papers` table)
  - Failure record fields: cause, attempted solutions, outcome, keywords
  - Small "Other failures from this paper" section — sibling records filtered client-side, clickable to switch panel
- Slide-in animation: CSS injected via `st.markdown` targeting the right column container.

## Data Loading

- `load_paper(arxiv_id)`: new `@st.cache_data(ttl=300)` function querying the `papers` table.
- Sibling records: client-side filter on `arxiv_id` from the already-loaded `records` list.

## Approach

CSS + session state columns (Option A): two-column Streamlit layout with injected CSS transition for the slide animation.
