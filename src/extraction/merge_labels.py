import csv, hashlib, pathlib

run = pathlib.Path("reports/heldout_formula_eval_2026-11-23")
tpl = run / "human_adjudication_template_backup.csv"
fil = pathlib.Path("data/human_adjudication_filled.csv")
out = run / "human_adjudication_filled.csv"
EDIT = ("adjudication_status", "error_type")


def load(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        r = csv.DictReader(f)
        return r.fieldnames, list(r)


th, t = load(tpl)
fh, f = load(fil)
key = lambda r: (r["reader"], r["page_id"], r["gold_equation_id"])
fm = {key(r): r for r in f}
assert len(fm) == len(f) == len(t) and set(fm) == {key(r) for r in t}
for r in t:
    for c in EDIT:
        r[c] = fm[key(r)][c]
with open(out, "w", encoding="utf-8", newline="") as o:
    w = csv.DictWriter(o, fieldnames=th)
    w.writeheader()
    w.writerows(t)
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()[:16]
print("template", sha(tpl), "| labels from", sha(fil), "| merged", sha(out))