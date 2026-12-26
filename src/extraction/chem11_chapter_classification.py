"""Chemistry 11 native-vs-triggered-Tesseract chapter classification.

All PDFs are SHA-256 guarded before parsing. Test page IDs are excluded before
any page text is extracted. Network access is disabled for model loading.
"""
from __future__ import annotations

import csv
import json
import math
import os
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pymupdf
import pytesseract
import torch
from PIL import Image
from transformers import AutoModel, AutoTokenizer

from pdf_source_guard import ROOT, verify_source_pdf

BOOKS = ROOT / "data/manifest_books.csv"
DRAW = ROOT / "reports/final_protocol_v2.0_test_draw.json"
OUT = ROOT / "reports/chem11_chapter_classification_v1"
REPAIRED_CACHE = ROOT / "data/processed/chem11_chapter_classification_v1/repaired_text_cache.jsonl"
CACHE = Path(os.environ.get("HF_HUB_CACHE", Path.home() / ".cache/huggingface/hub"))
MODEL_REPO = "models--sentence-transformers--all-MiniLM-L6-v2"
MODEL_DIR = CACHE / MODEL_REPO / "snapshots"
MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
TESSERACT = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
DPI = 300
BOOTSTRAPS = 1000
SEED = 20261117
MIXED_CASE = re.compile(r"\b[a-z]+[A-Z][A-Za-z]*\b")
TOKEN = re.compile(r"(?u)\b\w\w+\b")

# Chapter first printed page and title, taken from and validated against the
# books' printed contents pages. End markers exclude appendices/answer sections.
CHAPTERS = [
    (1, 1, "Some Basic Concepts of Chemistry"),
    (2, 29, "Structure of Atom"),
    (3, 74, "Classification of Elements and Periodicity in Properties"),
    (4, 100, "Chemical Bonding and Molecular Structure"),
    (5, 136, "Thermodynamics"),
    (6, 168, "Equilibrium"),
    (7, 235, "Redox Reactions"),
    (8, 256, "Organic Chemistry"),
    (9, 295, "Hydrocarbons"),
]
END_PRINTED_PAGE = {1: 215, 2: 328}
CONTENTS_PAGES = {1: (29, 30, 31), 2: (9,)}


def load_source_records() -> dict[str, dict]:
    with BOOKS.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    result = {}
    for row in rows:
        if row.get("status") != "active":
            continue
        match = re.match(r"NCERT-Class-(\d+)-([^-]+?)-Part-(\d+)\.pdf$",
                         Path(row.get("pdf", "")).name, re.IGNORECASE)
        if not match:
            continue
        cls, subject, part = match.groups()
        if cls != "11" or subject.casefold() != "chemistry":
            continue
        result[part] = row
    if set(result) != {"1", "2"}:
        raise RuntimeError(f"Expected active Chemistry 11 parts 1 and 2, got {sorted(result)}")
    return result


def test_ids() -> set[str]:
    draw = json.loads(DRAW.read_text(encoding="utf-8"))
    return {pid for group in draw["selected_page_ids_by_stratum"].values() for pid in group}


def page_id(part: int, physical_page: int) -> str:
    return f"11_Chemistry_{part}_p{physical_page}"


def normalize_title(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def page_print_number(text: str) -> int | None:
    match = re.match(r"\s*(\d{1,3})\s*(?:\n|$)", text)
    return int(match.group(1)) if match else None


def chapter_page_ranges(docs: dict[int, pymupdf.Document], excluded: set[str]) -> dict[str, list[tuple[int, int]]]:
    starts_by_part: dict[int, list[tuple[int, int, str]]] = defaultdict(list)
    for number, printed, title in CHAPTERS:
        part = 1 if number <= 6 else 2
        starts_by_part[part].append((printed, number, title))

    result: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for part, doc in docs.items():
        contents_text = "\n".join(doc[p - 1].get_text() for p in CONTENTS_PAGES[part])
        for printed, chapter, title in starts_by_part[part]:
            if title.casefold() not in contents_text.casefold() or not re.search(rf"\b{printed}\b", contents_text):
                raise RuntimeError(f"Contents validation failed for Chemistry 11 Unit {chapter}: {title}")

        # Locate sequential UNIT headings after the previous chapter start.
        # This avoids mistaking the same headings in the contents page for the
        # actual chapter pages, and supports inconsistent heading capitalization.
        physical_for_chapter: dict[int, int] = {}
        previous_start = max(CONTENTS_PAGES[part])
        for printed, chapter, title in sorted(starts_by_part[part]):
            for index in range(previous_start, doc.page_count):
                physical = index + 1
                if page_id(part, physical) in excluded:
                    continue
                text = doc[index].get_text()
                if not re.search(rf"\bUNIT\s+{chapter}\b", text, re.IGNORECASE):
                    continue
                title_parts = []
                for j in range(index, min(index + 3, doc.page_count)):
                    if page_id(part, j + 1) not in excluded:
                        title_parts.append(doc[j].get_text())
                title_window = " ".join(title_parts)
                if normalize_title(title) in normalize_title(title_window):
                    physical_for_chapter[chapter] = physical
                    previous_start = index + 1
                    break
        missing = {chapter for _, chapter, _ in starts_by_part[part]} - set(physical_for_chapter)
        if missing:
            raise RuntimeError(f"Could not locate chapter title pages for part {part}: {sorted(missing)}")

        ordered = sorted(starts_by_part[part])
        for pos, (printed, chapter, title) in enumerate(ordered):
            start = physical_for_chapter[chapter]
            if pos + 1 < len(ordered):
                end = physical_for_chapter[ordered[pos + 1][1]] - 1
            else:
                # Convert the next non-chapter contents entry (Appendices or
                # Answers) through the physical/printed-page offset of the
                # final unit. Clamp when that back matter is absent in the PDF.
                final_printed = ordered[-1][0]
                offset = physical_for_chapter[chapter] - final_printed
                end = min(doc.page_count, END_PRINTED_PAGE[part] + offset - 1)
            result[f"Unit {chapter}: {title}"].append((part, start, end))
    return result


def extract_pages(docs: dict[int, pymupdf.Document], ranges, excluded):
    rows = []
    for chapter, segments in ranges.items():
        for part, start, end in segments:
            for physical in range(start, end + 1):
                pid = page_id(part, physical)
                if pid in excluded:
                    continue
                text = docs[part][physical - 1].get_text().strip()
                rows.append({"page_id": pid, "part": part, "pdf_page": physical,
                             "chapter": chapter, "native_text": text,
                             "mixed_case_trigger": bool(MIXED_CASE.search(text))})
    return rows


def repair_triggered(rows, docs):
    if not TESSERACT.is_file():
        raise RuntimeError(f"Local Tesseract executable not found: {TESSERACT}")
    pytesseract.pytesseract.tesseract_cmd = str(TESSERACT)
    triggered = [r for r in rows if r["mixed_case_trigger"]]
    print(f"Local Tesseract repairs to run: {len(triggered)}")
    done = 0
    for row in rows:
        if not row["mixed_case_trigger"]:
            row["repaired_text"] = row["native_text"]
            continue
        page = docs[row["part"]][row["pdf_page"] - 1]
        pix = page.get_pixmap(dpi=DPI, alpha=False)
        image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        row["repaired_text"] = pytesseract.image_to_string(image, lang="eng", config="--psm 3")
        del image, pix
        done += 1
        if done % 10 == 0 or done == len(triggered):
            print(f"Tesseract repaired {done}/{len(triggered)} triggered pages", flush=True)


def save_repaired_cache(rows, sources):
    """Persist triggered non-test OCR text for audit and later local retrieval."""
    REPAIRED_CACHE.parent.mkdir(parents=True, exist_ok=True)
    with REPAIRED_CACHE.open("x", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            if not row["mixed_case_trigger"]:
                continue
            source_hash = sources[str(row["part"])]["source_sha256"]
            handle.write(json.dumps({"page_id": row["page_id"],
                                     "source_sha256": source_hash,
                                     "repaired_text": row["repaired_text"]},
                                    ensure_ascii=False) + "\n")


def tfidf_matrix(texts: list[str], train_indices: list[int]):
    tokenized = [TOKEN.findall(t.casefold()) for t in texts]
    df = Counter()
    for i in train_indices:
        df.update(set(tokenized[i]))
    vocab = {w: j for j, (w, _) in enumerate(sorted(df.items()))}
    idf = np.ones(len(vocab), dtype=np.float32)
    n_train = len(train_indices)
    for word, j in vocab.items():
        idf[j] = math.log((1 + n_train) / (1 + df[word])) + 1.0
    x = np.zeros((len(texts), len(vocab)), dtype=np.float32)
    for i, words in enumerate(tokenized):
        counts = Counter(w for w in words if w in vocab)
        for word, count in counts.items():
            j = vocab[word]
            x[i, j] = (1 + math.log(count)) * idf[j]
        norm = float(np.linalg.norm(x[i]))
        if norm:
            x[i] /= norm
    return x


def sentence_embeddings(texts: list[str]) -> np.ndarray:
    snapshots = sorted(MODEL_DIR.glob("*"), key=lambda p: p.name)
    model_path = next((p for p in reversed(snapshots) if (p / "config.json").is_file()), None)
    if model_path is None:
        raise RuntimeError(f"No cached local sentence-transformer model at {MODEL_DIR}")
    print(f"Loading cached embedding model: {model_path.name}", flush=True)
    tokenizer = AutoTokenizer.from_pretrained(str(model_path), local_files_only=True)
    model = AutoModel.from_pretrained(str(model_path), local_files_only=True)
    model.eval()
    output = []
    with torch.no_grad():
        for start in range(0, len(texts), 16):
            batch = tokenizer(texts[start:start + 16], padding=True, truncation=True,
                              max_length=256, return_tensors="pt")
            hidden = model(**batch).last_hidden_state
            mask = batch["attention_mask"].unsqueeze(-1)
            pooled = (hidden * mask).sum(1) / mask.sum(1).clamp(min=1)
            pooled = torch.nn.functional.normalize(pooled, p=2, dim=1)
            output.append(pooled.cpu().numpy().astype(np.float32))
    return np.concatenate(output, axis=0)


def fit_logistic(x: np.ndarray, y: np.ndarray, train_indices: list[int], labels: list[str]) -> np.ndarray:
    label_index = {label: i for i, label in enumerate(labels)}
    y_train = torch.tensor([label_index[y[i]] for i in train_indices], dtype=torch.long)
    features = torch.tensor(x, dtype=torch.float32)
    torch.manual_seed(SEED)
    model = torch.nn.Linear(x.shape[1], len(labels))
    torch.nn.init.zeros_(model.weight)
    torch.nn.init.zeros_(model.bias)
    optimizer = torch.optim.Adam(model.parameters(), lr=0.04, weight_decay=1e-3)
    train_x = features[train_indices]
    for _ in range(250):
        optimizer.zero_grad()
        loss = torch.nn.functional.cross_entropy(model(train_x), y_train)
        loss.backward()
        optimizer.step()
    return model(features).detach().argmax(dim=1).cpu().numpy()


def macro_f1(y_true, y_pred, label_list):
    scores = []
    for label in label_list:
        tp = sum(a == label and b == label for a, b in zip(y_true, y_pred))
        fp = sum(a != label and b == label for a, b in zip(y_true, y_pred))
        fn = sum(a == label and b != label for a, b in zip(y_true, y_pred))
        denom = 2 * tp + fp + fn
        scores.append(2 * tp / denom if denom else 0.0)
    return float(np.mean(scores)) if scores else float("nan")


def bootstrap_interval(y_true, y_pred, labels, seed):
    rng = np.random.default_rng(seed)
    grouped = {label: np.flatnonzero(np.asarray(y_true) == label) for label in labels}
    estimates = []
    for _ in range(BOOTSTRAPS):
        indices = np.concatenate([
            rng.choice(indexes, size=len(indexes), replace=True)
            for indexes in grouped.values() if len(indexes)
        ])
        estimates.append(macro_f1(np.asarray(y_true)[indices], np.asarray(y_pred)[indices], labels))
    return np.quantile(estimates, [0.025, 0.975]).tolist()


def evaluate_model(name, x, y, train_indices, test_indices, labels, corrupt_indices, results):
    pred_idx = fit_logistic(x, y, train_indices, labels)
    y_arr = np.asarray(y)
    pred = np.asarray([labels[i] for i in pred_idx])
    yt = y_arr[test_indices]
    yp = pred[test_indices]
    ci = bootstrap_interval(yt, yp, labels, SEED + len(results))
    results.append({"model": name, "subset": "all_holdout", "n": len(yt),
                    "macro_f1": macro_f1(yt, yp, labels), "ci_low": ci[0], "ci_high": ci[1]})
    corrupt_test = [i for i in test_indices if i in corrupt_indices]
    if corrupt_test:
        cy = y_arr[corrupt_test]
        cp = pred[corrupt_test]
        seen = sorted(set(cy))
        ci = bootstrap_interval(cy, cp, seen, SEED + 100 + len(results)) if len(cy) >= 2 else [float("nan"), float("nan")]
        results.append({"model": name, "subset": "mixed_case_trigger_holdout", "n": len(cy),
                        "macro_f1": macro_f1(cy, cp, seen), "ci_low": ci[0], "ci_high": ci[1]})
    else:
        results.append({"model": name, "subset": "mixed_case_trigger_holdout", "n": 0,
                        "macro_f1": float("nan"), "ci_low": float("nan"), "ci_high": float("nan")})
    return pred


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    excluded = test_ids()
    sources = load_source_records()
    docs = {}
    for part, row in sources.items():
        verified = verify_source_pdf(row["pdf"], row["source_sha256"], ("active",))
        path = Path(row["pdf"])
        if not path.is_absolute():
            path = ROOT / path
        docs[int(part)] = pymupdf.open(path)
        print(f"hash guard PASS: Chemistry 11 part {part} ({verified['source_sha256']})")
    try:
        ranges = chapter_page_ranges(docs, excluded)
        rows = extract_pages(docs, ranges, excluded)
        print(f"Chapter pages loaded, with all held-out IDs skipped: {len(rows)}", flush=True)
        repair_triggered(rows, docs)
    finally:
        for doc in docs.values():
            doc.close()
    save_repaired_cache(rows, sources)

    # Deterministic per-chapter last-20% holdout, after sorting by source PDF page.
    train_indices, test_indices = [], []
    for chapter in sorted({r["chapter"] for r in rows}):
        group = [i for i, r in enumerate(rows) if r["chapter"] == chapter]
        n_test = max(1, math.ceil(len(group) * 0.20))
        train_indices.extend(group[:-n_test])
        test_indices.extend(group[-n_test:])
    labels = sorted({r["chapter"] for r in rows})
    y = [r["chapter"] for r in rows]
    corrupt_indices = {i for i, r in enumerate(rows) if r["mixed_case_trigger"]}
    print(f"Pages: {len(rows)} | chapters: {len(labels)} | train: {len(train_indices)} | holdout: {len(test_indices)}")
    print(f"Mixed-case trigger pages repaired locally with Tesseract: {len(corrupt_indices)}")

    results = []
    predictions = {}
    for source in ("native_text", "repaired_text"):
        texts = [r[source] for r in rows]
        x = tfidf_matrix(texts, train_indices)
        predictions[f"tfidf_logreg_{source}"] = evaluate_model(
            f"TF-IDF + logistic regression ({source})", x, y, train_indices, test_indices,
            labels, corrupt_indices, results)

        embeddings = sentence_embeddings(texts)
        predictions[f"minilm_logreg_{source}"] = evaluate_model(
            f"all-MiniLM-L6-v2 + logistic regression ({source})", embeddings, y,
            train_indices, test_indices, labels, corrupt_indices, results)

    result_path = OUT / "metrics.csv"
    with result_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["model", "subset", "n", "macro_f1", "ci_low", "ci_high"])
        writer.writeheader()
        writer.writerows(results)
    split_path = OUT / "split_manifest.csv"
    with split_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["page_id", "chapter", "pdf_page", "split", "mixed_case_trigger"])
        writer.writeheader()
        for i, row in enumerate(rows):
            writer.writerow({"page_id": row["page_id"], "chapter": row["chapter"],
                             "pdf_page": row["pdf_page"], "split": "train" if i in train_indices else "test",
                             "mixed_case_trigger": row["mixed_case_trigger"]})
    summary = {"test_page_ids_excluded": sorted(excluded), "book_hashes": {
        str(part): sources[str(part)]["source_sha256"] for part in (1, 2)},
        "test_pages_used": 0, "trigger_count": len(corrupt_indices),
        "train_pages": len(train_indices), "holdout_pages": len(test_indices),
        "bootstrap_replicates": BOOTSTRAPS, "bootstrap_seed": SEED,
        "embedding_model": MODEL_ID, "embedding_model_local_only": True,
        "tesseract_path": str(TESSERACT), "tesseract_dpi": DPI}
    (OUT / "run_metadata.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    prediction_fields = ["page_id", "chapter", "mixed_case_trigger", "gold_chapter",
                         "tfidf_native", "minilm_native", "tfidf_repaired", "minilm_repaired"]
    prediction_path = OUT / "holdout_predictions.csv"
    with prediction_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=prediction_fields)
        writer.writeheader()
        for i in test_indices:
            writer.writerow({
                "page_id": rows[i]["page_id"], "chapter": rows[i]["chapter"],
                "mixed_case_trigger": rows[i]["mixed_case_trigger"], "gold_chapter": y[i],
                "tfidf_native": predictions["tfidf_logreg_native_text"][i],
                "minilm_native": predictions["minilm_logreg_native_text"][i],
                "tfidf_repaired": predictions["tfidf_logreg_repaired_text"][i],
                "minilm_repaired": predictions["minilm_logreg_repaired_text"][i],
            })
    for row in results:
        print(f"{row['model']} | {row['subset']} | n={row['n']} | macro-F1={row['macro_f1']:.4f} "
              f"| bootstrap 95% [{row['ci_low']:.4f}, {row['ci_high']:.4f}]")
    print(f"Results: {result_path}")


if __name__ == "__main__":
    main()
