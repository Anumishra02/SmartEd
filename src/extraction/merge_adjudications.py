import csv
import hashlib
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(".")
RUN = ROOT / "reports/heldout_formula_eval_2026-11-23"

TASKS = [
    {
        "name": "human",
        "template": RUN / "human_adjudication.csv",
        "filled": ROOT / "data/human_adjudication_filled.csv",
        "output": RUN / "human_adjudication_scoring.csv",
        "key": ("reader", "page_id", "gold_equation_id"),
        "editable": ("adjudication_status", "error_type"),
        "allowed": {"correct", "wrong", "not_found"},
        "numeric_format_only": {"similarity_diagnostic"},
    },
    {
        "name": "precision",
        "template": RUN / "precision_adjudication.csv",
        "filled": ROOT / "data/precision_adjudication_filled.csv",
        "output": RUN / "precision_adjudication_scoring.csv",
        "key": ("reader", "page_id", "candidate_index"),
        "editable": ("candidate_status",),
        "allowed": {"correct", "wrong", "fragment", "duplicate"},
        "numeric_format_only": set(),
    },
]


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        return reader.fieldnames, list(reader)


def make_index(rows, key_fields, label):
    result = {}
    for row in rows:
        key = tuple(row[k] for k in key_fields)
        if key in result:
            raise ValueError(f"Duplicate key in {label}: {key}")
        result[key] = row
    return result


def same_numeric(a, b):
    try:
        return Decimal(a) == Decimal(b)
    except InvalidOperation:
        return False


def merge(task):
    template_path = task["template"]
    filled_path = task["filled"]
    output_path = task["output"]

    for path in (template_path, filled_path):
        if not path.is_file():
            raise FileNotFoundError(path)

    if output_path.exists():
        raise FileExistsError(
            f"Refusing to overwrite existing output: {output_path}"
        )

    th, template_rows = load(template_path)
    fh, filled_rows = load(filled_path)

    if th != fh:
        raise ValueError(f"{task['name']}: CSV headers/order differ")

    key_fields = task["key"]
    editable = set(task["editable"])
    numeric_only = task["numeric_format_only"]

    tm = make_index(template_rows, key_fields, "template")
    fm = make_index(filled_rows, key_fields, "filled")

    if set(tm) != set(fm):
        raise ValueError(f"{task['name']}: row keys differ")

    differences = Counter()

    # Check all source fields before transferring labels.
    for key, original in tm.items():
        filled = fm[key]

        for column in th:
            if column in editable or original[column] == filled[column]:
                continue

            if (
                column in numeric_only
                and same_numeric(original[column], filled[column])
            ):
                differences[column] += 1
                continue

            raise ValueError(
                f"{task['name']}: unexpected protected-field change "
                f"at {key}, column={column!r}: "
                f"{original[column]!r} vs {filled[column]!r}"
            )

        for column in task["editable"]:
            value = filled[column].strip()
            if value not in task["allowed"]:
                raise ValueError(
                    f"{task['name']}: invalid/missing {column} "
                    f"at {key}: {value!r}"
                )

        if task["name"] == "human":
            if (
                filled["adjudication_status"] == "wrong"
                and not filled["error_type"].strip()
            ):
                raise ValueError(f"Missing error_type for wrong row: {key}")

    # Start with original template values; transfer editable labels only.
    merged = []
    for original in template_rows:
        key = tuple(original[k] for k in key_fields)
        result = dict(original)
        for column in task["editable"]:
            result[column] = fm[key][column].strip()
        merged.append(result)

    with output_path.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=th, lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(merged)

    # Verify output after writing.
    oh, output_rows = load(output_path)
    if oh != th or len(output_rows) != len(template_rows):
        raise ValueError(f"{task['name']}: output structure verification failed")

    for original, result in zip(template_rows, output_rows):
        for column in th:
            if column in editable:
                continue
            if original[column] != result[column]:
                raise ValueError(
                    f"{task['name']}: protected output changed: {column}"
                )

    print(f"\n{task['name'].upper()} MERGE VERIFIED")
    print("Rows:", len(output_rows))
    print("Formatting-only differences preserved from template:", dict(differences))
    for column in task["editable"]:
        print(column, dict(Counter(r[column] for r in output_rows)))
    print("Output:", output_path)
    return [template_path, filled_path, output_path]


def main():
    all_paths = []
    for task in TASKS:
        all_paths.extend(merge(task))

    manifest = RUN / "adjudication_merge_sha256.txt"
    if manifest.exists():
        raise FileExistsError(f"Refusing to overwrite {manifest}")

    lines = [
        "SHA-256 record for adjudication merge",
        "Only editable annotation fields were transferred.",
        "",
    ]
    for path in all_paths:
        lines.append(f"{sha256(path)}  {path.as_posix()}")

    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\nSHA-256 manifest:", manifest)
    print("MERGE COMPLETE. Original templates and filled source files preserved.")


if __name__ == "__main__":
    main()
