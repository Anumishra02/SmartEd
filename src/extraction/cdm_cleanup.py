"""Fixed, label-agnostic cleanup for a CDM comparison run.

This is applied identically to gt and pred. Keep raw pairs as the no-cleanup
condition; write cleaned copies separately via --input/--output.
"""
import argparse
import json
import re
from pathlib import Path


def clean_latex(s: str) -> str:
    s = re.sub(r"\\tag\s*\{[^{}]*\}", "", s)
    s = re.sub(r"\\begin\s*\{array\}\s*\{[^{}]*\}", "", s)
    s = re.sub(r"\\end\s*\{array\}", "", s)
    s = s.replace("&", "")
    s = re.sub(r"\\\\", "\n", s)
    s = re.sub(r"^\s*\(\s*[a-zA-Z]\s*\)\s*", "", s)
    return s.strip()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    args = p.parse_args()
    source = Path(args.input)
    rows = json.loads(source.read_text(encoding="utf-8"))
    cleaned = [{**row, "gt": clean_latex(row["gt"]), "pred": clean_latex(row["pred"])}
               for row in rows]
    dest = Path(args.output)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(cleaned, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"cleaned pairs: {len(cleaned)} -> {dest}")


if __name__ == "__main__":
    main()
