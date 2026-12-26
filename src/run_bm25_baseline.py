"""Run a deterministic, page-level BM25 baseline on PCM silver labels.

Only page IDs emitted by the v2 chapter map are indexed. That map excludes
restricted and incident-affected pages; chunk text for all other page IDs is
skipped before JSON decoding/tokenization.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
from typing import Any

from rank_bm25 import BM25Okapi


SCRIPT_VERSION = "1.0.0"
ROOT = Path(__file__).resolve().parent.parent
SILVER_PATH = ROOT / "data/evaluation/pcm_queries_silver_v1.jsonl"
MAP_PATH = ROOT / "reports/pcm_chapter_page_map_v2.json"
CORPUS_PATH = ROOT / "data/processed/pcm_pages_v1.jsonl"
CHUNK_DIR = ROOT / "data/processed/retrieval_chunks_v1"
REPORT_JSON = ROOT / "reports/bm25_baseline_v1.json"
REPORT_MD = ROOT / "reports/bm25_baseline_v1.md"
PER_QUERY_CSV = ROOT / "data/evaluation/bm25_baseline_per_query_v1.csv"
CHUNK_SIZES = (400, 600, 800)
TOP_K = 10

# Unicode-aware word tokens; punctuation is a delimiter and matching is lowercase.
WORD_RE = re.compile(r"\w+", flags=re.UNICODE)
PAGE_ID_RE = re.compile(r'"page_id"\s*:\s*"([^"]+)"')
CHUNK_ID_RE = re.compile(r'"chunk_id"\s*:\s*"([^"]+)"')
REQUIRED_CHUNK_FIELDS = {
    "schema_version", "chunk_id", "page_id", "chunk_size", "overlap_tokens",
    "chunk_index", "start_token", "end_token", "token_count", "char_start",
    "char_end", "class", "subject", "part", "edition", "source_pdf",
    "source_sha256", "pdf_page", "text", "text_sha256",
}
REQUIRED_LABEL_FIELDS = {
    "query_id", "query", "candidate_page_id", "relevant_page_ids", "decision",
    "rationale", "review_method", "review_status", "confidence",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    records = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON at {path}:{line_number}: {exc}") from exc
    return records


def load_allowed_page_ids(path: Path) -> set[str]:
    mapping = json.loads(path.read_text(encoding="utf-8"))
    allowed: set[str] = set()

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            page_ids = value.get("mapped_canonical_page_ids")
            if isinstance(page_ids, list):
                allowed.update(page_ids)
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(mapping)
    if not allowed:
        raise ValueError(f"No mapped page IDs found in {path}")
    return allowed


def corpus_page_ids(path: Path) -> set[str]:
    """Read only page_id metadata; do not decode corpus page text."""
    ids: set[str] = set()
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            match = PAGE_ID_RE.search(line)
            if not match:
                raise ValueError(f"Missing page_id metadata at {path}:{line_number}")
            page_id = match.group(1)
            if page_id in ids:
                raise ValueError(f"Duplicate corpus page_id at {path}:{line_number}: {page_id}")
            ids.add(page_id)
    return ids


def tokenize(text: str) -> list[str]:
    return WORD_RE.findall(text.lower())


def load_eligible_chunks(path: Path, size: int, allowed_ids: set[str],
                         corpus_ids: set[str]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    chunks: list[dict[str, Any]] = []
    seen_chunk_ids: set[str] = set()
    all_pages: set[str] = set()
    total = 0
    skipped_pages: set[str] = set()

    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            total += 1
            page_match = PAGE_ID_RE.search(line)
            chunk_match = CHUNK_ID_RE.search(line)
            if not page_match or not chunk_match:
                raise ValueError(f"Missing chunk_id/page_id metadata at {path}:{line_number}")
            page_id, chunk_id = page_match.group(1), chunk_match.group(1)
            if not page_id:
                raise ValueError(f"Empty page_id at {path}:{line_number}")
            if page_id not in corpus_ids:
                raise ValueError(f"Chunk page_id absent from corpus at {path}:{line_number}: {page_id}")
            if chunk_id in seen_chunk_ids:
                raise ValueError(f"Duplicate chunk_id in {path}: {chunk_id}")
            seen_chunk_ids.add(chunk_id)
            all_pages.add(page_id)

            # Excluded page text is never decoded or tokenized.
            if page_id not in allowed_ids:
                skipped_pages.add(page_id)
                continue

            try:
                chunk = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON at {path}:{line_number}: {exc}") from exc
            missing = REQUIRED_CHUNK_FIELDS - chunk.keys()
            if missing:
                raise ValueError(f"Missing chunk fields at {path}:{line_number}: {sorted(missing)}")
            if chunk["chunk_size"] != size:
                raise ValueError(f"Unexpected chunk_size at {path}:{line_number}: {chunk['chunk_size']}")
            if chunk["page_id"] != page_id or chunk["chunk_id"] != chunk_id:
                raise ValueError(f"ID metadata mismatch at {path}:{line_number}")
            if not isinstance(chunk["text"], str) or not chunk["text"].strip():
                raise ValueError(f"Empty or invalid chunk text at {path}:{line_number}")
            chunk["tokens"] = tokenize(chunk["text"])
            if not chunk["tokens"]:
                raise ValueError(f"Tokenizer produced no tokens at {path}:{line_number}")
            chunks.append(chunk)

    if not chunks:
        raise ValueError(f"No eligible chunks loaded from {path}")
    return chunks, {
        "chunks_total": total,
        "chunks_indexed": len(chunks),
        "pages_total": len(all_pages),
        "pages_indexed": len({chunk["page_id"] for chunk in chunks}),
        "pages_excluded_by_map": len(skipped_pages),
    }


def dcg(relevance: list[int]) -> float:
    return sum(rel / math.log2(index + 2) for index, rel in enumerate(relevance))


def score_query(query: dict[str, Any], bm25: BM25Okapi,
                chunks: list[dict[str, Any]]) -> dict[str, Any]:
    query_tokens = tokenize(query["query"])
    if not query_tokens:
        return {
            "query_tokens": [], "ranked_pages": [], "metrics": {
                "recall_at_5": 0.0, "recall_at_10": 0.0,
                "mrr_at_10": 0.0, "ndcg_at_10": 0.0,
            },
        }

    scores = bm25.get_scores(query_tokens)
    page_scores: dict[str, float] = {}
    for chunk, score in zip(chunks, scores):
        page_id = chunk["page_id"]
        score = float(score)
        if page_id not in page_scores or score > page_scores[page_id]:
            page_scores[page_id] = score

    ranked = sorted(page_scores.items(), key=lambda pair: (-pair[1], pair[0]))
    relevant = set(query["relevant_page_ids"])
    ranks = [index + 1 for index, (page_id, _) in enumerate(ranked) if page_id in relevant]
    hit5 = sum(rank <= 5 for rank in ranks)
    hit10 = sum(rank <= 10 for rank in ranks)
    first_rank = min((rank for rank in ranks if rank <= 10), default=None)
    reciprocal_rank = 1.0 / first_rank if first_rank is not None else 0.0
    rel_at_10 = [int(page_id in relevant) for page_id, _ in ranked[:10]]
    ideal = [1] * min(len(relevant), 10)
    ndcg = dcg(rel_at_10) / dcg(ideal) if ideal else 0.0
    return {
        "query_tokens": query_tokens,
        "ranked_pages": [{"page_id": pid, "score": score} for pid, score in ranked[:TOP_K]],
        "relevant_ranks": ranks,
        "metrics": {
            "recall_at_5": hit5 / len(relevant),
            "recall_at_10": hit10 / len(relevant),
            "mrr_at_10": reciprocal_rank,
            "ndcg_at_10": ndcg,
        },
    }


def metric_summary(records: list[dict[str, Any]]) -> dict[str, Any]:
    metric_names = ("recall_at_5", "recall_at_10", "mrr_at_10", "ndcg_at_10")
    scored = [r for r in records if r["status"] == "evaluated"]
    return {
        "query_count": len(scored),
        "metrics": {
            name: mean(r["metrics"][name] for r in scored) if scored else 0.0
            for name in metric_names
        },
    }


def build_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# BM25 Retrieval Baseline v1", "",
        f"Script: `{report['script_path']}` (version `{report['script_version']}`)",
        "", "## Evaluation scope", "",
        "BM25Okapi was run over existing page-preserving chunks. Chunk records were filtered by the page IDs emitted in `reports/pcm_chapter_page_map_v2.json` before decoding or tokenizing text. That map excludes restricted and incident-affected pages; it also omits pages outside its mapped chapter ranges. Therefore the indexed pool is the mapped eligible subset, not all 2,211 corpus pages.",
        "", "The silver labels are AI-assisted, not human-verified gold labels. This is development evaluation only; it is not a held-out or final unbiased evaluation.",
        "", "## Inputs and settings", "",
        f"- Evaluable queries: **{report['query_counts']['evaluable']}**; excluded uncertain queries: **{report['query_counts']['excluded_uncertain']}**.",
        f"- Relevant page IDs in ground truth: **{report['ground_truth']['unique_relevant_page_ids']}** across evaluable queries.",
        f"- Eligible mapped page IDs: **{report['retrieval_scope']['eligible_mapped_page_ids']}**.",
        f"- Tokenizer: lowercase Unicode word tokens using `{WORD_RE.pattern}`; punctuation delimits tokens.",
        "- Ranker: `rank_bm25.BM25Okapi` defaults (k1=1.5, b=0.75, epsilon=0.25).",
        "- Page score: maximum BM25 score among that page's chunks. Unique pages are sorted by descending score, then page ID for deterministic ties.",
        "- Metrics use binary page relevance; recall divides retrieved relevant pages by all relevant page IDs; nDCG uses an ideal ranking containing all relevant pages.",
        "", "## Configuration comparison", "",
        "| Chunk size | Chunks indexed | Pages indexed | Runtime (s) | Queries | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for size in CHUNK_SIZES:
        cfg = report["configurations"][str(size)]
        m = cfg["groups"]["all_evaluable"]["metrics"]
        lines.append(
            f"| {size} | {cfg['chunks_indexed']} | {cfg['pages_indexed']} | "
            f"{cfg['runtime_seconds']:.3f} | {cfg['groups']['all_evaluable']['query_count']} | "
            f"{m['recall_at_5']:.4f} | {m['recall_at_10']:.4f} | "
            f"{m['mrr_at_10']:.4f} | {m['ndcg_at_10']:.4f} |"
        )
    winner = report["best_configuration"]
    lines += ["", f"**Best configuration:** {winner['conclusion']}", ""]
    lines += ["### Review-method groups", ""]
    lines += ["| Chunk size | Review method | Queries | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |", "|---:|---|---:|---:|---:|---:|---:|"]
    for size in CHUNK_SIZES:
        for method, key in (("inherited_ai_proposal", "inherited_ai_proposal"), ("codex_ai_page_review", "codex_ai_page_review")):
            group = report["configurations"][str(size)]["groups"][key]
            m = group["metrics"]
            lines.append(f"| {size} | {method} | {group['query_count']} | {m['recall_at_5']:.4f} | {m['recall_at_10']:.4f} | {m['mrr_at_10']:.4f} | {m['ndcg_at_10']:.4f} |")
    lines += ["", "## Per-query results", "", "Top page IDs are listed in rank order (up to 10). Uncertain records are retained but excluded from aggregate metrics.", "", "| Chunk size | Query ID | Method | Status | Recall@5 | Recall@10 | MRR@10 | nDCG@10 | Top page IDs |", "|---:|---|---|---|---:|---:|---:|---:|---|"]
    for size in CHUNK_SIZES:
        for row in report["configurations"][str(size)]["per_query_results"]:
            if row["status"] == "evaluated":
                m = row["metrics"]
                metric_cells = f"{m['recall_at_5']:.4f} | {m['recall_at_10']:.4f} | {m['mrr_at_10']:.4f} | {m['ndcg_at_10']:.4f}"
                top = ", ".join(item["page_id"] for item in row["ranked_pages"])
            else:
                metric_cells = "— | — | — | —"
                top = "—"
            lines.append(f"| {size} | {row['query_id']} | {row['review_method']} | {row['status']} | {metric_cells} | {top} |")
    lines += ["", "## No-result queries", ""]
    no_results = report["no_result_query_ids"]
    lines.append("None." if not no_results else ", ".join(f"`{qid}`" for qid in no_results))
    lines += ["", "## Validation", ""]
    for item in report["validation"]:
        lines.append(f"- {item}")
    lines += ["", "## Runtime by configuration", ""]
    for size in CHUNK_SIZES:
        cfg = report["configurations"][str(size)]
        lines.append(f"- {size}-token chunks: {cfg['runtime_seconds']:.6f} seconds")
    lines += ["", "## SHA-256 inputs and outputs", ""]
    for name, digest in report["sha256"].items():
        lines.append(f"- `{name}`: `{digest}`")
    return "\n".join(lines) + "\n"


def main() -> None:
    if "rank_bm25" not in sys.modules:
        raise RuntimeError("rank_bm25 import did not resolve")
    for path in (SILVER_PATH, MAP_PATH, CORPUS_PATH):
        if not path.is_file():
            raise FileNotFoundError(path)
    for size in CHUNK_SIZES:
        path = CHUNK_DIR / f"chunks_{size}.jsonl"
        if not path.is_file():
            raise FileNotFoundError(path)

    labels = load_jsonl(SILVER_PATH)
    if not labels:
        raise ValueError("Silver-label dataset is empty")
    for index, record in enumerate(labels, 1):
        missing = REQUIRED_LABEL_FIELDS - record.keys()
        if missing:
            raise ValueError(f"Silver record {index} missing fields: {sorted(missing)}")
    query_ids = [record["query_id"] for record in labels]
    if len(query_ids) != len(set(query_ids)):
        raise ValueError("Duplicate query_id in silver labels")
    allowed_ids = load_allowed_page_ids(MAP_PATH)
    corpus_ids = corpus_page_ids(CORPUS_PATH)
    evaluable = [r for r in labels if r["decision"] == "relevant" and r["relevant_page_ids"]]
    uncertain = [r for r in labels if r["decision"] == "uncertain"]
    relevant_ids = {pid for record in evaluable for pid in record["relevant_page_ids"]}
    if not relevant_ids <= corpus_ids:
        raise ValueError(f"Relevant page IDs missing from corpus: {sorted(relevant_ids-corpus_ids)}")
    if not relevant_ids <= allowed_ids:
        raise ValueError(f"Relevant page IDs excluded by eligible map: {sorted(relevant_ids-allowed_ids)}")
    if any(not isinstance(r["relevant_page_ids"], list) for r in evaluable):
        raise ValueError("relevant_page_ids must be arrays")
    if any(r["review_method"] not in ("inherited_ai_proposal", "codex_ai_page_review") for r in labels):
        raise ValueError("Unexpected review_method in silver labels")

    validation = [
        f"Loaded {len(labels)} silver records with unique query IDs; {len(evaluable)} relevant records with nonempty ground truth evaluated and {len(uncertain)} uncertain records excluded.",
        f"Corpus metadata contains {len(corpus_ids)} unique page IDs; all {len(relevant_ids)} ground-truth page IDs exist in corpus and in the eligible map allowlist.",
        f"Eligible BM25 scope is {len(allowed_ids)} map-emitted page IDs; excluded page text was not decoded/tokenized.",
        "All chunks were checked for nonempty page IDs, corpus membership, and duplicate chunk IDs; eligible chunks passed required-field and text checks.",
        "Page rankings use the maximum chunk score per page; metrics count unique pages and all relevant page IDs.",
        "CSV and JSON per-query records are compared after writing.",
    ]
    configurations: dict[str, Any] = {}
    no_result_query_ids: set[str] = set()

    for size in CHUNK_SIZES:
        started = time.perf_counter()
        chunk_path = CHUNK_DIR / f"chunks_{size}.jsonl"
        chunks, chunk_counts = load_eligible_chunks(chunk_path, size, allowed_ids, corpus_ids)
        bm25 = BM25Okapi([chunk["tokens"] for chunk in chunks])
        per_query = []
        for label in labels:
            base_record = {
                "query_id": label["query_id"],
                "query": label["query"],
                "decision": label["decision"],
                "review_method": label["review_method"],
                "relevant_page_ids": label["relevant_page_ids"],
            }
            if label["decision"] == "uncertain":
                per_query.append({**base_record, "status": "excluded_uncertain", "excluded_reason": "decision_uncertain", "metrics": None, "ranked_pages": []})
                continue
            if label["decision"] != "relevant" or not label["relevant_page_ids"]:
                per_query.append({**base_record, "status": "excluded_no_relevant_ground_truth", "excluded_reason": "not_relevant_or_empty_ground_truth", "metrics": None, "ranked_pages": []})
                continue
            result = score_query(label, bm25, chunks)
            if not result["ranked_pages"]:
                no_result_query_ids.add(label["query_id"])
            per_query.append({**base_record, "status": "evaluated", **result})

        groups = {
            "all_evaluable": metric_summary(per_query),
            "inherited_ai_proposal": metric_summary([r for r in per_query if r["review_method"] == "inherited_ai_proposal"]),
            "codex_ai_page_review": metric_summary([r for r in per_query if r["review_method"] == "codex_ai_page_review"]),
        }
        runtime = time.perf_counter() - started
        configurations[str(size)] = {
            **chunk_counts,
            "chunk_file": str(chunk_path.relative_to(ROOT)).replace("\\", "/"),
            "groups": groups,
            "runtime_seconds": runtime,
            "per_query_results": per_query,
        }

    # A clear winner must top all three requested selection metrics.
    primary_metrics = ("recall_at_5", "mrr_at_10", "ndcg_at_10")
    leaders: dict[str, list[int]] = {}
    for metric in primary_metrics:
        values = {size: configurations[str(size)]["groups"]["all_evaluable"]["metrics"][metric] for size in CHUNK_SIZES}
        best_value = max(values.values())
        leaders[metric] = [size for size, value in values.items() if abs(value - best_value) <= 1e-12]
    common = set(leaders[primary_metrics[0]])
    for metric in primary_metrics[1:]:
        common &= set(leaders[metric])
    if len(common) == 1:
        best = next(iter(common))
        winner_conclusion = f"{best}-token chunks lead all three selection metrics (Recall@5, MRR@10, nDCG@10)."
        winner_size: int | None = best
    else:
        winner_conclusion = "No single clear winner: the highest configurations differ or tie across Recall@5, MRR@10, and nDCG@10."
        winner_size = None

    all_chunks = {size: configurations[str(size)]["chunks_total"] for size in CHUNK_SIZES}
    report: dict[str, Any] = {
        "schema_version": "1.0",
        "script_version": SCRIPT_VERSION,
        "script_path": "src/run_bm25_baseline.py",
        "python_executable": sys.executable,
        "rank_bm25_version": getattr(sys.modules["rank_bm25"], "__version__", "installed-module-version-unspecified"),
        "method": {
            "ranker": "rank_bm25.BM25Okapi",
            "parameters": {"k1": 1.5, "b": 0.75, "epsilon": 0.25},
            "tokenizer": "lowercase Unicode regex word tokens (re \"\\w+\"); punctuation delimits tokens",
            "page_aggregation": "maximum chunk score per page; descending score then ascending page_id tie-break",
            "metric_relevance": "binary page-level relevance over all relevant_page_ids",
        },
        "retrieval_scope": {
            "corpus_pages": len(corpus_ids),
            "eligible_mapped_page_ids": len(allowed_ids),
            "eligible_page_id_allowlist_source": str(MAP_PATH.relative_to(ROOT)).replace("\\", "/"),
            "scope_note": "Only IDs emitted by chapter map v2 were indexed. This excludes restricted/incident-affected pages and also unmapped pages; excluded chunk text was not decoded or tokenized.",
        },
        "query_counts": {
            "total_silver_records": len(labels),
            "evaluable": len(evaluable),
            "excluded_uncertain": len(uncertain),
            "excluded_other": sum(r["decision"] != "relevant" and r["decision"] != "uncertain" for r in labels),
            "evaluable_by_review_method": {
                method: sum(r["review_method"] == method for r in evaluable)
                for method in ("inherited_ai_proposal", "codex_ai_page_review")
            },
            "excluded_uncertain_query_ids": [r["query_id"] for r in uncertain],
        },
        "ground_truth": {
            "unique_relevant_page_ids": len(relevant_ids),
            "relevant_page_ids_exist_in_corpus": True,
            "relevant_page_ids_in_eligible_map": True,
        },
        "configurations": configurations,
        "best_configuration": {
            "selection_metrics": list(primary_metrics),
            "metric_leaders": {metric: leaders[metric] for metric in primary_metrics},
            "chunk_size": winner_size,
            "conclusion": winner_conclusion,
        },
        "no_result_query_ids": sorted(no_result_query_ids),
        "validation": validation,
    }

    # Per-query CSV mirrors the JSON result rows, including excluded queries.
    csv_fields = [
        "chunk_size", "query_id", "query", "decision", "review_method", "status",
        "excluded_reason", "relevant_page_ids", "query_tokens", "recall_at_5",
        "recall_at_10", "mrr_at_10", "ndcg_at_10", "relevant_ranks", "ranked_pages",
    ]
    csv_rows = []
    for size in CHUNK_SIZES:
        for result in configurations[str(size)]["per_query_results"]:
            metrics = result.get("metrics") or {}
            csv_rows.append({
                "chunk_size": size,
                "query_id": result["query_id"],
                "query": result["query"],
                "decision": result["decision"],
                "review_method": result["review_method"],
                "status": result["status"],
                "excluded_reason": result.get("excluded_reason", ""),
                "relevant_page_ids": json.dumps(result["relevant_page_ids"], ensure_ascii=False),
                "query_tokens": json.dumps(result.get("query_tokens", []), ensure_ascii=False),
                "recall_at_5": metrics.get("recall_at_5", ""),
                "recall_at_10": metrics.get("recall_at_10", ""),
                "mrr_at_10": metrics.get("mrr_at_10", ""),
                "ndcg_at_10": metrics.get("ndcg_at_10", ""),
                "relevant_ranks": json.dumps(result.get("relevant_ranks", [])),
                "ranked_pages": json.dumps(result["ranked_pages"], ensure_ascii=False),
            })

    PER_QUERY_CSV.parent.mkdir(parents=True, exist_ok=True)
    with PER_QUERY_CSV.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=csv_fields)
        writer.writeheader()
        writer.writerows(csv_rows)
    REPORT_JSON.parent.mkdir(parents=True, exist_ok=True)
    # Input hashes cover the silver dataset and chunk inputs, plus the page allowlist.
    hash_paths = [SILVER_PATH, MAP_PATH] + [CHUNK_DIR / f"chunks_{size}.jsonl" for size in CHUNK_SIZES]
    report["sha256"] = {
        str(path.relative_to(ROOT)).replace("\\", "/"): sha256_file(path)
        for path in hash_paths
    }
    report["sha256"]["src/run_bm25_baseline.py"] = sha256_file(Path(__file__).resolve())

    # Write JSON first, then verify CSV rows round-trip exactly to JSON per-query data.
    REPORT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with PER_QUERY_CSV.open("r", encoding="utf-8", newline="") as handle:
        csv_readback = list(csv.DictReader(handle))
    if len(csv_readback) != len(csv_rows):
        raise ValueError("CSV row count does not match JSON per-query result count")
    json_lookup = {
        (size, row["query_id"]): row
        for size in CHUNK_SIZES
        for row in configurations[str(size)]["per_query_results"]
    }
    for csv_row in csv_readback:
        key = (int(csv_row["chunk_size"]), csv_row["query_id"])
        json_row = json_lookup[key]
        for field in ("query", "decision", "review_method", "status"):
            if csv_row[field] != json_row[field]:
                raise ValueError(f"CSV/JSON {field} mismatch for {key}")
        if json.loads(csv_row["relevant_page_ids"]) != json_row["relevant_page_ids"]:
            raise ValueError(f"CSV/JSON relevant page ID mismatch for {key}")
        if json.loads(csv_row["query_tokens"]) != json_row.get("query_tokens", []):
            raise ValueError(f"CSV/JSON token mismatch for {key}")
        if json.loads(csv_row["relevant_ranks"]) != json_row.get("relevant_ranks", []):
            raise ValueError(f"CSV/JSON relevant-rank mismatch for {key}")
        metrics = json_row.get("metrics") or {}
        for name in ("recall_at_5", "recall_at_10", "mrr_at_10", "ndcg_at_10"):
            value = csv_row[name]
            expected = metrics.get(name)
            if expected is None:
                if value != "":
                    raise ValueError(f"CSV/JSON mismatch for {key} {name}")
            elif abs(float(value) - expected) > 1e-12:
                raise ValueError(f"CSV/JSON metric mismatch for {key} {name}")
        if json.loads(csv_row["ranked_pages"]) != json_row["ranked_pages"]:
            raise ValueError(f"CSV/JSON ranking mismatch for {key}")
    report["validation"].append("CSV and JSON agree on all per-query metrics, statuses, and ranked page lists.")
    REPORT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    REPORT_MD.write_text(build_markdown(report), encoding="utf-8")

    print(json.dumps({
        "status": "complete",
        "outputs": [str(REPORT_JSON), str(REPORT_MD), str(PER_QUERY_CSV)],
        "query_counts": report["query_counts"],
        "best_configuration": report["best_configuration"],
        "configurations": {
            size: {
                "chunks_total": cfg["chunks_total"],
                "chunks_indexed": cfg["chunks_indexed"],
                "pages_indexed": cfg["pages_indexed"],
                "runtime_seconds": cfg["runtime_seconds"],
                "metrics": cfg["groups"]["all_evaluable"],
            }
            for size, cfg in configurations.items()
        },
        "no_result_query_ids": report["no_result_query_ids"],
        "validation": report["validation"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
