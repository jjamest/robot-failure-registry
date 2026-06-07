import json
from pathlib import Path

for f in Path("data/cache").glob("*.json"):
    try:
        json.loads(f.read_text(encoding="utf-8"))
    except Exception as e:
        print("BROKEN:", f.name, e)
        f.unlink()
        print("  deleted")
print("done")
