import json
import pathlib
import re
import sys
import pandas as pd
from rapidfuzz.distance import Levenshtein
from latex_norm import nl, expand
TOOL = sys.argv[1] if len(sys.argv) > 1 else "docling"
m = pd.read_csv("data/sample/manifest.csv")
m = m[m["subject"].isin(["Physics", "Chemistry", "Math"]) & (m["split"] == "dev")]


def nl(s):
    s = s.replace("\u2212", "-").replace("&", "").replace("\\colon", ":")
    s = re.sub(r"\\begin\{array\}\{\w\}|\\end\{array\}", "", s)
    s = re.sub(r"\\(left|right|displaystyle|quad|,|;|!)", "", s)
    s = re.sub(r"\\(mathrm|text|mathit|operatorname|boldsymbol)\{([^}]*)\}", r"\2", s)
    s = s.replace("\\varepsilon", "\\epsilon")
    s = s.replace("\\overrightarrow", "\\vec").replace("\\overline", "\\vec")
    s = s.replace("\\dfrac", "\\frac").replace("\\tfrac", "\\frac")
    s = re.sub(r"\\ ", "", s)
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"^\([a-z]\)", "", s)
    s = re.sub(r"\{\{([^{}]*)\}\}", r"{\1}", s)
    return re.sub(r"\{(\w)\}", r"\1", s)

def candidates(pid):
    d = pathlib.Path(f"data/sample/tool_out/{TOOL}")
    f, t = d / f"{pid}.formulas.json", d / f"{pid}.txt"
    if f.exists():
        raw = json.loads(f.read_text(encoding="utf-8"))
    elif t.exists():
        raw = [l for l in t.read_text(encoding="utf-8").splitlines() if l.strip()]
    else:
        return None
    return expand(raw)


rows = []
for _, r in m.iterrows():
    cands = candidates(r["id"])
    if cands is None:
        continue
    gold = json.loads(pathlib.Path(f'data/sample/gold/{r["id"]}.json').read_text(encoding="utf-8"))
    for eq in gold["equations_latex"]:
        g = nl(eq)
        is_text_tool = not (pathlib.Path(
            f"data/sample/tool_out/{TOOL}/{r['id']}.formulas.json").exists())
        if is_text_tool:
            from rapidfuzz import fuzz
            best = fuzz.partial_ratio(g, "".join(cands)) / 100
        else:
            best = max((1 - Levenshtein.normalized_distance(g, c) for c in cands), default=0.0)
        rows.append({"id": r["id"], "book": f'{r["class"]}-{r["subject"]}-{r["part"]}',
                     "gold": eq[:40], "sim": round(best, 3), "exact": best == 1.0})

df = pd.DataFrame(rows)
if df.empty:
    raise SystemExit("No gold equations scored.")
pathlib.Path("reports").mkdir(exist_ok=True)
df.to_csv(f"reports/formulas_{TOOL}.csv", index=False)
print(df.to_string(index=False))
print("\nBy book:")
print(df.groupby("book")[["sim", "exact"]].mean().round(3))
print("\nmean similarity:", round(df["sim"].mean(), 3),
      "| exact match:", round(df["exact"].mean(), 3), "| n =", len(df))