import json, sys
sys.stdout.reconfigure(encoding="utf-8")
for aid in ["2511.06465", "2406.17333", "1809.03557", "2102.13212"]:
    p = json.load(open(f"data/cache/{aid}.json", encoding="utf-8"))
    print("===", aid, p["title"])
    print(p["abstract"][:500])
    print()
