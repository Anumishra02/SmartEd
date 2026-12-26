"""Prepare and score protocol v2.0 formula adjudication runs.

The test path is opt-in and requires explicit gold confirmation. This program
never opens source PDFs or page images and never invokes an extraction reader.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import math
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

import formula_scoring_v2
from formula_scoring_v2 import NORMALIZER_VERSION, SCORER_VERSION, normalize_equation, score_formula_page

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = ROOT / "docs/final_protocol_v2.0.md"
TEST_GOLD = ROOT / "data/sample/gold_final"
TEST_DRAW = ROOT / "reports/final_protocol_v2.0_test_draw.json"
PROTOCOL_HASH_RECORD = ROOT / "reports/final_protocol_v2.0_retrieval.sha256"
DEV_GOLD = ROOT / "data/sample/gold"
DEV_MANIFEST = ROOT / "data/sample/manifest.csv"
BOOK_MANIFEST = ROOT / "data/manifest_books.csv"
DEV_PREDICTIONS = ROOT / "data/sample/tool_out"
ADJUDICATION_STATES = {"correct", "wrong", "not_found"}
PRECISION_STATES = {"correct", "wrong", "fragment", "duplicate"}
READERS = ("docling", "mineru_kit_local_vlm")
VERSION = "final-formula-evaluation-v2.0.1"
FROZEN_SCORER_SHA256 = "a0b6e7759bd87b0f5db1d332b3df5a91d8b2ca1d81c483477450615df1e6b182"
ADJ_FIELDS = [
    "reader", "page_id", "gold_equation_id", "gold_index", "gold_latex",
    "equation_type", "readable", "auto_status", "matched_candidate_index",
    "matched_candidate", "closest_candidate_index", "closest_candidate",
    "similarity_diagnostic", "adjudication_status", "error_type",
]
PRECISION_FIELDS = ["reader", "page_id", "candidate_index", "candidate_latex", "candidate_status"]
PAGE_FIELDS = [
    "reader", "page_id", "source_pdf", "source_sha256", "gold_count",
    "candidate_count", "automatic_matches", "automatic_recall",
    "human_correct", "human_wrong", "human_not_found", "human_recall",
]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def verify_frozen_protocol() -> str:
    current = sha256_file(PROTOCOL)
    recorded = PROTOCOL_HASH_RECORD.read_text(encoding="ascii").strip().split()[0]
    if current != recorded:
        raise ValueError("Current protocol hash differs from the recorded frozen protocol")
    return current


def verify_frozen_scorer() -> str:
    current = sha256_file(Path(formula_scoring_v2.__file__).resolve())
    if current != FROZEN_SCORER_SHA256:
        raise ValueError("Formula scorer differs from the scorer hash registered in protocol v2.0")
    return current


def row_fingerprint(row: dict[str, Any], fields: tuple[str, ...]) -> str:
    payload = {key: "" if row.get(key, "") is None else str(row.get(key, "")) for key in fields}
    return sha256_bytes(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8"))


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read valid JSON from {path}: {exc}") from exc


def validate_equations(page_id: str, equations: Any, *, final: bool) -> list[dict[str, Any]]:
    if not isinstance(equations, list):
        raise ValueError(f"{page_id}: equations must be a list")
    result: list[dict[str, Any]] = []
    for index, item in enumerate(equations, start=1):
        if final:
            if not isinstance(item, dict):
                raise ValueError(f"{page_id} equation {index}: expected an object")
            latex = item.get("latex")
            kind = item.get("type")
            readable = item.get("readable")
            if not isinstance(latex, str) or not latex.strip() or not normalize_equation(latex):
                raise ValueError(f"{page_id} equation {index}: empty or unusable LaTeX")
            if kind not in {"display", "inline"}:
                raise ValueError(f"{page_id} equation {index}: invalid type {kind!r}")
            if not isinstance(readable, bool):
                raise ValueError(f"{page_id} equation {index}: readable must be boolean")
        else:
            if not isinstance(item, str) or not item.strip() or not normalize_equation(item):
                raise ValueError(f"{page_id} equation {index}: empty or unusable LaTeX")
            latex, kind, readable = item, "", ""
        result.append({"latex": latex, "type": kind, "readable": readable, "index": index})
    return result


def dev_ids() -> set[str]:
    with DEV_MANIFEST.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream)
        return {
            row["id"] for row in rows
            if row.get("split") == "dev" and row.get("subject") in {"Physics", "Chemistry", "Math"}
        }


def frozen_test_ids() -> set[str]:
    draw = read_json(TEST_DRAW)
    groups = draw.get("selected_page_ids_by_stratum")
    if not isinstance(groups, dict):
        raise ValueError(f"Invalid frozen test draw: {TEST_DRAW}")
    selected = {page_id for ids in groups.values() for page_id in ids}
    if len(selected) != 15:
        raise ValueError(f"Frozen test draw contains {len(selected)} unique IDs, expected 15")
    return selected


def normalized_path(value: str) -> str:
    return value.replace("\\", "/").casefold().removeprefix("./")


def verify_test_manifest(pages: list[dict[str, Any]]) -> None:
    with DEV_MANIFEST.open(encoding="utf-8-sig", newline="") as stream:
        sample_rows = list(csv.DictReader(stream))
    with BOOK_MANIFEST.open(encoding="utf-8-sig", newline="") as stream:
        book_rows = list(csv.DictReader(stream))
    sample_by_id = {row["id"]: row for row in sample_rows}
    active_by_path = {
        normalized_path(row["pdf"]): row
        for row in book_rows if row.get("status") == "active"
    }
    for page in pages:
        pid = page["page_id"]
        sample = sample_by_id.get(pid)
        if not sample or sample.get("split") != "test" or sample.get("status") != "not_inspected_test":
            raise ValueError(f"{pid}: sample manifest is not marked test/not_inspected_test")
        source = normalized_path(page["source_pdf"])
        if normalized_path(sample.get("pdf", "")) != source:
            raise ValueError(f"{pid}: gold source path differs from the sample manifest")
        active = active_by_path.get(source)
        if not active:
            raise ValueError(f"{pid}: source PDF is not active in the book manifest")
        if active.get("source_sha256", "").casefold() != page["source_sha256"].casefold():
            raise ValueError(f"{pid}: gold source hash differs from the active source manifest")
        if sample.get("source_sha256", "").casefold() != page["source_sha256"].casefold():
            raise ValueError(f"{pid}: gold source hash differs from the sample manifest")


def load_pages(split: str, gold_dir: Path, page_ids: list[str] | None) -> list[dict[str, Any]]:
    if split == "test":
        if page_ids:
            raise ValueError("--page-ids is not accepted for the frozen test set")
        paths = sorted(gold_dir.glob("*.json"))
        if len(paths) != 15:
            raise ValueError(f"Expected all 15 final test gold files, found {len(paths)}")
        path_ids = {p.stem for p in paths}
        if path_ids != frozen_test_ids():
            raise ValueError("gold_final IDs differ from the frozen test draw")
        allowed = None
    else:
        allowed = dev_ids()
        requested = set(page_ids or [])
        if requested - allowed:
            raise ValueError(f"Non-development page IDs rejected: {sorted(requested - allowed)}")
        paths = sorted(gold_dir.glob("*.json"))
    pages: list[dict[str, Any]] = []
    seen: set[str] = set()
    for path in paths:
        if allowed is not None and path.stem not in allowed:
            continue
        if page_ids and path.stem not in set(page_ids):
            continue
        data = read_json(path)
        page_id = data.get("page_id", path.stem)
        if page_id != path.stem or page_id in seen:
            raise ValueError(f"Mismatched or duplicate page ID in {path}")
        seen.add(page_id)
        if split == "test":
            if data.get("split") != "test" or data.get("annotation_status") != "complete":
                raise ValueError(f"{page_id}: final gold must be complete and marked test")
            if not isinstance(data.get("source_pdf"), str) or not data["source_pdf"]:
                raise ValueError(f"{page_id}: source_pdf is missing from final gold")
            if not re.fullmatch(r"[0-9a-fA-F]{64}", str(data.get("source_sha256", ""))):
                raise ValueError(f"{page_id}: source_sha256 is missing or malformed")
            equations = validate_equations(page_id, data.get("equations"), final=True)
        else:
            if data.get("split", "dev") != "dev":
                raise ValueError(f"{page_id}: development gold has non-dev split metadata")
            equations = validate_equations(page_id, data.get("equations_latex"), final=False)
        pages.append({
            "page_id": page_id,
            "gold": equations,
            "source_pdf": data.get("source_pdf", ""),
            "source_sha256": data.get("source_sha256", ""),
            "gold_path": path,
            "gold_sha256": sha256_file(path),
        })
    if page_ids and seen != set(page_ids):
        raise ValueError(f"Requested development gold missing: {sorted(set(page_ids) - seen)}")
    if not pages:
        raise ValueError("No eligible gold pages found")
    return pages


def read_prediction(path: Path) -> list[str]:
    data = read_json(path)
    if not isinstance(data, list) or not all(isinstance(item, str) for item in data):
        raise ValueError(f"Expected a JSON array of formula strings: {path}")
    return data


def wilson(successes: int, total: int) -> tuple[float | None, float | None]:
    if not total:
        return None, None
    z = 1.959963984540054
    p = successes / total
    den = 1 + z * z / total
    center = (p + z * z / (2 * total)) / den
    margin = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / den
    return center - margin, center + margin


def _readers(value: str) -> list[str]:
    readers = [part.strip() for part in value.split(",") if part.strip()]
    if not readers or len(set(readers)) != len(readers) or any(not re.fullmatch(r"[A-Za-z0-9_-]+", r) for r in readers):
        raise argparse.ArgumentTypeError("readers must be unique comma-separated folder names")
    return readers


def make_adjudication_rows(pages: list[dict[str, Any]], readers: list[str], prediction_root: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    adjudication: list[dict[str, Any]] = []
    precision_pool: dict[str, list[dict[str, Any]]] = {reader: [] for reader in readers}
    page_cache: list[dict[str, Any]] = []
    for page in pages:
        for reader in readers:
            pred_path = prediction_root / reader / f"{page['page_id']}.formulas.json"
            if not pred_path.is_file():
                raise FileNotFoundError(f"Missing {reader} prediction for {page['page_id']}: {pred_path}")
            candidates = read_prediction(pred_path)
            score = score_formula_page([e["latex"] for e in page["gold"]], candidates)
            page_cache.append({
                "reader": reader, "page": page, "candidates": candidates,
                "score": score, "prediction_path": pred_path,
            })
            for comp in score.comparisons:
                gold = page["gold"][comp.gold_index - 1]
                exact_index = comp.exact_match_candidate_index
                automatic = "correct" if exact_index is not None else ("not_found" if score.candidate_count == 0 else "wrong")
                closest_index = comp.best_candidate_index
                adjudication.append({
                    "reader": reader,
                    "page_id": page["page_id"],
                    "gold_equation_id": f"{page['page_id']}_eq{comp.gold_index}",
                    "gold_index": comp.gold_index,
                    "gold_latex": gold["latex"],
                    "equation_type": gold["type"],
                    "readable": str(gold["readable"]).lower(),
                    "auto_status": automatic,
                    "matched_candidate_index": exact_index or "",
                    "matched_candidate": candidates[exact_index - 1] if exact_index else "",
                    "closest_candidate_index": closest_index or "",
                    "closest_candidate": comp.best_candidate or "",
                    "similarity_diagnostic": round(comp.best_candidate_similarity, 6),
                    "adjudication_status": "",
                    "error_type": "",
                })
            for candidate_index, candidate in enumerate(candidates, start=1):
                if normalize_equation(candidate):
                    precision_pool[reader].append({
                        "reader": reader, "page_id": page["page_id"],
                        "candidate_index": candidate_index, "candidate_latex": candidate,
                        "candidate_status": "",
                    })

    precision_rows: list[dict[str, Any]] = []
    for reader in readers:
        rng = np.random.Generator(np.random.PCG64(20261116))
        pool = sorted(precision_pool[reader], key=lambda r: (r["page_id"], r["candidate_index"]))
        take = min(40, len(pool))
        chosen = sorted(rng.choice(len(pool), size=take, replace=False).tolist()) if take else []
        precision_rows.extend(pool[i] for i in chosen)
    return adjudication, precision_rows, page_cache


def write_csv_exclusive(path: Path, fields: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="raise")
        writer.writeheader()
        writer.writerows(rows)


def _html_page(rows: list[dict[str, Any]], *, precision: bool) -> str:
    payload = json.dumps(rows, ensure_ascii=False).replace("</", "<\\/")
    image_root = "../../data/sample/images/"
    if precision:
        body = """<h2>Precision sample</h2><div id=rows></div><button onclick=download()>Download precision CSV</button>"""
        states = ["correct", "wrong", "fragment", "duplicate"]
        js = """
function item(r,i){return `<article><h3>${escapeHtml(r.page_id)} / candidate ${r.candidate_index}</h3><img src=\"../../data/sample/images/${encodeURIComponent(r.page_id)}.png\"><div class=math>\\\\(${escapeHtml(r.candidate_latex)}\\\\)</div><label>Status <select data-i=\"${i}\"><option value=\"\"></option>${states.map(x=>`<option ${r.candidate_status===x?'selected':''}>${x}</option>`).join('')}</select></label></article>`}
"""
        fields = PRECISION_FIELDS
    else:
        body = """<h2>Equation adjudication</h2><div id=rows></div><button onclick=download()>Download adjudication CSV</button>"""
        states = ["correct", "wrong", "not_found"]
        js = """
function item(r,i){return `<article><h3>${escapeHtml(r.reader)} | ${escapeHtml(r.page_id)} | ${escapeHtml(r.gold_equation_id)}</h3><img src=\"../../data/sample/images/${encodeURIComponent(r.page_id)}.png\"><h4>Gold</h4><div class=math>\\\\(${escapeHtml(r.gold_latex)}\\\\)</div><h4>Closest candidate</h4><div class=math>\\\\(${escapeHtml(r.closest_candidate)}\\\\)</div><p>Exact match candidate: ${escapeHtml(r.matched_candidate)}</p><label>Status <select data-i=\"${i}\"><option value=\"\"></option>${states.map(x=>`<option ${r.adjudication_status===x?'selected':''}>${x}</option>`).join('')}</select></label><label>Error type (required for wrong) <input data-error=\"${i}\" value=\"${escapeHtml(r.error_type)}\"></label></article>`}
"""
        fields = ADJ_FIELDS
    field_json = json.dumps(fields)
    return f'''<!doctype html><html><head><meta charset="utf-8"><title>Formula adjudication</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css">
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js"></script>
<style>body{{font:16px system-ui;max-width:1100px;margin:2em auto}}article{{border:1px solid #aaa;padding:1em;margin:1em 0}}img{{max-width:100%;max-height:500px;display:block}}.math{{margin:1em 0;white-space:pre-wrap}}label{{display:block;margin:.7em 0}}</style></head><body>{body}
<script>const data={payload},fields={field_json},states={json.dumps(states)};
function escapeHtml(s){{return String(s??'').replace(/[&<>\"']/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',"'":'&#39;'}}[c]))}}
{js}
document.getElementById('rows').innerHTML=data.map(item).join('');
if(window.renderMathInElement)renderMathInElement(document.body,{{delimiters:[{{left:'$$',right:'$$',display:true}},{{left:'\\\\[',right:'\\\\]',display:true}},{{left:'\\\\(',right:'\\\\)',display:false}}],throwOnError:false}});
function download(){{for(const s of document.querySelectorAll('select'))data[+s.dataset.i][{json.dumps('candidate_status' if precision else 'adjudication_status')}]=s.value;{'' if precision else "for(const x of document.querySelectorAll('input[data-error]'))data[+x.dataset.error].error_type=x.value;"}const csv=[fields.join(','),...data.map(r=>fields.map(k=>'\\"'+String(r[k]??'').replaceAll('\\"','\\"\\"')+'\\"').join(','))].join('\\r\\n');const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([csv],{{type:'text/csv'}}));a.download={json.dumps('precision_adjudication_filled.csv' if precision else 'human_adjudication_filled.csv')};a.click();URL.revokeObjectURL(a.href)}}
</script></body></html>'''


def create_run(args: argparse.Namespace) -> None:
    verify_frozen_protocol()
    verify_frozen_scorer()
    gold_dir = args.gold_dir.resolve()
    pages = load_pages(args.split, gold_dir, args.page_ids)
    if args.split == "test":
        if not args.gold_freeze:
            raise ValueError("Test preparation requires --gold-freeze from the separate freeze step")
        frozen = read_json(args.gold_freeze.resolve())
        if frozen.get("protocol_sha256") != sha256_file(PROTOCOL):
            raise ValueError("Protocol hash differs from the recorded gold freeze")
        current_gold_hashes = {p["page_id"]: p["gold_sha256"] for p in pages}
        if frozen.get("gold_sha256") != current_gold_hashes:
            raise ValueError("Current final gold hashes differ from the recorded freeze")
        if frozen.get("page_ids") != sorted(current_gold_hashes):
            raise ValueError("Gold freeze page IDs differ from the current final gold")
        verify_test_manifest(pages)
    readers = args.readers
    if args.split == "test" and set(readers) != set(READERS):
        raise ValueError("Frozen test evaluation requires exactly the Docling and MinerU readers")
    out = args.output_dir.resolve()
    if out.exists():
        raise FileExistsError(f"Refusing to overwrite existing run directory: {out}")
    prediction_root = args.predictions_root.resolve()
    if args.split == "test" and prediction_root == DEV_PREDICTIONS.resolve():
        raise ValueError("Test run cannot use the existing development prediction folder")
    adj_rows, precision_rows, page_cache = make_adjudication_rows(pages, readers, prediction_root)
    out.mkdir(parents=True, exist_ok=False)
    run_meta = {
        "run_kind": "preparation_only",
        "split": args.split,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "code_version": VERSION,
        "code_sha256": sha256_file(Path(__file__).resolve()),
        "scorer_sha256": sha256_file(Path(formula_scoring_v2.__file__).resolve()),
        "protocol_sha256": sha256_file(PROTOCOL),
        "gold_freeze_sha256": sha256_file(args.gold_freeze.resolve()) if args.split == "test" else None,
        "scorer_version": SCORER_VERSION,
        "normalizer_version": NORMALIZER_VERSION,
        "readers": readers,
        "page_count": len(pages),
        "gold_sha256": {p["page_id"]: p["gold_sha256"] for p in pages},
        "gold_equation_counts": {p["page_id"]: len(p["gold"]) for p in pages},
        "adjudication_immutable_sha256": {
            f"{r['reader']}:{r['page_id']}:{r['gold_equation_id']}": row_fingerprint(
                r, ("reader", "page_id", "gold_equation_id", "gold_index", "gold_latex", "equation_type", "readable", "auto_status", "matched_candidate_index", "matched_candidate", "closest_candidate_index", "closest_candidate", "similarity_diagnostic")
            ) for r in adj_rows
        },
        "precision_sample_immutable_sha256": {
            f"{r['reader']}:{r['page_id']}:{r['candidate_index']}": row_fingerprint(
                r, ("reader", "page_id", "candidate_index", "candidate_latex")
            ) for r in precision_rows
        },
        "source_hashes": {p["page_id"]: {"source_pdf": p["source_pdf"], "source_sha256": p["source_sha256"]} for p in pages},
        "prediction_sha256": {
            f"{x['reader']}:{x['page']['page_id']}": sha256_file(x["prediction_path"])
            for x in page_cache
        },
        "prediction_page_metrics": {
            f"{x['reader']}:{x['page']['page_id']}": {
                "candidate_count": x["score"].candidate_count,
                "automatic_matches": x["score"].exact_matches,
                "automatic_recall": x["score"].recall,
            }
            for x in page_cache
        },
        "precision_seed": 20261116,
        "precision_sample_counts": {reader: sum(r["reader"] == reader for r in precision_rows) for reader in readers},
        "primary_metric": "human correct / all gold equations; wrong and not_found are misses",
        "automatic_status_rule": "exact one-to-one match=correct; no normalized candidates=not_found; otherwise=wrong",
    }
    (out / "run_metadata.json").write_text(json.dumps(run_meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_csv_exclusive(out / "human_adjudication.csv", ADJ_FIELDS, adj_rows)
    write_csv_exclusive(out / "precision_adjudication.csv", PRECISION_FIELDS, precision_rows)
    for name, data, precision in (("human_adjudication.html", adj_rows, False), ("precision_adjudication.html", precision_rows, True)):
        (out / name).write_text(_html_page(data, precision=precision), encoding="utf-8", newline="\n")
    print(f"prepared split={args.split} pages={len(pages)} readers={len(readers)} equations={len(adj_rows)//len(readers)}")
    print(f"run={out}")


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def kappa(human: list[str], auto: list[str]) -> float | None:
    if not human:
        return None
    labels = sorted(ADJUDICATION_STATES)
    observed = sum(a == b for a, b in zip(human, auto)) / len(human)
    ph = Counter(human)
    pa = Counter(auto)
    expected = sum(ph[label] * pa[label] for label in labels) / (len(human) ** 2)
    return None if math.isclose(1 - expected, 0.0) else (observed - expected) / (1 - expected)


def score_run(args: argparse.Namespace) -> None:
    protocol_hash = verify_frozen_protocol()
    scorer_hash = verify_frozen_scorer()
    run_dir = args.run_dir.resolve()
    meta = read_json(run_dir / "run_metadata.json")
    if meta.get("protocol_sha256") != protocol_hash:
        raise ValueError("Run protocol hash does not match the current frozen protocol")
    if meta.get("scorer_sha256") != scorer_hash:
        raise ValueError("Frozen formula scorer changed since run preparation")
    if meta.get("code_sha256") != sha256_file(Path(__file__).resolve()):
        raise ValueError("Evaluation runner changed since run preparation")
    adj = read_csv(args.adjudication_csv.resolve())
    precision = read_csv(args.precision_csv.resolve())
    if adj and set(adj[0]) != set(ADJ_FIELDS):
        raise ValueError("Adjudication CSV columns do not match the generated template")
    if precision and set(precision[0]) != set(PRECISION_FIELDS):
        raise ValueError("Precision CSV columns do not match the generated template")
    if not adj:
        raise ValueError("No gold-equation adjudication rows exist")
    seen: set[tuple[str, str, str]] = set()
    for row in adj:
        key = (row["reader"], row["page_id"], row["gold_equation_id"])
        if key in seen:
            raise ValueError(f"Duplicate adjudication row: {key}")
        seen.add(key)
        fingerprint_key = f"{row['reader']}:{row['page_id']}:{row['gold_equation_id']}"
        if row_fingerprint(row, ("reader", "page_id", "gold_equation_id", "gold_index", "gold_latex", "equation_type", "readable", "auto_status", "matched_candidate_index", "matched_candidate", "closest_candidate_index", "closest_candidate", "similarity_diagnostic")) != meta["adjudication_immutable_sha256"].get(fingerprint_key):
            raise ValueError(f"Gold or automatic-match columns were changed for {key}")
        if row["auto_status"] not in ADJUDICATION_STATES:
            raise ValueError(f"Invalid automatic status for {key}: {row['auto_status']!r}")
        status = row["adjudication_status"].strip()
        if status not in ADJUDICATION_STATES:
            raise ValueError(f"Invalid or missing adjudication status for {key}: {status!r}")
        if status == "wrong" and not row["error_type"].strip():
            raise ValueError(f"wrong outcome requires error_type: {key}")
        if status != "wrong" and row["error_type"].strip():
            raise ValueError(f"error_type is only allowed for wrong outcomes: {key}")
    precision_seen: set[str] = set()
    for row in precision:
        fingerprint_key = f"{row['reader']}:{row['page_id']}:{row['candidate_index']}"
        if fingerprint_key in precision_seen:
            raise ValueError(f"Duplicate precision sample row: {fingerprint_key}")
        precision_seen.add(fingerprint_key)
        if row_fingerprint(row, ("reader", "page_id", "candidate_index", "candidate_latex")) != meta["precision_sample_immutable_sha256"].get(fingerprint_key):
            raise ValueError(f"Precision candidate was changed: {fingerprint_key}")
        if row["candidate_status"].strip() not in PRECISION_STATES:
            raise ValueError(f"Invalid or missing precision label: {row}")
    if precision_seen != set(meta["precision_sample_immutable_sha256"]):
        raise ValueError("Precision labels do not match the frozen candidate sample")

    reader_names = meta["readers"]
    expected_pages = meta["page_count"]
    # Empty-equation pages have no adjudication row, but remain in per-page output.
    expected_keys = {
        (reader, page_id, f"{page_id}_eq{index}")
        for reader in reader_names
        for page_id, count in meta["gold_equation_counts"].items()
        for index in range(1, count + 1)
    }
    if seen != expected_keys:
        raise ValueError(f"Adjudication rows differ from frozen gold: missing={sorted(expected_keys-seen)[:5]} extra={sorted(seen-expected_keys)[:5]}")

    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in adj:
        grouped[row["reader"]].append(row)
    agg: dict[str, Any] = {"metadata": meta, "readers": {}}
    per_page: list[dict[str, Any]] = []
    for reader in reader_names:
        rows = grouped.get(reader, [])
        counts = Counter(row["adjudication_status"] for row in rows)
        auto_counts = Counter(row["auto_status"] for row in rows)
        low, high = wilson(counts["correct"], len(rows))
        auto_low, auto_high = wilson(auto_counts["correct"], len(rows))
        human_states = [row["adjudication_status"] for row in rows]
        auto_states = [row["auto_status"] for row in rows]
        agreement = sum(h == a for h, a in zip(human_states, auto_states)) / len(rows) if rows else None
        type_results: dict[str, Any] = {}
        for kind in ("display", "inline"):
            subset = [row for row in rows if row["equation_type"] == kind]
            lo, hi = wilson(sum(r["adjudication_status"] == "correct" for r in subset), len(subset))
            type_results[kind] = {"correct": sum(r["adjudication_status"] == "correct" for r in subset), "total": len(subset), "recall": sum(r["adjudication_status"] == "correct" for r in subset) / len(subset) if subset else None, "wilson_95": [lo, hi]}
        p_rows = [row for row in precision if row["reader"] == reader]
        p_counts = Counter(row["candidate_status"] for row in p_rows)
        p_low, p_high = wilson(p_counts["correct"], len(p_rows))
        agg["readers"][reader] = {
            "human": {"counts": dict(counts), "correct": counts["correct"], "denominator": len(rows), "recall": counts["correct"] / len(rows) if rows else None, "wilson_95": [low, high], "display_inline": type_results, "error_type_counts": dict(Counter(r["error_type"] for r in rows if r["adjudication_status"] == "wrong"))},
            "automatic_normalized": {"counts": dict(auto_counts), "recall": auto_counts["correct"] / len(rows) if rows else None, "wilson_95": [auto_low, auto_high]},
            "automatic_vs_human": {"agreement_rate": agreement, "cohen_kappa": kappa(human_states, auto_states)},
            "precision_sample": {"counts": dict(p_counts), "correct": p_counts["correct"], "denominator": len(p_rows), "precision": p_counts["correct"] / len(p_rows) if p_rows else None, "wilson_95": [p_low, p_high]},
        }
        by_page: dict[str, list[dict[str, str]]] = defaultdict(list)
        for row in rows:
            by_page[row["page_id"]].append(row)
        for page_id in sorted(meta["gold_sha256"]):
            pr = by_page.get(page_id, [])
            page_meta = meta["source_hashes"][page_id]
            automatic_page = meta["prediction_page_metrics"][f"{reader}:{page_id}"]
            successes = sum(r["adjudication_status"] == "correct" for r in pr)
            auto_successes = sum(r["auto_status"] == "correct" for r in pr)
            per_page.append({
                "reader": reader, "page_id": page_id, "source_pdf": page_meta.get("source_pdf", ""),
                "source_sha256": page_meta.get("source_sha256", ""), "gold_count": len(pr),
                "candidate_count": automatic_page["candidate_count"], "automatic_matches": automatic_page["automatic_matches"],
                "automatic_recall": automatic_page["automatic_recall"] if automatic_page["automatic_recall"] is not None else "",
                "human_correct": successes, "human_wrong": sum(r["adjudication_status"] == "wrong" for r in pr),
                "human_not_found": sum(r["adjudication_status"] == "not_found" for r in pr),
                "human_recall": successes / len(pr) if pr else "",
            })
    # Aggregate across readers follows the same equation-level protocol denominator.
    all_rows = adj
    all_counts = Counter(row["adjudication_status"] for row in all_rows)
    all_human = [r["adjudication_status"] for r in all_rows]
    all_auto = [r["auto_status"] for r in all_rows]
    agg["overall"] = {
        "human_correct": all_counts["correct"], "human_denominator": len(all_rows),
        "human_recall": all_counts["correct"] / len(all_rows) if all_rows else None,
        "wilson_95": list(wilson(all_counts["correct"], len(all_rows))),
        "automatic_human_agreement_rate": sum(h == a for h, a in zip(all_human, all_auto)) / len(all_rows) if all_rows else None,
        "automatic_human_cohen_kappa": kappa(all_human, all_auto),
    }
    agg["adjudication_sha256"] = {
        "human_adjudication_csv": sha256_file(args.adjudication_csv.resolve()),
        "precision_adjudication_csv": sha256_file(args.precision_csv.resolve()),
    }
    for filename in ("aggregate_results.json", "per_page_results.csv"):
        if (run_dir / filename).exists():
            raise FileExistsError(f"Refusing to overwrite {run_dir / filename}")
    agg["scored_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (run_dir / "aggregate_results.json").write_text(json.dumps(agg, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_csv_exclusive(run_dir / "per_page_results.csv", PAGE_FIELDS, per_page)
    print(f"scored readers={len(reader_names)} human_rows={len(adj)} pages={expected_pages}")
    print(f"aggregate={run_dir / 'aggregate_results.json'}")
    print(f"per_page={run_dir / 'per_page_results.csv'}")


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(description=__doc__)
    commands = top.add_subparsers(dest="command", required=True)
    freeze = commands.add_parser("freeze", help="hash completed final gold before reading test reader outputs")
    freeze.add_argument("--gold-dir", type=Path, default=TEST_GOLD)
    freeze.add_argument("--output-file", type=Path, required=True)
    freeze.add_argument("--confirm-gold-typed", action="store_true", help="user confirmation gate")
    prepare = commands.add_parser("prepare", help="create human and precision adjudication sheets; do not score gold outcomes")
    prepare.add_argument("--split", required=True, choices=("dev", "test"))
    prepare.add_argument("--gold-dir", type=Path)
    prepare.add_argument("--predictions-root", type=Path)
    prepare.add_argument("--output-dir", type=Path, required=True)
    prepare.add_argument("--readers", type=_readers, default=list(READERS))
    prepare.add_argument("--page-ids", nargs="+", help="optional development-only subset")
    prepare.add_argument("--gold-freeze", type=Path, help="required for test; generated by freeze subcommand")
    score = commands.add_parser("score", help="score only after human CSV labels are completed")
    score.add_argument("--run-dir", type=Path, required=True)
    score.add_argument("--adjudication-csv", type=Path)
    score.add_argument("--precision-csv", type=Path)
    return top


def main() -> None:
    args = parser().parse_args()
    if args.command == "freeze":
        protocol_hash = verify_frozen_protocol()
        if not args.confirm_gold_typed:
            raise ValueError("Gold freeze requires --confirm-gold-typed")
        pages = load_pages("test", args.gold_dir.resolve(), None)
        verify_test_manifest(pages)
        payload = {
            "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "page_ids": sorted(p["page_id"] for p in pages),
            "gold_sha256": {p["page_id"]: p["gold_sha256"] for p in pages},
            "protocol_sha256": protocol_hash,
            "source_hashes": {p["page_id"]: p["source_sha256"] for p in pages},
            "gold_directory": str(args.gold_dir.resolve().relative_to(ROOT)),
            "purpose": "gold freeze only; no reader output read",
        }
        target = args.output_file.resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
        print(f"gold frozen: {len(pages)} pages; protocol_sha256={payload['protocol_sha256']}")
        print(f"freeze={target}")
    elif args.command == "prepare":
        args.gold_dir = args.gold_dir or (TEST_GOLD if args.split == "test" else DEV_GOLD)
        if args.split == "test" and args.predictions_root is None:
            raise ValueError("Test preparation requires an explicit new --predictions-root")
        args.predictions_root = args.predictions_root or DEV_PREDICTIONS
        create_run(args)
    else:
        args.adjudication_csv = args.adjudication_csv or (args.run_dir / "human_adjudication_filled.csv")
        args.precision_csv = args.precision_csv or (args.run_dir / "precision_adjudication_filled.csv")
        score_run(args)


if __name__ == "__main__":
    try:
        main()
    except (FileNotFoundError, FileExistsError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
