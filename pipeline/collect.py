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
