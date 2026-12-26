import json
import pathlib
import sys

import pandas as pd
from rapidfuzz.distance import Levenshtein

sys.path.insert(0, "src/extraction")
from latex_norm_FROZEN import nl, expand
from formula_scoring_v2 import normalize_equation

m = pd.read_csv("data/sample/manifest.csv")
m = m[m["subject"].isin(["Physics", "Chemistry", "Math"]) & (m["split"] == "dev")]
rows = []
for tool in ("mineru", "docling"):
    for _, r in m.iterrows():
        f = pathlib.Path(f"data/sample/tool_out/{tool}/{r['id']}.formulas.json")
        g = pathlib.Path(f"data/sample/gold/{r['id']}.json")
        if not (f.exists() and g.exists()):
            continue
        forms = json.loads(f.read_text(encoding="utf-8"))
        eqs = json.loads(g.read_text(encoding="utf-8"))["equations_latex"]
        cs = expand(forms)
        v2c = [tuple(normalize_equation(x)) for x in forms]
        for eq in eqs:
            sim = max((1 - Levenshtein.normalized_distance(nl(eq), c) for c in cs), default=0)
            rows.append({"tool": tool, "id": r["id"], "gold": eq[:38],
                         "v1_sim": round(sim, 3), "v1_exact": sim == 1.0,
                         "v2_exact": tuple(normalize_equation(eq)) in v2c})
df = pd.DataFrame(rows)
print(df.groupby("tool")[["v1_exact", "v2_exact"]].agg(["sum", "count"]))
print()
print(df[df.v1_exact != df.v2_exact].to_string(index=False))