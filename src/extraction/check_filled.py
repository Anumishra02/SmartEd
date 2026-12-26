import csv, collections, pathlib

run = pathlib.Path("reports/heldout_formula_eval_2026-11-23")
tpl = run / "human_adjudication_template_backup.csv"
fil = pathlib.Path("data/human_adjudication_filled.csv")
EDIT = {"adjudication_status", "error_type"}


def load(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        r = csv.DictReader(f)
        return r.fieldnames, list(r)


th, t = load(tpl)
fh, f = load(fil)
k = lambda r: (r["reader"], r["page_id"], r["gold_equation_id"])
tm, fm = {k(r): r for r in t}, {k(r): r for r in f}
print("rows", len(t), len(f), "| same keys:", set(tm) == set(fm), "| same headers:", th == fh)
diff, ex = collections.Counter(), {}
for key, a in tm.items():
    b = fm.get(key)
    if not b:
        continue
    for c in th:
        if c not in EDIT and a[c] != b.get(c):
            diff[c] += 1
            ex.setdefault(c, (key, a[c][:70], b.get(c, "")[:70]))
print("non-editable columns that differ:", dict(diff) or "none")
for c, (key, a, b) in ex.items():
    print(f"\n{c} {key}\n  template: {a!r}\n  filled  : {b!r}")
print("\nstatus:", collections.Counter(r["adjudication_status"] for r in f))
print("error types of wrong rows:",
      collections.Counter(r["error_type"] for r in f if r["adjudication_status"] == "wrong").most_common(8))
for rd in sorted({r["reader"] for r in f}):
    rows = [r for r in f if r["reader"] == rd]
    print(rd, "correct", sum(r["adjudication_status"] == "correct" for r in rows), "of", len(rows))