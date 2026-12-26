"""Build dev-only CDM metric mutations; keep truth labels separate and local."""
import csv
import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "data/sample"
GOLD = SAMPLE / "gold_v2"
PAIRS_PATH = ROOT / "export/cdm_mutation_pairs.json"
TRUTH_PATH = ROOT / "export/cdm_mutation_truth.json"


def _replace_numeric_atom(source, operator):
    pattern = re.compile(rf"{re.escape(operator)}(\{{)?(\d+)(\}})?")
    match = pattern.search(source)
    if not match:
        return None
    value = int(match.group(2))
    changed = str(value + 1 if value != 0 else 1)
    replacement = f"{operator}{'{' if match.group(1) else ''}{changed}{'}' if match.group(3) else ''}"
    return source[:match.start()] + replacement + source[match.end():]


def negative_candidates(formula):
    candidates = {}

    changed = _replace_numeric_atom(formula, "^")
    if changed and changed != formula:
        candidates["exponent_value"] = changed
    changed = _replace_numeric_atom(formula, "_")
    if changed and changed != formula:
        candidates["subscript_value"] = changed

    sign = re.search(r"(?<![A-Za-z0-9\\])-(?=\s*(?:\d|[A-Za-z\\{]))", formula)
    if sign:
        candidates["sign_flip"] = formula[:sign.start()] + "+" + formula[sign.end():]
    else:
        sign = re.search(r"(?<!\\)\+(?![+])", formula)
        if sign:
            candidates["sign_flip"] = formula[:sign.start()] + "-" + formula[sign.end():]

    fraction = re.search(r"\\(?:d|t)?frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}", formula)
    if fraction:
        # Rebuild the command with the denominator and numerator exchanged.
        command = re.match(r"\\(?:d|t)?frac\s*", fraction.group(0)).group(0)
        candidates["fraction_terms_swapped"] = (
            formula[:fraction.start()] + command + "{" + fraction.group(2) + "}{" +
            fraction.group(1) + "}" + formula[fraction.end():]
        )

    if r"\pm" in formula:
        candidates["pmmp_flip"] = formula.replace(r"\pm", r"\mp", 1)
    elif r"\mp" in formula:
        candidates["pmmp_flip"] = formula.replace(r"\mp", r"\pm", 1)

    if r"\overline" in formula:
        candidates["bar_to_vector"] = formula.replace(r"\overline", r"\overrightarrow", 1)
    elif r"\overrightarrow" in formula:
        candidates["vector_to_bar"] = formula.replace(r"\overrightarrow", r"\overline", 1)

    return {rule: pred for rule, pred in candidates.items() if pred and pred != formula}


def positive_candidates(formula):
    candidates = {}

    spaced = re.sub(r"\s*([=+])\s*", r" \1 ", formula, count=1)
    if spaced != formula:
        candidates["operator_spacing"] = spaced

    braced = re.search(r"([A-Za-z])([_^])([A-Za-z0-9])", formula)
    if braced:
        candidates["single_atom_braces"] = (
            formula[:braced.start()] + braced.group(1) + braced.group(2) +
            "{" + braced.group(3) + "}" + formula[braced.end():]
        )
    else:
        braced = re.search(r"([A-Za-z])([_^])\{([A-Za-z0-9])\}", formula)
        if braced:
            candidates["single_atom_braces"] = (
                formula[:braced.start()] + braced.group(1) + braced.group(2) +
                braced.group(3) + formula[braced.end():]
            )

    wrapped = re.search(r"(?<![A-Za-z\\])\(([^()]+)\)", formula)
    if wrapped:
        candidates["left_right_delimiters"] = (
            formula[:wrapped.start()] + r"\left(" + wrapped.group(1) +
            r"\right)" + formula[wrapped.end():]
        )
    else:
        wrapped = re.search(r"\\left\(([^()]+)\\right\)", formula)
        if wrapped:
            candidates["left_right_delimiters"] = (
                formula[:wrapped.start()] + "(" + wrapped.group(1) + ")" +
                formula[wrapped.end():]
            )

    return {rule: pred for rule, pred in candidates.items() if pred and pred != formula}


def main():
    if PAIRS_PATH.exists() or TRUTH_PATH.exists():
        raise FileExistsError("Refusing to overwrite existing CDM mutation outputs")

    with (SAMPLE / "manifest.csv").open(encoding="utf-8-sig", newline="") as f:
        dev_ids = {
            row["id"] for row in csv.DictReader(f)
            if row.get("split") == "dev" and row.get("subject") in {"Physics", "Chemistry", "Math"}
        }

    rng = random.Random(42)
    pairs = []
    truth = []
    equations_processed = 0
    for path in sorted(GOLD.glob("*.json")):
        if path.stem not in dev_ids:
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        formulas = data.get("equations_latex", [])
        for equation_no, formula in enumerate(formulas, start=1):
            if not isinstance(formula, str) or not formula.strip():
                continue
            equations_processed += 1
            for label, candidates, cap in (
                ("different", negative_candidates(formula), 2),
                ("same", positive_candidates(formula), 2),
            ):
                rules = list(candidates)
                rng.shuffle(rules)
                for rule in rules[:cap]:
                    img_id = f"{path.stem}__eq{equation_no}__{label}__{rule}"
                    pairs.append({"img_id": img_id, "gt": formula, "pred": candidates[rule]})
                    truth.append({"img_id": img_id, "label": label, "rule": rule})

    PAIRS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with PAIRS_PATH.open("x", encoding="utf-8", newline="") as f:
        json.dump(pairs, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with TRUTH_PATH.open("x", encoding="utf-8", newline="") as f:
        json.dump(truth, f, ensure_ascii=False, indent=2)
        f.write("\n")

    counts = {label: sum(row["label"] == label for row in truth) for label in ("same", "different")}
    print(f"dev equations processed: {equations_processed}")
    print(f"mutation pairs: {len(pairs)} | same={counts['same']} | different={counts['different']}")
    print(f"pair file: {PAIRS_PATH}")
    print(f"local truth file (do not upload): {TRUTH_PATH}")


if __name__ == "__main__":
    main()
