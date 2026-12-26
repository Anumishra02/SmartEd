import json
import pathlib

ok = empty = bad = 0
for f in sorted(pathlib.Path("data/sample/gold").glob("*.json")):
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        print("BROKEN:", f.name, e)
        bad += 1
        continue
    if d["text_excerpt"].strip():
        ok += 1
    else:
        empty += 1
print(f"filled={ok}  empty={empty}  broken={bad}")