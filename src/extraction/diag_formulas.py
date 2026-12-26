import json
import pathlib
import sys
import pandas as pd
from rapidfuzz.distance import Levenshtein
from latex_norm import nl, expand

TOOL = sys.argv[1] if len(sys.argv) > 1 else "mineru"
m = pd.read_csv("data/sample/manifest.csv")
m = m[m["subject"].isin(["Physics", "Chemistry", "Math"]) & (m["split"] == "dev")]

for _, r in m.iterrows():
    f = pathlib.Path(f"data/sample/tool_out/{TOOL}/{r['id']}.formulas.json")
    if not f.exists():
        continue
    cs = expand(json.loads(f.read_text(encoding="utf-8")))
    gold = json.loads(pathlib.Path(f"data/sample/gold/{r['id']}.json").read_text(encoding="utf-8"))
    for eq in gold["equations_latex"]:
        g = nl(eq)
        best = max(cs, key=lambda c: 1 - Levenshtein.normalized_distance(g, c), default="")
        sim = 1 - Levenshtein.normalized_distance(g, best) if best else 0
        if sim < 1.0:
            print(r["id"], f"  sim {sim:.3f}")
            print("  GOLD:", g)
            print("  TOOL:", best[:150])