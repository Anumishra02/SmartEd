"""Compare local formula recognizers on the saved 200-DPI development crops."""
from __future__ import annotations

import argparse
from collections import Counter
from html import escape
from importlib.metadata import version
import os
from pathlib import Path
from statistics import mean, median
from time import perf_counter
from unicodedata import name as unicode_name
from xml.etree import ElementTree

from rapidfuzz.distance import Levenshtein

from audit_scientific_formulas import OUTPUT, development_pages, read_json, write_json
from formula_scoring_v2 import normalize_equation
from pdf_source_guard import sha256_file

SIGNED_OPERATORS = frozenset("+−-±∓")
SCRIPT_TAGS = {"msub": ("subscript",), "msup": ("superscript",),
               "msubsup": ("subscript", "superscript")}


def load_cases(baseline):
    manifest = read_json(baseline)
    if manifest.get("split") != "dev":
        raise ValueError("Expected a development-only recognition manifest")
    approved = {row["id"]: (row, gold_path, formulas)
                for row, gold_path, _, formulas in development_pages()}
    cases = []
    if not manifest["pages"].keys() <= approved.keys():
        raise ValueError("Recognition manifest contains unsupported development pages")
    for pid, page in manifest["pages"].items():
        row, gold_path, formulas = approved[pid]
        folder = baseline.parent / pid
        source = read_json(folder / "source.json")
        if (source["source_sha256"] != row["source_sha256"] or source["pdf_page_1based"] != int(row["page"])
                or source["gold_sha256"] != sha256_file(gold_path)):
            raise ValueError(f"Source or gold manifest changed for {pid}")
        for index, (crop, gold) in enumerate(zip(page["gold"], formulas, strict=True), 1):
            render = crop["renders"]["200"]
            name = f"gold-{index:03d}-200.png"
            path = folder / name
            if (crop["gold_index"] != index or (crop["latex"], crop["type"], crop["bbox"]) != gold
                    or render["image"] != name or not path.resolve().is_relative_to(folder.resolve())
                    or not isinstance(render["prediction"], str)):
                raise ValueError(f"Crop metadata does not match gold for {pid} #{index}")
            cases.append({"id": f"{pid}:{index}", "page_id": pid, "type": crop["type"], "bbox": crop["bbox"],
                          "gold": crop["latex"], "image": path, "image_sha256": sha256_file(path),
                          "saved_pp_formulanet": render["prediction"], "mineru": crop.get("mineru")})
    if not cases:
        raise ValueError("No saved gold crops")
    return cases, manifest["recognizer"]


def _tag(element):
    return element.tag.rsplit("}", 1)[-1]


def _structure(element):
    """Serialize MathML structure while ignoring font and redundant grouping."""
    tag = _tag(element)
    if tag == "mspace":
        return ()
    children = tuple(_structure(child) for child in element)
    text = "".join((element.text or "").split())
    if tag in {"math", "mrow", "mstyle"}:
        return tuple(token for child in children for token in child)
    if not children:
        return ((tag, text),) if text else ()
    return ((tag, "open"), *(token for child in children for token in (("arg", "open"), *child, ("arg", "close"))),
            (tag, "close"))


def _critical(element):
    features = Counter()
    for node in element.iter():
        tag = _tag(node)
        text = (node.text or "").strip()
        if tag == "mo" and text in SIGNED_OPERATORS:
            features[("sign", text.replace("−", "-"))] += 1
        names = (unicode_name(char, "") for char in text)
        if tag == "mo" and any("ARROW" in name or "HARPOON" in name for name in names):
            features[("arrow", text)] += 1
        if tag in {"mover", "munder", "munderover"}:
            marks = "".join("".join(child.itertext()) for child in list(node)[1:])
            features[("over_under_mark", marks)] += 1
        for kind, child in zip(SCRIPT_TAGS.get(tag, ()), list(node)[1:]):
            script = "".join(child.itertext()).replace("−", "-").strip()
            features[(kind, script)] += 1
            if kind == "superscript" and script and script[-1] in "+-":
                features[("superscript_ending_in_sign", script)] += 1
    return features


def _mathml(latex):
    from latex2mathml.converter import convert
    from latex2mathml import exceptions

    try:
        return ElementTree.fromstring(convert(latex)) if latex.strip() else None
    except (ElementTree.ParseError, TypeError, ValueError, KeyError, IndexError,
            exceptions.NoAvailableTokensError, exceptions.MissingEndError,
            exceptions.ExtraLeftOrMissingRightError, exceptions.DoubleSubscriptsError,
            exceptions.DoubleSuperscriptsError, exceptions.MissingSuperScriptOrSubscriptError,
            exceptions.DenominatorNotFoundError, exceptions.NumeratorNotFoundError,
            exceptions.InvalidAlignmentError, exceptions.InvalidStyleForGenfracError,
            exceptions.InvalidWidthError, exceptions.LimitsMustFollowMathOperatorError):
        return None


def score(gold, prediction):
    target, output = normalize_equation(gold), normalize_equation(prediction)
    edit_distance = Levenshtein.distance(target, output)
    gold_tree, prediction_tree = _mathml(gold), _mathml(prediction)
    structural_similarity, critical_deltas = None, None
    if gold_tree is not None and prediction_tree is not None:
        structural_similarity = Levenshtein.normalized_similarity(_structure(gold_tree), _structure(prediction_tree))
        expected, observed = _critical(gold_tree), _critical(prediction_tree)
        critical_deltas = {"missing": list((expected - observed).items()), "extra": list((observed - expected).items())}
    return {"normalized_exact": target == output, "symbol_edit_distance": edit_distance,
            "gold_token_count": len(target), "structural_similarity": structural_similarity,
            "critical_review_flags": critical_deltas}


def pp_recognizer(folder, threads):
    import numpy as np
    from PIL import Image
    from mineru.model.mfr.pp_formulanet_plus_m_onnx import PPFormulaNetPlusMONNX

    weights = folder / "PP-FormulaNet_plus-M.onnx"
    config = folder / "PP-FormulaNet_plus-M_inference.yml"
    model = PPFormulaNetPlusMONNX(str(weights), str(config), device="cpu", intra_op_num_threads=threads)

    def predict(case):
        with Image.open(case["image"]) as source:
            image = np.asarray(source.convert("RGB"))
        h, w = image.shape[:2]
        boxes = [{"label": f"{case['type']}_formula", "bbox": [0, 0, w, h]}]
        return model.predict(boxes, image, batch_size=1)[0]["latex"]

    return predict, {"model": "PP-FormulaNet-Plus-M ONNX", "runtime": version("mineru"),
                     "files_sha256": {path.name: sha256_file(path) for path in (weights, config)}}


def unimernet_recognizer(folder, threads):
    files = [folder / name for name in ("inference.json", "inference.pdiparams", "inference.yml")]
    if not all(file.is_file() for file in files):
        raise FileNotFoundError("UniMERNet requires the local PaddlePaddle inference.json, inference.pdiparams and inference.yml")
    from paddleocr import FormulaRecognition

    model = FormulaRecognition(model_name="UniMERNet", model_dir=str(folder), device="cpu",
                               cpu_threads=threads, enable_mkldnn=False)

    def predict(case):
        result, = model.predict(input=str(case["image"]), batch_size=1)
        return result["rec_formula"]

    return predict, {"model": "PaddlePaddle/UniMERNet", "paddleocr": version("paddleocr"),
                     "paddlepaddle": version("paddlepaddle"), "paddlex": version("paddlex"),
                     "files_sha256": {file.name: sha256_file(file) for file in files}}


def run_predictions(cases, predict):
    predict(cases[0])
    results = {}
    for case in cases:
        start = perf_counter()
        latex = predict(case)
        results[case["id"]] = {"latex": latex, "latency_ms": (perf_counter() - start) * 1000}
        print(f"{case['id']} ({results[case['id']]['latency_ms']:.0f} ms)", flush=True)
    return results


def summarize(rows, model):
    metrics = [row[model] for row in rows]
    parsed = [m["structural_similarity"] for m in metrics if m["structural_similarity"] is not None]
    timings = [m["latency_ms"] for m in metrics if m["latency_ms"] is not None]
    return {"crops": len(rows), "normalized_exact": sum(m["normalized_exact"] for m in metrics),
            "exact_by_type": {kind: {"correct": sum(row[model]["normalized_exact"] for row in rows if row["type"] == kind),
                                     "crops": sum(row["type"] == kind for row in rows)}
                              for kind in ("display", "inline")},
            "symbol_edit_distance_total": sum(m["symbol_edit_distance"] for m in metrics),
            "gold_token_count_total": sum(m["gold_token_count"] for m in metrics),
            "mean_structural_similarity": mean(parsed) if parsed else None, "structural_pairs": len(parsed),
            "critical_flagged_pairs": sum(bool(f["missing"] or f["extra"])
                                          for m in metrics if (f := m["critical_review_flags"]) is not None),
            "median_latency_ms": median(timings) if timings else None}


def write_review(path, rows, models):
    sections = []
    for row in rows:
        entries = [("Gold", row["gold"])] + [(models[model]["model"], row[model]["latex"]) for model in models
                                             if model != "timed_pp_formulanet" or row[model]["latex"] != row["saved_pp_formulanet"]["latex"]]
        labels = "".join(f"<dt>{escape(label)}</dt><dd><code>{escape(latex)}</code></dd>" for label, latex in entries)
        src = escape(Path(os.path.relpath(row["image"], path.parent)).as_posix(), quote=True)
        sections.append(f'<section><h2>{escape(row["id"])}</h2><img loading="lazy" src="{src}" alt="Formula crop">'
                        f'<dl>{labels}</dl></section>')
    path.write_text('''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Formula crop comparison</title>
<style>body{font:1rem/1.5 system-ui;max-width:68rem;margin:auto;padding:1rem}section{border-top:1px solid #bbb}
img{max-width:100%}dt{font-weight:bold}dd{overflow-wrap:anywhere}</style><h1>200-DPI formula crops</h1>
''' + "\n".join(sections), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="Existing development recognition.json")
    parser.add_argument("output", type=Path, help="A new output directory under data/extracted")
    parser.add_argument("--unimernet-model-dir", type=Path)
    pp_options = parser.add_mutually_exclusive_group()
    pp_options.add_argument("--pp-model-dir", type=Path, help="Re-run PP-FormulaNet for single-crop CPU timings")
    pp_options.add_argument("--timed-pp-run", type=Path, help="Reuse a completed comparison.json with PP timings")
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(OUTPUT.resolve()) or args.threads < 1:
        parser.error("Output must be under data/extracted and threads must be positive")
    baseline = args.baseline.resolve()
    cases, saved_model = load_cases(baseline)
    baseline_hash = sha256_file(baseline)
    models = {"saved_pp_formulanet": saved_model}
    predictions = {"saved_pp_formulanet": {case["id"]: {"latex": case["saved_pp_formulanet"], "latency_ms": None}
                                          for case in cases}}
    if args.timed_pp_run:
        timed = read_json(args.timed_pp_run)
        by_id = {row["id"]: row for row in timed["rows"]}
        if (timed["baseline_sha256"] != baseline_hash or timed["cpu_threads"] != args.threads
                or {case["id"]: case["image_sha256"] for case in cases} !=
                {pid: row["image_sha256"] for pid, row in by_id.items()}):
            raise ValueError("Timed PP run must use the same baseline, images and thread count")
        models["timed_pp_formulanet"] = timed["models"]["timed_pp_formulanet"]
        predictions["timed_pp_formulanet"] = {pid: row["timed_pp_formulanet"] for pid, row in by_id.items()}
    output.mkdir(exist_ok=False)
    for name, folder, factory in (("timed_pp_formulanet", args.pp_model_dir, pp_recognizer),
                                  ("unimernet", args.unimernet_model_dir, unimernet_recognizer)):
        if folder:
            predict, metadata = factory(folder.resolve(), args.threads)
            models[name] = metadata
            predictions[name] = run_predictions(cases, predict)
            write_json(output / f"{name}.json", {"model": metadata, "results": predictions[name]})
            del predict
    rows = []
    for case in cases:
        row = dict(case, image=str(case["image"]))
        for name, items in predictions.items():
            item = items[case["id"]]
            row[name] = {**item, **score(case["gold"], item["latex"])}
        row["model_disagreement"] = (normalize_equation(row["saved_pp_formulanet"]["latex"])
                                     != normalize_equation(row["unimernet"]["latex"])) if "unimernet" in row else None
        rows.append(row)
    paired = None
    if "unimernet" in models:
        exact = Counter((row["saved_pp_formulanet"]["normalized_exact"], row["unimernet"]["normalized_exact"])
                        for row in rows)
        paired = {"normalized_model_disagreements": sum(row["model_disagreement"] for row in rows),
                  "both_exact": exact[True, True], "pp_only_exact": exact[True, False],
                  "unimernet_only_exact": exact[False, True], "neither_exact": exact[False, False]}
    write_json(output / "comparison.json", {"split": "dev", "dpi": 200, "baseline_sha256": baseline_hash,
               "cpu_threads": args.threads, "batch_size": 1, "mathml_parser": version("latex2mathml"),
               "models": models, "summary": {name: summarize(rows, name) for name in models},
               "paired_summary": paired, "rows": rows})
    write_review(output / "review.html", rows, models)


if __name__ == "__main__":
    main()
