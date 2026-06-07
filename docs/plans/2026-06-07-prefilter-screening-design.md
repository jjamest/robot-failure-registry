# Pre-filter screening design

## Problem

The extraction pipeline currently runs Claude extraction on every cached paper, including papers that describe a framework/method/system and use constructed or curated failure scenarios to demonstrate it (e.g. REFLECT) rather than reporting real-world failures encountered organically. These produce noise in `failure_records`.

## Solution

Add a screening step that runs before extraction, using only the paper's title and abstract (already present in the cached JSON — no PDF re-fetch needed). Papers that the screener decides to exclude are skipped and logged; papers that pass proceed to extraction as before.

## Components

### `pipeline/prompts.py`

Add `build_screening_prompt(title: str, abstract: str) -> tuple[str, str]`, mirroring the shape of `build_extraction_prompt`. The system prompt is the user-provided screening instructions (include/exclude criteria); the user message substitutes `title` and `abstract`. Returns `(system_prompt, user_message)`.

### `pipeline/extract.py`

- `SCREENING_LOG = _PROJECT_ROOT / "screening_excluded.log"` — new log file, same `arxiv_id\ttitle\treason` format as existing logs.
- `screen_paper(paper, claude_client) -> bool`:
  - Calls Claude with the screening prompt (title + abstract).
  - Parses the `{"decision": "include"|"exclude", "reason": "..."}` response via `parse_claude_response` (take first dict if list).
  - Returns `True` for "include", `False` for "exclude".
  - On parse failure or API error: fail open (return `True`, log to `ERROR_LOG`) so a flaky response doesn't permanently exclude a viable paper.
  - On exclude: log `arxiv_id`, title, and reason to `SCREENING_LOG`.
- `extract_from_paper`: after the existing `already_extracted` check, call `screen_paper`. If it returns `False`, return 0 (skip extraction).
- `extract_all`: at startup, read `SCREENING_LOG` if it exists and build a set of already-excluded `arxiv_id`s (first tab-separated field per line). Pass this set down so `extract_from_paper` can skip re-screening those papers (treat them as excluded without another API call).

## Data flow

```
cache file -> already_extracted? -> already screened-excluded? -> screen_paper (Claude) -> include? -> extract_from_paper (existing flow)
                  |yes: skip            |yes: skip                      |no: log to screening_excluded.log, skip
```

## Out of scope

- No new Supabase columns/tables for screening decisions.
- No change to `collect.py` — screening happens at extraction time, not collection time.
- No separate/cheaper model — reuse the existing `claude-sonnet-4-6` client.
