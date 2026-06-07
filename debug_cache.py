import json
from pathlib import Path

for f in sorted(Path("data/cache").glob("*.json")):
    p = json.loads(f.read_text())
    print(p["arxiv_id"], "|", p["title"][:70])
    print("  relevant_text len:", len(p["relevant_text"]))
    print("  preview:", p["relevant_text"][:300].replace("\n", " "))
    print()
