from __future__ import annotations

import base64
import csv
import hashlib
import html
import io
import json
import random
import tarfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "reports/heldout_formula_eval_2026-11-23"
SOURCE = ROOT / "data/human_adjudication_filled.csv"
ARCHIVE = ROOT / ".audit_tmp/katex-0.16.11.tgz"
SEED = 42


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def main() -> None:
    rows = read_rows(SOURCE)
    correct = [row for row in rows if row["adjudication_status"] == "correct"]
    hard = [
        row for row in rows
        if row["adjudication_status"] in {"wrong", "not_found"}
        and float(row["similarity_diagnostic"] or 0) >= 0.8
    ]
    rng = random.Random(SEED)
    selected = rng.sample(correct, 20) + rng.sample(hard, min(20, len(hard)))
    rng.shuffle(selected)

    key_rows: list[dict[str, str]] = []
    blind_rows: list[dict[str, str]] = []
    for index, row in enumerate(selected, 1):
        audit_id = f"A{index:03d}"
        key_rows.append({
            "audit_id": audit_id,
            "reader": row["reader"],
            "page_id": row["page_id"],
            "gold_equation_id": row["gold_equation_id"],
            "automatic_status": row["auto_status"],
            "existing_label": row["adjudication_status"],
            "similarity_diagnostic": row["similarity_diagnostic"],
            "sampling_stratum": "correct" if row["adjudication_status"] == "correct" else "wrong_or_not_found_similarity_ge_0.8",
        })
        blind_rows.append({
            "audit_id": audit_id,
            "page_id": row["page_id"],
            "gold_latex": row["gold_latex"],
            "candidate_latex": row["closest_candidate"],
        })

    with (RUN / "audit_key.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(key_rows[0]))
        writer.writeheader()
        writer.writerows(key_rows)

    payload = json.dumps(blind_rows, ensure_ascii=False).replace("</", "<\\/")
    with tarfile.open(ARCHIVE, "r:gz") as archive:
        assets = {
            member.name: archive.extractfile(member).read()
            for member in archive.getmembers()
            if member.isfile() and member.name.startswith("package/dist/")
        }
    katex_js = assets["package/dist/katex.min.js"].decode("utf-8")
    katex_css = assets["package/dist/katex.min.css"].decode("utf-8")
    for name, data in assets.items():
        if "/fonts/" not in name:
            continue
        font_name = name.rsplit("/", 1)[-1]
        font_mime = "font/woff2" if font_name.endswith(".woff2") else "font/woff"
        uri = f"data:{font_mime};base64," + base64.b64encode(data).decode("ascii")
        katex_css = katex_css.replace("fonts/" + font_name, uri)
    css = """
body{font:16px system-ui;max-width:1100px;margin:2em auto;padding:0 1rem;color:#222}
article{border:1px solid #aaa;border-radius:8px;padding:1rem;margin:1rem 0}
img{max-width:100%;max-height:540px;display:block;cursor:zoom-in;margin:1rem 0}
.math{margin:1em 0;white-space:pre-wrap;overflow-x:auto}.controls{position:sticky;top:0;background:white;padding:.8rem;border-bottom:1px solid #ddd;z-index:2}
button,select{font:inherit;padding:.45rem}.zoom{display:none;position:fixed;inset:0;background:#111e;z-index:5;align-items:center;justify-content:center;cursor:zoom-out}
.zoom img{max-width:96vw;max-height:96vh;object-fit:contain;cursor:zoom-out}
"""
    document = f'''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Blind formula audit</title><style>{katex_css}\n{css}</style></head><body>
<h1>Blind formula audit</h1><p>Judge whether the displayed candidate expresses the gold equation correctly.</p>
<div class="controls"><button id="download">Download audit labels CSV</button> <span id="progress"></span></div><div id="rows"></div>
<div class="zoom" id="zoom"><img alt="Zoomed page"></div>
<script>{katex_js}</script><script>
const data={payload};
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
const root=document.getElementById('rows');
root.innerHTML=data.map((r,i)=>`<article><h2>Audit item ${{i+1}}</h2><img src="../../data/sample/images/${{encodeURIComponent(r.page_id)}}.png" alt="Page image" onclick="zoomImage(this.src)"><h3>Gold equation</h3><div class="math" data-math="${{esc(r.gold_latex)}}"></div><h3>Candidate</h3><div class="math" data-math="${{esc(r.candidate_latex)}}"></div><label>Judgment <select data-id="${{r.audit_id}}"><option value=""></option><option value="correct">Correct</option><option value="not_correct">Not correct</option></select></label></article>`).join('');
for(const el of document.querySelectorAll('[data-math]'))katex.render(el.dataset.math,el,{{throwOnError:false,displayMode:true}});
function zoomImage(src){{const z=document.getElementById('zoom');z.querySelector('img').src=src;z.style.display='flex'}}
document.getElementById('zoom').onclick=()=>document.getElementById('zoom').style.display='none';
function progress(){{const selects=[...document.querySelectorAll('select[data-id]')];document.getElementById('progress').textContent=selects.filter(x=>x.value).length+' / '+selects.length+' labeled'}}
document.querySelectorAll('select').forEach(x=>x.onchange=progress);
document.getElementById('download').onclick=()=>{{const rows=[...document.querySelectorAll('select[data-id]')].map(x=>({{audit_id:x.dataset.id,audit_label:x.value}}));if(rows.some(x=>!x.audit_label)){{alert('Label every row before exporting.');return}}const csv='audit_id,audit_label\\r\\n'+rows.map(x=>`"${{x.audit_id}}","${{x.audit_label}}"`).join('\\r\\n');const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([csv],{{type:'text/csv'}}));a.download='audit_labels_filled.csv';a.click();URL.revokeObjectURL(a.href)}};
</script></body></html>'''
    (RUN / "audit_sheet.html").write_text(document, encoding="utf-8", newline="\n")
    print(f"audit rows={len(selected)} correct={len(correct)} eligible_hard={len(hard)} sampled_hard={min(20,len(hard))}")
    print(f"katex=0.16.11 embedded bytes={len(katex_js)+len(katex_css)}")
    print(f"html_sha256={hashlib.sha256((RUN / 'audit_sheet.html').read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
