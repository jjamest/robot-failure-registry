import json
import os
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from pipeline.extract import screen_paper, SCREENING_LOG

load_dotenv()

claude = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

candidates = ["2306.15724", "2305.04639"]

for arxiv_id in candidates:
    paper = json.loads(Path(f"data/cache/{arxiv_id}.json").read_text(encoding="utf-8"))
    result = screen_paper(paper, claude)
    print(f"{arxiv_id} | {paper['title'][:80]!r} -> include={result}")

print()
print("--- screening_excluded.log ---")
if SCREENING_LOG.exists():
    print(SCREENING_LOG.read_text(encoding="utf-8"))
else:
    print("(no log file written)")
