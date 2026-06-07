# Pre-filter Screening Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add a screening step before extraction that excludes papers which describe frameworks/methods using constructed failure scenarios rather than reporting real-world failures, so they don't pollute `failure_records`.

**Architecture:** A new `build_screening_prompt` in `pipeline/prompts.py` builds a (system, user) prompt pair from title+abstract. A new `screen_paper` in `pipeline/extract.py` calls Claude with that prompt, parses an `{"decision", "reason"}` JSON response, and returns a bool. `extract_from_paper` calls it after the `already_extracted` check and skips extraction (logging to a new `screening_excluded.log`) when excluded. `extract_all` preloads already-excluded arxiv_ids from that log so reruns don't re-screen them.

**Tech Stack:** Python, pytest, unittest.mock, anthropic SDK (mocked in tests)

See design doc: `docs/plans/2026-06-07-prefilter-screening-design.md`

---

### Task 1: Add `build_screening_prompt` to `pipeline/prompts.py`

**Files:**
- Modify: `pipeline/prompts.py`
- Test: `tests/test_prompts.py`

**Step 1: Write the failing tests**

Append to `tests/test_prompts.py`:

```python
from pipeline.prompts import build_screening_prompt


def test_screening_prompt_returns_tuple():
    result = build_screening_prompt("Some Title", "Some abstract.")
    assert isinstance(result, tuple)
    assert len(result) == 2

def test_screening_prompt_contains_title_and_abstract():
    system, user = build_screening_prompt("unique_title_sentinel", "unique_abstract_sentinel")
    assert "unique_title_sentinel" in user
    assert "unique_abstract_sentinel" in user

def test_screening_prompt_requests_decision_json():
    system, user = build_screening_prompt("Title", "Abstract")
    combined = system + user
    assert "decision" in combined
    assert "include" in combined
    assert "exclude" in combined
```

**Step 2: Run tests to verify they fail**

Run: `pytest tests/test_prompts.py -k screening -v`
Expected: FAIL with `ImportError: cannot import name 'build_screening_prompt'`

**Step 3: Write the implementation**

Append to `pipeline/prompts.py`:

```python
SCREENING_SYSTEM_PROMPT = """You are screening academic robotics papers to determine whether they should be included in a database of real-world robotics failures.

A paper should be EXCLUDED if it primarily:
- Proposes a framework, method, or system and uses constructed or curated failure scenarios to demonstrate or evaluate it
- Introduces a dataset of failures that were synthetically generated or hand-crafted for research purposes
- Is a survey or literature review that summarizes other papers' failures rather than reporting original experimental failures
- Uses failure scenarios as controlled test cases designed by the authors rather than failures encountered during real experiments

A paper should be INCLUDED if it primarily:
- Reports results from real experiments where failures occurred organically during the research
- Documents limitations or failure modes encountered while developing or deploying a robotics system
- Analyzes failures that happened during actual robot operation, not constructed to illustrate a point

You will be given a paper title and abstract. Respond with a JSON object only:
{
  "decision": "include" or "exclude",
  "reason": "one sentence explaining the decision"
}

Do not include anything outside the JSON object.
"""


def build_screening_prompt(title: str, abstract: str) -> tuple[str, str]:
    """Return (system_prompt, user_message) for the Claude screening call.

    Usage:
        system, user = build_screening_prompt(title, abstract)
        client.messages.create(system=system, messages=[{"role": "user", "content": user}], ...)
    """
    user_message = f"""Title: {title}
Abstract: {abstract}
"""
    return SCREENING_SYSTEM_PROMPT, user_message
```

**Step 4: Run tests to verify they pass**

Run: `pytest tests/test_prompts.py -k screening -v`
Expected: PASS (3 tests)

**Step 5: Commit**

```bash
git add pipeline/prompts.py tests/test_prompts.py
git commit -m "feat: add screening prompt to filter constructed-scenario papers"
```

---

### Task 2: Add `screen_paper` to `pipeline/extract.py`

**Files:**
- Modify: `pipeline/extract.py`
- Test: `tests/test_extract.py`

**Step 1: Write the failing tests**

Append to `tests/test_extract.py`:

```python
from pipeline.extract import screen_paper


def _make_claude_mock(decision_json: str, stop_reason: str = "end_turn"):
    claude = MagicMock()
    claude.messages.create.return_value.stop_reason = stop_reason
    claude.messages.create.return_value.content = [MagicMock(text=decision_json)]
    return claude


def test_screen_paper_returns_true_for_include():
    claude = _make_claude_mock('{"decision": "include", "reason": "Reports real-world failures."}')
    paper = {"arxiv_id": "2401.00002", "title": "T", "abstract": "A"}
    assert screen_paper(paper, claude) is True


def test_screen_paper_returns_false_for_exclude():
    claude = _make_claude_mock('{"decision": "exclude", "reason": "Uses constructed scenarios to demo a framework."}')
    paper = {"arxiv_id": "2401.00003", "title": "T", "abstract": "A"}
    assert screen_paper(paper, claude) is False


def test_screen_paper_fails_open_on_unparseable_response():
    claude = _make_claude_mock("not json at all")
    paper = {"arxiv_id": "2401.00004", "title": "T", "abstract": "A"}
    assert screen_paper(paper, claude) is True


def test_screen_paper_fails_open_on_api_error():
    claude = MagicMock()
    claude.messages.create.side_effect = Exception("API down")
    paper = {"arxiv_id": "2401.00005", "title": "T", "abstract": "A"}
    assert screen_paper(paper, claude) is True
```

**Step 2: Run tests to verify they fail**

Run: `pytest tests/test_extract.py -k screen_paper -v`
Expected: FAIL with `ImportError: cannot import name 'screen_paper'`

**Step 3: Write the implementation**

In `pipeline/extract.py`:

1. Add the import for `build_screening_prompt` to the existing import line:

```python
from pipeline.prompts import build_extraction_prompt, build_screening_prompt, VALID_FAILURE_TYPES
```

2. Add a new log path constant near `ERROR_LOG`:

```python
SCREENING_LOG = _PROJECT_ROOT / "screening_excluded.log"
```

3. Add the `screen_paper` function (place it above `extract_from_paper`):

```python
def screen_paper(paper: dict, claude_client) -> bool:
    """Return True if the paper should proceed to extraction, False if it should be excluded.

    Fails open (returns True) on API errors or unparseable responses so a flaky
    screening call never permanently excludes a viable paper.
    """
    arxiv_id = paper["arxiv_id"]
    system_prompt, user_message = build_screening_prompt(paper.get("title", ""), paper.get("abstract", ""))

    try:
        message = claude_client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=256,
            system=system_prompt,
            messages=[{"role": "user", "content": user_message}],
        )
        raw = message.content[0].text
    except Exception as e:
        log.warning(f"Screening API error for {arxiv_id}: {e}")
        _log_error(arxiv_id, paper.get("title", ""), f"Screening API error: {e}")
        return True

    records = parse_claude_response(raw)
    if not records or "decision" not in records[0]:
        log.warning(f"Unparseable screening response for {arxiv_id}")
        _log_error(arxiv_id, paper.get("title", ""), "Unparseable screening response")
        return True

    decision = records[0].get("decision")
    reason = records[0].get("reason", "")

    if decision == "exclude":
        log.info(f"Screened out {arxiv_id}: {reason}")
        _log_screening_excluded(arxiv_id, paper.get("title", ""), reason)
        return False

    return True


def _log_screening_excluded(arxiv_id: str, title: str, reason: str):
    with open(SCREENING_LOG, "a") as f:
        f.write(f"{arxiv_id}\t{title[:80]}\t{reason}\n")
```

**Step 4: Run tests to verify they pass**

Run: `pytest tests/test_extract.py -k screen_paper -v`
Expected: PASS (4 tests)

**Step 5: Commit**

```bash
git add pipeline/extract.py tests/test_extract.py
git commit -m "feat: add screen_paper to gate extraction on real-world-failure check"
```

---

### Task 3: Wire screening into `extract_from_paper` and `extract_all`

**Files:**
- Modify: `pipeline/extract.py`
- Test: `tests/test_extract.py`

**Step 1: Write the failing test**

Append to `tests/test_extract.py`:

```python
from unittest.mock import call


def test_extract_from_paper_skips_extraction_when_screened_out():
    """extract_from_paper must not call Claude for extraction when screening excludes the paper."""
    papers_mock = MagicMock()
    failure_mock = MagicMock()
    failure_mock.select.return_value.eq.return_value.limit.return_value.execute.return_value.data = []

    def table_side_effect(name):
        return papers_mock if name == "papers" else failure_mock

    supabase = MagicMock()
    supabase.table.side_effect = table_side_effect

    claude = MagicMock()
    claude.messages.create.return_value.stop_reason = "end_turn"
    claude.messages.create.return_value.content = [
        MagicMock(text='{"decision": "exclude", "reason": "Uses constructed scenarios."}')
    ]

    paper = {
        "arxiv_id": "2401.00006",
        "title": "Test Framework Paper",
        "abstract": "We propose a framework and demonstrate it on curated failure scenarios.",
        "authors": ["Alice"],
        "pdf_url": "https://arxiv.org/pdf/2401.00006",
        "relevant_text": "Some text.",
    }

    inserted = extract_from_paper(paper, claude, supabase)

    assert inserted == 0
    # Only the screening call should have happened — not a second call for extraction
    assert claude.messages.create.call_count == 1
    failure_mock.insert.assert_not_called()


def test_extract_from_paper_proceeds_when_screened_in():
    """extract_from_paper must call Claude for extraction when screening includes the paper."""
    papers_mock = MagicMock()
    failure_mock = MagicMock()
    failure_mock.select.return_value.eq.return_value.limit.return_value.execute.return_value.data = []

    def table_side_effect(name):
        return papers_mock if name == "papers" else failure_mock

    supabase = MagicMock()
    supabase.table.side_effect = table_side_effect

    claude = MagicMock()
    claude.messages.create.return_value.stop_reason = "end_turn"
    claude.messages.create.return_value.content = [
        MagicMock(text='{"decision": "include", "reason": "Reports real failures."}'),
        MagicMock(text='[{"failure_type": "Hardware Failure", "robot_task": "navigation", "cause": "motor burned", "source": "Sec 3", "source_type": "arxiv"}]'),
    ]
    # First call (screening) returns content[0]; second call (extraction) returns content[0] of its own response.
    # MagicMock().content[0] always resolves to the same mock, so use side_effect to differentiate calls instead.
    screening_response = MagicMock(stop_reason="end_turn", content=[MagicMock(text='{"decision": "include", "reason": "Reports real failures."}')])
    extraction_response = MagicMock(stop_reason="end_turn", content=[MagicMock(text='[{"failure_type": "Hardware Failure", "robot_task": "navigation", "cause": "motor burned", "source": "Sec 3", "source_type": "arxiv"}]')])
    claude.messages.create.side_effect = [screening_response, extraction_response]

    paper = {
        "arxiv_id": "2401.00007",
        "title": "Real Deployment Paper",
        "abstract": "We deployed our system and report failures encountered.",
        "authors": ["Bob"],
        "pdf_url": "https://arxiv.org/pdf/2401.00007",
        "relevant_text": "Motor burned during navigation test.",
    }

    inserted = extract_from_paper(paper, claude, supabase)

    assert inserted == 1
    assert claude.messages.create.call_count == 2
```

**Step 2: Run tests to verify they fail**

Run: `pytest tests/test_extract.py -k "skips_extraction_when_screened_out or proceeds_when_screened_in" -v`
Expected: FAIL — `inserted == 0` assertion fails (extraction still runs) for the first test, and call_count assertions are off for both, since screening isn't wired in yet.

**Step 3: Write the implementation**

In `pipeline/extract.py`, modify `extract_from_paper` to add the screening gate right after the `already_extracted` check (currently around line 76-78):

```python
    if already_extracted(supabase_client, arxiv_id):
        log.info(f"Already extracted: {arxiv_id}")
        return 0

    if not screen_paper(paper, claude_client):
        return 0

    system_prompt, user_message = build_extraction_prompt(paper["relevant_text"])
```

**Step 4: Run tests to verify they pass**

Run: `pytest tests/test_extract.py -k "skips_extraction_when_screened_out or proceeds_when_screened_in" -v`
Expected: PASS (2 tests)

**Step 5: Run the full extract test file to check for regressions**

Run: `pytest tests/test_extract.py -v`
Expected: PASS (all tests, including the pre-existing `test_extract_from_paper_upserts_papers_table` — note this test's mocked Claude response only has one `content` entry reused for both screening and extraction calls; verify it still passes since `parse_claude_response` on the extraction-shaped JSON will yield `decision` as missing, causing `screen_paper` to fail open and proceed — confirm this is the actual observed behavior, and if the existing test breaks, update its mock to use `side_effect` with two distinct responses like in Step 1 above)

**Step 6: Commit**

```bash
git add pipeline/extract.py tests/test_extract.py
git commit -m "feat: gate extraction on screening decision in extract_from_paper"
```

---

### Task 4: Preload already-excluded arxiv_ids in `extract_all` to avoid re-screening

**Files:**
- Modify: `pipeline/extract.py`
- Test: `tests/test_extract.py`

**Step 1: Write the failing test**

Append to `tests/test_extract.py`:

```python
from pipeline.extract import load_screened_excluded_ids
import tempfile


def test_load_screened_excluded_ids_parses_log_file():
    with tempfile.NamedTemporaryFile(mode="w", suffix=".log", delete=False, newline="") as f:
        f.write("2401.00001\tSome Title\tUses constructed scenarios.\n")
        f.write("2401.00002\tAnother Title\tSurvey paper.\n")
        path = Path(f.name)

    try:
        ids = load_screened_excluded_ids(path)
        assert ids == {"2401.00001", "2401.00002"}
    finally:
        path.unlink()


def test_load_screened_excluded_ids_returns_empty_set_when_file_missing():
    ids = load_screened_excluded_ids(Path("does_not_exist_screening.log"))
    assert ids == set()
```

Add `from pathlib import Path` to the test file's imports if not already present (check the top of `tests/test_extract.py` — it currently imports `json` and mock helpers but not `Path`).

**Step 2: Run tests to verify they fail**

Run: `pytest tests/test_extract.py -k load_screened_excluded -v`
Expected: FAIL with `ImportError: cannot import name 'load_screened_excluded_ids'`

**Step 3: Write the implementation**

In `pipeline/extract.py`, add `load_screened_excluded_ids` near `screen_paper`:

```python
def load_screened_excluded_ids(log_path: Path = SCREENING_LOG) -> set[str]:
    """Read previously screened-out arxiv_ids from the screening log so reruns skip re-screening them."""
    if not log_path.exists():
        return set()
    ids = set()
    for line in log_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        ids.add(line.split("\t", 1)[0])
    return ids
```

Then update `extract_from_paper` to accept the preloaded set and skip `screen_paper` when the id is already known-excluded. Change its signature and the gate:

```python
def extract_from_paper(paper: dict, claude_client, supabase_client, excluded_ids: set[str] | None = None) -> int:
    arxiv_id = paper["arxiv_id"]
    excluded_ids = excluded_ids or set()
    ...
    if already_extracted(supabase_client, arxiv_id):
        log.info(f"Already extracted: {arxiv_id}")
        return 0

    if arxiv_id in excluded_ids:
        log.info(f"Already screened out: {arxiv_id}")
        return 0

    if not screen_paper(paper, claude_client):
        return 0
```

Finally, update `extract_all` to load the set and pass it through:

```python
def extract_all():
    claude_client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    supabase_client = create_client(
        os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"]
    )

    excluded_ids = load_screened_excluded_ids()
    log.info(f"Loaded {len(excluded_ids)} previously screened-out paper ids")

    cache_files = sorted(CACHE_DIR.glob("*.json"))
    log.info(f"Found {len(cache_files)} cached papers")

    total = 0
    for path in cache_files:
        paper = json.loads(path.read_text(encoding="utf-8"))
        total += extract_from_paper(paper, claude_client, supabase_client, excluded_ids)

    log.info(f"Extraction complete. {total} total records inserted.")
```

**Step 4: Run tests to verify they pass**

Run: `pytest tests/test_extract.py -k load_screened_excluded -v`
Expected: PASS (2 tests)

**Step 5: Run the full test suite to check for regressions**

Run: `pytest tests/ -v`
Expected: PASS (all tests)

**Step 6: Commit**

```bash
git add pipeline/extract.py tests/test_extract.py
git commit -m "feat: preload screened-out ids to avoid re-screening on rerun"
```

---

### Task 5: Manual smoke check (optional but recommended)

**Files:** none — verification only

**Step 1:** Pick one cached paper JSON from `data/cache/` that you believe should be excluded (e.g. a framework paper like REFLECT if cached) and one that should be included.

**Step 2:** In a Python shell or small script, call `screen_paper` directly against the real Claude client for each:

```python
import os, json
from pathlib import Path
import anthropic
from pipeline.extract import screen_paper

claude = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
paper = json.loads(Path("data/cache/<arxiv_id>.json").read_text(encoding="utf-8"))
print(screen_paper(paper, claude))
```

**Step 3:** Confirm the framework-style paper returns `False` (and appears in `screening_excluded.log` with a sensible reason) and the real-experiment paper returns `True`.

**Step 4:** No commit — this is a manual verification step. If the screening prompt needs tuning based on results, make those edits to `SCREENING_SYSTEM_PROMPT` in `pipeline/prompts.py`, rerun the relevant prompt tests, and commit as `fix: tune screening prompt wording based on smoke test`.

---

## Notes for the implementer

- `parse_claude_response` already handles markdown-fenced JSON and both list/dict shapes — reuse it as-is for the screening response; no new parsing helper needed.
- The screening call uses a small `max_tokens=256` since the response is a tiny JSON object — no risk of truncation like the extraction call.
- "Fail open" (treat unparseable/errored screening as "include") is intentional: a transient API hiccup should never silently and permanently drop a paper from the registry.
