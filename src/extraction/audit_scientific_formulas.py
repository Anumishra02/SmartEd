"""Preserve development PDF pages and audit saved MinerU and gold-crop recognition."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from html import escape
import json
from math import ceil, floor
from pathlib import Path
import re

import pymupdf
from PIL import Image

from formula_scoring_v2 import normalize_equation, score_formula_page
from mineru_formulas import formula_candidates
from pdf_source_guard import ROOT, sha256_file, verify_manifest_row

SAMPLE = ROOT / "data/sample"
OUTPUT = ROOT / "data/extracted"
DPIS = (200, 300, 400)
MARKDOWN_MATH = re.compile(r"(?<!\\)\$\$(.+?)(?<!\\)\$\$|(?<![\\$])\$(?!\$)([^\n]+?)(?<![\\$])\$(?!\$)", re.S)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    def encode(item):
        return item.hex() if isinstance(item, bytes) else list(item)

    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=encode) + "\n", encoding="utf-8")


def valid_bbox(box):
    return (isinstance(box, list) and len(box) == 4
            and all(isinstance(v, (float, int)) and 0 <= v <= 1 for v in box)
            and box[0] < box[2] and box[1] < box[3])


def development_pages():
    with (SAMPLE / "manifest.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    # Compare physical source pages as well as IDs when protecting the split.
    draw = read_json(ROOT / "reports/final_protocol_v2.0_test_draw.json")
    heldout_ids = {pid for group in draw["selected_page_ids_by_stratum"].values() for pid in group}
    if len(heldout_ids) != 15 or not heldout_ids <= {row["id"] for row in rows}:
        raise ValueError("The sample manifest must contain every page in the frozen test draw")
    heldout_pages = {(row["source_sha256"], int(row["page"])) for row in rows if row["id"] in heldout_ids}
    for row in sorted(rows, key=lambda row: row["id"]):
        if row["split"] != "dev" or row["status"] != "active" or row["subject"] not in {"Physics", "Chemistry", "Math"}:
            continue
        pid, page_no = row["id"], int(row["page"])
        if pid in heldout_ids or (row["source_sha256"], page_no) in heldout_pages:
            continue
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", pid):
            raise ValueError(f"Invalid development page ID: {pid!r}")
        gold_path = SAMPLE / "gold_v2" / f"{pid}.json"
        if not gold_path.is_file():
            continue
        gold = read_json(gold_path)
        if gold.get("box_status") != "human_confirmed":
            continue
        source = gold["box_source_page"]
        formulas = list(zip(gold["equations_latex"], gold["equation_types"], gold["equation_boxes"], strict=True))
        if (gold["id"] != pid or gold["box_coordinate_system"] != "normalized_top_left_xyxy"
                or (ROOT / source["source_pdf"]).resolve() != (ROOT / row["pdf"]).resolve()
                or int(source["pdf_page_number_1based"]) != page_no
                or any(not normalize_equation(latex) or kind not in {"display", "inline"}
                       or not valid_bbox(box) for latex, kind, box in formulas)):
            raise ValueError(f"Invalid gold provenance or annotation for {pid}")
        verify_manifest_row(row)
        yield row, gold_path, gold, formulas


def preserve_page(row, gold_path, gold, formulas, out):
    pid = row["id"]
    folder = out / pid
    folder.mkdir()
    with pymupdf.open(ROOT / row["pdf"]) as document:
        page = document[int(row["page"]) - 1]
        reference = page.get_pixmap(dpi=gold["box_source_page"]["render_dpi"], alpha=False)
        if [reference.width, reference.height] != gold["box_image_size"]:
            raise ValueError(f"Gold reference dimensions differ from the source render for {pid}")
        write_json(folder / "source.json", {
            "page_id": pid, "pdf": row["pdf"], "pdf_page_1based": int(row["page"]),
            "source_sha256": row["source_sha256"], "gold_sha256": sha256_file(gold_path),
            "native_coordinates": "unrotated_top_left_points",
            "rotation_matrix": list(page.rotation_matrix), "page_rect": list(page.rect),
            "native_text": page.get_text("rawdict", flags=pymupdf.TEXTFLAGS_RAWDICT & ~pymupdf.TEXT_PRESERVE_IMAGES),
            "vector_paths": page.get_drawings(), "embedded_image_regions": page.get_image_info(hashes=True),
        })
        crops = [dict(gold_index=i, latex=latex, type=kind, bbox=box, renders={})
                 for i, (latex, kind, box) in enumerate(formulas, 1)]
        for dpi in DPIS:
            pixmap = page.get_pixmap(dpi=dpi, alpha=False)
            image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
            if dpi == 300:
                pixmap.save(folder / "page-300.png")
            for crop in crops:
                x0, y0, x1, y1 = crop["bbox"]
                pixels = [floor(x0 * image.width), floor(y0 * image.height),
                          ceil(x1 * image.width), ceil(y1 * image.height)]
                name = f"gold-{crop['gold_index']:03d}-{dpi}.png"
                image.crop(pixels).save(folder / name, dpi=(dpi, dpi))
                crop["renders"][dpi] = {"image": name, "pixel_bbox": pixels, "page_size": list(image.size)}
    return crops


def box_matches(gold, candidates, threshold=0.5):
    """Maximize the count of same-type matches, then total overlap."""
    from scipy.optimize import linear_sum_assignment

    eligible = [c for c in candidates if valid_bbox(c["bbox"])]
    if not gold or not eligible:
        return {}
    overlaps = []
    for region in gold:
        gold_rect = pymupdf.Rect(region["bbox"])
        row = []
        for candidate in eligible:
            candidate_rect = pymupdf.Rect(candidate["bbox"])
            intersection = (gold_rect & candidate_rect).get_area()
            union = gold_rect.get_area() + candidate_rect.get_area() - intersection
            iou = intersection / union
            row.append(iou if region["type"] == candidate["type"] and iou >= threshold else 0)
        overlaps.append(row)
    bonus = min(len(gold), len(eligible)) + 1
    rows, cols = linear_sum_assignment([[bonus + v if v else 0 for v in line] for line in overlaps], maximize=True)
    return {gold[i]["gold_index"]: {"iou": overlaps[i][j], "candidate": eligible[j]}
            for i, j in zip(rows, cols) if overlaps[i][j]}


def audit_mineru(path, page_number, gold, folder):
    from mineru.parser.base import ParseResult

    raw = path.read_text(encoding="utf-8")
    payload = json.loads(raw)
    if len(payload["pages"]) != 1 or payload["pages"][0]["page_idx"] != page_number - 1:
        raise ValueError(f"Unexpected original page index in {path}")
    candidates = formula_candidates(payload["pages"][0])
    markdown = ParseResult.from_json(raw).markdown()
    (folder / "mineru.md").write_text(markdown, encoding="utf-8")
    json_math = Counter((c["type"], normalize_equation(c["latex"])) for c in candidates)
    md_math = Counter(("display" if display is not None else "inline", normalize_equation(display or inline))
                      for display, inline in (match.groups() for match in MARKDOWN_MATH.finditer(markdown)))
    by_box = box_matches(gold, candidates)
    audit = {"raw_json": str(path.relative_to(ROOT)), "raw_sha256": sha256_file(path),
             "mineru_settings": payload.get("extensions", {}).get("mineru", {}),
             "json_only": list((json_math - md_math).items()), "markdown_only": list((md_math - json_math).items()),
             "candidates": candidates, "metrics": {}}
    legacy = score_formula_page([g["latex"] for g in gold],
                                [c["latex"] for c in candidates if c["type"] == "display"])
    legacy_hits = {c.gold_index for c in legacy.comparisons if c.exact_match_candidate_index is not None}
    for kind in ("display", "inline"):
        typed_gold = [g for g in gold if g["type"] == kind]
        typed_candidates = [c for c in candidates if c["type"] == kind]
        formulas = [g["latex"] for g in typed_gold]
        score = score_formula_page(formulas, [c["latex"] for c in typed_candidates])
        audit["metrics"][kind] = {
            "gold": len(typed_gold), "candidates": len(typed_candidates),
            "legacy_display_only_exact_hits": sum(g["gold_index"] in legacy_hits for g in typed_gold),
            "typed_exact_hits": score.exact_matches,
            "candidates_with_boxes": sum(valid_bbox(c["bbox"]) for c in typed_candidates),
            "gold_box_hits": sum(g["gold_index"] in by_box for g in typed_gold),
        }
        for g, comparison in zip(typed_gold, score.comparisons, strict=True):
            g["mineru"] = {"box_match": by_box.get(g["gold_index"]),
                           "best_latex": comparison.best_candidate, "best_similarity": comparison.best_candidate_similarity,
                           "exact_match": comparison.exact_match_candidate_index is not None}
    return audit


def run_mineru_basic(row, folder):
    from mineru.parser import parse

    # The local API directly accepts the original page range, retaining its index.
    verify_manifest_row(row)
    folder.mkdir()
    path = folder / "middle.json"
    result = parse(ROOT / row["pdf"], tier="basic", ocr_mode="auto", page_range=row["page"])
    path.write_text(result.to_json(), encoding="utf-8")
    return path


def recognize_crops(pages, output, model_dir):
    import numpy as np
    from mineru.model.mfr.pp_formulanet_plus_m_onnx import PPFormulaNetPlusMONNX

    weights = model_dir / "PP-FormulaNet_plus-M.onnx"
    config = model_dir / "PP-FormulaNet_plus-M_inference.yml"
    model = PPFormulaNetPlusMONNX(str(weights), str(config), device="cpu", intra_op_num_threads=4)
    cases = [(pid, crop, dpi) for pid, page in pages.items() for crop in page["gold"] for dpi in DPIS]
    for start in range(0, len(cases), 8):
        batch = cases[start:start + 8]
        images = []
        for pid, crop, dpi in batch:
            with Image.open(output / pid / crop["renders"][dpi]["image"]) as image:
                images.append(np.asarray(image.convert("RGB")))
        boxes = [[{"label": f"{crop['type']}_formula", "bbox": [0, 0, image.shape[1], image.shape[0]]}]
                 for (_, crop, _), image in zip(batch, images, strict=True)]
        predictions = model.batch_predict(boxes, images)
        for (_, crop, dpi), result in zip(batch, predictions, strict=True):
            latex = result[0]["latex"]
            comparison = score_formula_page([crop["latex"]], [latex]).comparisons[0]
            crop["renders"][dpi].update(prediction=latex, normalized_exact=comparison.exact_match_candidate_index is not None,
                                        token_similarity=comparison.best_candidate_similarity)
    return {"model": "PP-FormulaNet-Plus-M ONNX", "weights_sha256": sha256_file(weights),
            "config_sha256": sha256_file(config)}


def write_review(output, pages):
    sections = []
    for pid, page in pages.items():
        overlays, rows = [], []
        for kind, regions in (("gold", page["gold"]), ("prediction", page.get("mineru_basic", page.get("mineru", {})).get("candidates", []))):
            for region in regions:
                if valid_bbox(region["bbox"]):
                    x0, y0, x1, y1 = region["bbox"]
                    label = escape(f"{kind.title()} {region.get('gold_index', '')} {region['latex']}", quote=True)
                    overlays.append(f'<span class="{kind}" title="{label}" style="left:{x0:%};top:{y0:%};'
                                    f'width:{x1 - x0:%};height:{y1 - y0:%}"></span>')
        for gold in page["gold"]:
            crop = gold["renders"].get(300) or gold["renders"]["300"]
            predicted = crop.get("prediction")
            if predicted is None:
                result = ""
            else:
                status = "Normalized match" if crop["normalized_exact"] else "Review transcription"
                result = f'<p><strong>{status}</strong> <code>{escape(predicted)}</code></p>'
            rows.append(f'<li><strong>{escape(gold["type"].title())}</strong> '
                        f'<code>{escape(gold["latex"])}</code>{result}'
                        f'<img class="crop" loading="lazy" src="{pid}/{crop["image"]}" alt="Gold formula crop"></li>')
        sections.append(f'<details><summary>{pid}</summary><div class="page">'
                        f'<img loading="lazy" src="{pid}/page-300.png" alt="Source page {pid}">'
                        f'{"".join(overlays)}</div><ol>{"".join(rows)}</ol></details>')
    (output / "review.html").write_text("""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>SmartEd formula review</title>
<style>
body { max-width: 70rem; padding: 0 1rem 3rem; margin: auto; font: 1rem/1.5 system-ui; color: #172233; }
details { border-top: 1px solid #ccd5df; padding: .65rem 0; }
summary { cursor: pointer; font-weight: 600; padding: .25rem; }
.page { position: relative; width: min(100%, 54rem); }
.page img { display: block; width: 100%; }
.page span { position: absolute; box-sizing: border-box; }
.gold { border: 2px solid #067448; }
.prediction { border: 2px dashed #9a3805; }
.crop { display: block; max-width: 100%; margin: .5rem 0 1rem; }
code { overflow-wrap: anywhere; }
</style>
<h1>Development formula review</h1>
<p>Solid green boxes mark gold regions. Dashed orange boxes mark MinerU regions with coordinates.</p>
<p>Crop transcriptions, where available, use PP-FormulaNet at 300 DPI.</p>
""" + "\n".join(sections) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_id", help="Name for a new private folder under data/extracted")
    parser.add_argument("--pp-formulanet-dir", type=Path, help="Local MinerU formula ONNX and YAML directory")
    parser.add_argument("--mineru-basic", action="append", default=[], metavar="DEV_PAGE_ID",
                        help="Also run the local MinerU basic tier on this development page (repeatable)")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", args.run_id):
        parser.error("run_id may contain only letters, digits, '_' and '-'")
    selected_pages = list(development_pages())
    if not selected_pages:
        raise RuntimeError("No eligible development pages have human-confirmed boxes")
    unknown = set(args.mineru_basic) - {row["id"] for row, *_ in selected_pages}
    if unknown:
        parser.error(f"MinerU basic requires eligible dev page IDs: {', '.join(sorted(unknown))}")
    output = OUTPUT / args.run_id
    output.mkdir(exist_ok=False)
    pages = {}
    for row, gold_path, gold, formulas in selected_pages:
        pid = row["id"]
        crops = preserve_page(row, gold_path, gold, formulas, output)
        pages[pid] = {"gold": crops}
        raw_paths = sorted((SAMPLE / "tool_out/mineru_kit_chemistry" / pid).glob("*.json"))
        if len(raw_paths) > 1:
            raise ValueError(f"Multiple saved MinerU files for {pid}")
        if raw_paths:
            pages[pid]["mineru"] = audit_mineru(raw_paths[0], int(row["page"]), crops, output / pid)
    manifest = {"split": "dev", "crop_dpis": DPIS, "pymupdf_version": pymupdf.__version__, "pages": pages}
    write_json(output / "audit.json", manifest)
    if args.mineru_basic:
        for row, *_ in selected_pages:
            pid = row["id"]
            if pid in args.mineru_basic:
                folder = output / pid / "mineru-basic"
                raw_path = run_mineru_basic(row, folder)
                basic_gold = [{k: v for k, v in g.items() if k != "mineru"} for g in pages[pid]["gold"]]
                basic = audit_mineru(raw_path, int(row["page"]), basic_gold, folder)
                basic["gold_comparisons"] = [g["mineru"] for g in basic_gold]
                pages[pid]["mineru_basic"] = basic
        write_json(output / "audit.json", manifest)
    if args.pp_formulanet_dir:
        manifest["recognizer"] = recognize_crops(pages, output, args.pp_formulanet_dir)
        write_json(output / "recognition.json", manifest)
    write_review(output, pages)
    print(f"Saved {len(pages)} development pages to {output}")


if __name__ == "__main__":
    main()
