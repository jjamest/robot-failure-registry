import json, glob
for f in sorted(glob.glob("data/cache/*.json")):
    p = json.load(open(f, encoding="utf-8"))
    print(p["arxiv_id"], "|", p["title"][:100])
