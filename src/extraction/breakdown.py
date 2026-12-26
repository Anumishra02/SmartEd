import numpy as np, pandas as pd, pathlib

run = pathlib.Path("reports/heldout_formula_eval_2026-11-23")
d = pd.read_csv(run / "human_adjudication_filled.csv", dtype=str).fillna("")
d["hit"] = d.adjudication_status.eq("correct")
d["sim"] = pd.to_numeric(d.similarity_diagnostic, errors="coerce")
d["subject"] = d.page_id.str.extract(r"_(Chemistry|Math|Physics)")[0]
d["etype"] = d.equation_type.replace("", "unset")
rng = np.random.default_rng(42)


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    dn = 1 + z * z / n
    c = (p + z * z / (2 * n)) / dn
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / dn
    return round(c - h, 3), round(c + h, 3)


print("=== recall by reader / subject / equation type ===")
for keys in (["reader"], ["reader", "subject"], ["reader", "etype"]):
    print(d.groupby(keys).hit.agg(["sum", "count", "mean"]).round(3), "\n")

print("=== automatic status vs human label ===")
print(pd.crosstab(d.auto_status, d.adjudication_status), "\n")

print("=== misses by closest-candidate similarity (automatic diagnostic) ===")
d["bucket"] = pd.cut(d.sim, [-0.01, 0.5, 0.8, 1.01], labels=["<0.5", "0.5-0.8", ">=0.8"])
print(d[~d.hit].groupby(["reader", "bucket"], observed=False).size().unstack(fill_value=0), "\n")

print("=== paired comparison on the same equations ===")
readers = sorted(d.reader.unique())
a, b = readers[0], readers[1]
w = d.pivot_table(index=["page_id", "gold_equation_id"], columns="reader",
                  values="hit", aggfunc="first").reset_index()
w[a], w[b] = w[a].astype(bool), w[b].astype(bool)
print(a, "vs", b)
print("both correct :", int((w[a] & w[b]).sum()))
print("only", a, ":", int((w[a] & ~w[b]).sum()))
print("only", b, ":", int((~w[a] & w[b]).sum()))
print("neither      :", int((~w[a] & ~w[b]).sum()))
print("union recall :", round((w[a] | w[b]).mean(), 3))
w["diff"] = w[a].astype(int) - w[b].astype(int)
p = w.groupby("page_id")["diff"].agg(["sum", "count"])
s, c = p["sum"].to_numpy(), p["count"].to_numpy()
idx = rng.integers(0, len(p), (10000, len(p)))
diff = s[idx].sum(1) / c[idx].sum(1)
print("paired difference (first minus second):", round(s.sum() / c.sum(), 3),
      np.percentile(diff, [2.5, 97.5]).round(3), "\n")

print("=== precision sample ===")
pr = pd.read_csv(run / "precision_adjudication_filled.csv", dtype=str)
t = pr.groupby(["reader", "candidate_status"]).size().unstack(fill_value=0)
print(t)
for rd, row in t.iterrows():
    n = int(row.sum())
    k = int(row.get("correct", 0))
    lenient_n = k + int(row.get("wrong", 0))
    print(rd, "strict", round(k / n, 3), wilson(k, n),
          "| lenient (no fragments or duplicates)",
          round(k / lenient_n, 3) if lenient_n else None, wilson(k, lenient_n))