import json
import logging
import os
import re
from pathlib import Path

import anthropic
from dotenv import load_dotenv
from supabase import create_client

from pipeline.prompts import build_extraction_prompt, build_screening_prompt, VALID_FAILURE_TYPES

load_dotenv()

_PROJECT_ROOT = Path(__file__).parent.parent
CACHE_DIR = _PROJECT_ROOT / "data" / "cache"
ERROR_LOG = _PROJECT_ROOT / "extraction_errors.log"
SCREENING_LOG = _PROJECT_ROOT / "screening_excluded.log"
CLAUDE_MODEL = "claude-sonnet-4-6"

VALID_FAILURE_TYPES_SET = set(VALID_FAILURE_TYPES)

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
        if isinstance(data, dict):
            return [data]
        return []
    except json.JSONDecodeError:
        return []


def validate_record(record: dict) -> bool:
    required = {"failure_type", "robot_task", "source", "source_type"}
    if not required.issubset(record.keys()):
        return False
    if record["failure_type"] not in VALID_FAILURE_TYPES_SET:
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


def screen_paper(paper: dict, claude_client) -> bool:
    """Return True if the paper should proceed to extraction, False if it should be excluded.

    Fails open (returns True) on API errors or unparseable responses so a flaky
    screening call never permanently excludes a viable paper.
    """
    arxiv_id = paper["arxiv_id"]
    system_prompt, user_message = build_screening_prompt(paper.get("title", ""), paper.get("abstract", ""))

    try:
        message = claude_client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=256,
            system=system_prompt,
            messages=[{"role": "user", "content": user_message}],
        )
        raw = message.content[0].text
    except Exception as e:
        log.warning(f"Screening API error for {arxiv_id}: {e}")
        return True

    records = parse_claude_response(raw)
    if not records or "decision" not in records[0]:
        log.warning(f"Unparseable screening response for {arxiv_id}")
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


def extract_from_paper(paper: dict, claude_client, supabase_client, excluded_ids: set[str] | None = None) -> int:
    arxiv_id = paper["arxiv_id"]
    if excluded_ids is None:
        excluded_ids = set()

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

    if arxiv_id in excluded_ids:
        log.info(f"Already screened out: {arxiv_id}")
        return 0

    if not screen_paper(paper, claude_client):
        return 0

    system_prompt, user_message = build_extraction_prompt(paper["relevant_text"])

    try:
        message = claude_client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=4096,
            system=system_prompt,
            messages=[{"role": "user", "content": user_message}],
        )
        if message.stop_reason == "max_tokens":
            log.warning(f"Claude response truncated (max_tokens) for {arxiv_id} — JSON likely malformed")
            _log_error(arxiv_id, paper.get("title", ""), "Claude response truncated at max_tokens")
            return 0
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

        # Normalize keywords to list (Claude may return a string)
        if "keywords" in record and isinstance(record["keywords"], str):
            record["keywords"] = [k.strip() for k in record["keywords"].split(",")]

        # Whitelist columns to prevent PostgREST 400 on unexpected fields
        _ALLOWED = {"failure_type", "robot_task", "cause", "attempted_solutions",
                    "outcome", "source", "source_type", "keywords", "arxiv_id", "paper_title"}
        record = {k: v for k, v in record.items() if k in _ALLOWED}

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

    excluded_ids = load_screened_excluded_ids()
    log.info(f"Loaded {len(excluded_ids)} previously screened-out paper ids")

    cache_files = sorted(CACHE_DIR.glob("*.json"))
    log.info(f"Found {len(cache_files)} cached papers")

    total = 0
    for path in cache_files:
        paper = json.loads(path.read_text(encoding="utf-8"))
        total += extract_from_paper(paper, claude_client, supabase_client, excluded_ids)

    log.info(f"Extraction complete. {total} total records inserted.")


if __name__ == "__main__":
    extract_all()
