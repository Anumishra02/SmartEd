import json
import pathlib
import re
import pandas as pd
from rapidfuzz.distance import Levenshtein
from latex_norm import nl, expand

m = pd.read_csv("data/sample/manifest.csv")
m = m[m["subject"].isin(["Physics", "Chemistry", "Math"]) & (m["split"] == "dev")]
TOOLS = ("docling", "mineru")


def cands(tool, pid):
    f = pathlib.Path(f"data/sample/tool_out/{tool}/{pid}.formulas.json")
    if not f.exists():
        return None
    return expand(json.loads(f.read_text(encoding="utf-8")))


def best(g, cs):
    return max((1 - Levenshtein.normalized_distance(g, c) for c in cs), default=0.0)


ids = [r["id"] for _, r in m.iterrows()
       if all(cands(t, r["id"]) is not None for t in TOOLS)]
pool = {t: {i: cands(t, i) for i in ids} for t in TOOLS}

rows = []
for i in ids:
    gold = json.loads(pathlib.Path(f"data/sample/gold/{i}.json").read_text(encoding="utf-8"))
    for eq in gold["equations_latex"]:
        g = nl(eq)
        row = {"id": i[:18], "gold": eq[:32]}
        for t in TOOLS:
            row[t] = round(best(g, pool[t][i]), 2)
            others = [c for j in ids if j != i for c in pool[t][j]]
            row[t + "_chance"] = round(best(g, others), 2)
        rows.append(row)

df = pd.DataFrame(rows)


def status(r):
    d, k = r["docling"] >= 0.95, r["mineru"] >= 0.95
    return "both agree" if d and k else "one tool" if d or k else "neither"


df["status"] = df.apply(status, axis=1)
pathlib.Path("reports").mkdir(exist_ok=True)
df.to_csv("reports/compare_tools.csv", index=False)
print(df.to_string(index=False))
print("\n", df["status"].value_counts().to_string())
print("\nmeans:\n", df[["docling", "docling_chance", "mineru", "mineru_chance"]].mean().round(3).to_string())