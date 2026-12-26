"""Run a reproducible page-level dense retrieval baseline on PCM silver labels."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import sys
import time
from pathlib import Path
from statistics import mean
from typing import Any

import numpy as np
import torch
from sentence_transformers import SentenceTransformer


SCRIPT_VERSION = "1.0.0"
ROOT = Path(__file__).resolve().parent.parent
SILVER_PATH = ROOT / "data/evaluation/pcm_queries_silver_v1.jsonl"
MAP_PATH = ROOT / "reports/pcm_chapter_page_map_v2.json"
CHUNKS_PATH = ROOT / "data/processed/retrieval_chunks_dense_v1/chunks_200.jsonl"
INDEX_DIR = ROOT / "data/processed/dense_index_v1"
MANIFEST_PATH = INDEX_DIR / "index_manifest.json"
EMBEDDINGS_PATH = INDEX_DIR / "embeddings.npy"
CHUNK_IDS_PATH = INDEX_DIR / "chunk_ids.jsonl"
REPORT_JSON = ROOT / "reports/dense_baseline_v1.json"
REPORT_MD = ROOT / "reports/dense_baseline_v1.md"
PER_QUERY_CSV = ROOT / "data/evaluation/dense_baseline_per_query_v1.csv"
EXPECTED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
EXPECTED_DIMENSIONS = 384
EXPECTED_MAX_SEQUENCE_LENGTH = 256
ENCODE_BATCH_SIZE = 64
TOP_K = 10
PAGE_ID_RE = re.compile(rb'"page_id"\s*:\s*"([^"]+)"')
CHUNK_ID_RE = re.compile(rb'"chunk_id"\s*:\s*"([^"]+)"')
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
METRIC_NAMES = ("recall_at_5", "recall_at_10", "mrr_at_10", "ndcg_at_10")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON at {path}:{line_number}: {exc}") from exc
    return rows


def load_allowed_page_ids(path: Path) -> set[str]:
    mapping = json.loads(path.read_text(encoding="utf-8"))
    allowed: set[str] = set()

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            emitted = value.get("mapped_canonical_page_ids")
            if isinstance(emitted, list):
                allowed.update(emitted)
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(mapping)
    if len(allowed) != 1615:
        raise ValueError(f"Expected the BM25 allowlist of 1,615 page IDs; found {len(allowed)}")
    return allowed


def load_mapping(path: Path) -> list[str]:
    records = load_jsonl(path)
    ids = []
    for line_number, record in enumerate(records, 1):
        if set(record) != {"chunk_id"} or not record["chunk_id"]:
            raise ValueError(f"Unexpected chunk mapping schema at {path}:{line_number}")
        ids.append(record["chunk_id"])
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate chunk IDs in dense index mapping")
    return ids


def load_aligned_eligible_chunks(path: Path, mapping_ids: list[str],
                                 allowed_ids: set[str]) -> tuple[list[dict[str, Any]], list[int], dict[str, int]]:
    eligible_chunks: list[dict[str, Any]] = []
    eligible_rows: list[int] = []
    seen_chunk_ids: set[str] = set()
    seen_all_page_ids: set[str] = set()
    seen_eligible_pages: set[str] = set()
    total = 0

    with path.open("rb") as handle:
        for row_index, line in enumerate(handle):
            if not line.strip():
                continue
            if row_index >= len(mapping_ids):
                raise ValueError("Dense chunk count exceeds chunk mapping rows")
            chunk_match, page_match = CHUNK_ID_RE.search(line), PAGE_ID_RE.search(line)
            if not chunk_match or not page_match:
                raise ValueError(f"Missing dense chunk/page ID metadata at row {row_index}")
            chunk_id_bytes, page_id_bytes = chunk_match.group(1), page_match.group(1)
            if not chunk_id_bytes or not page_id_bytes:
                raise ValueError(f"Empty chunk_id/page_id at row {row_index}")
            try:
                chunk_id = chunk_id_bytes.decode("ascii")
                page_id = page_id_bytes.decode("ascii")
            except UnicodeDecodeError as exc:
                raise ValueError(f"Non-ASCII chunk/page ID at row {row_index}") from exc
            if chunk_id in seen_chunk_ids:
                raise ValueError(f"Duplicate dense chunk ID: {chunk_id}")
            seen_chunk_ids.add(chunk_id)
            if chunk_id != mapping_ids[row_index]:
                raise ValueError(
                    f"Index-to-chunk alignment mismatch at row {row_index}: "
                    f"mapping={mapping_ids[row_index]} chunk={chunk_id}"
                )
            seen_all_page_ids.add(page_id)
            total += 1

            # Do not JSON-decode or otherwise use text for IDs outside the eligible map.
            if page_id not in allowed_ids:
                continue

            try:
                chunk = json.loads(line.decode("utf-8"))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON at eligible dense chunk row {row_index}: {exc}") from exc
            missing = REQUIRED_CHUNK_FIELDS - chunk.keys()
            if missing:
                raise ValueError(f"Dense chunk missing fields at row {row_index}: {sorted(missing)}")
            if chunk["chunk_id"] != chunk_id or chunk["page_id"] != page_id:
                raise ValueError(f"Dense chunk IDs changed during parse at row {row_index}")
            if chunk["chunk_size"] != 200:
                raise ValueError(f"Expected 200-token dense chunk at row {row_index}")
            if not isinstance(chunk["text"], str) or not chunk["text"].strip():
                raise ValueError(f"Empty dense chunk text at row {row_index}")
            eligible_chunks.append({"chunk_id": chunk_id, "page_id": page_id})
            eligible_rows.append(row_index)
            seen_eligible_pages.add(page_id)

    if total != len(mapping_ids):
        raise ValueError(f"Chunk rows ({total}) != mapping rows ({len(mapping_ids)})")
    if not eligible_chunks:
        raise ValueError("No eligible dense chunks found")
    return eligible_chunks, eligible_rows, {
        "chunks_total": total,
        "chunks_indexed": len(eligible_chunks),
        "pages_total": len(seen_all_page_ids),
        "eligible_pages_indexed": len(seen_eligible_pages),
    }


def dcg(relevances: list[int]) -> float:
    return sum(rel / math.log2(index + 2) for index, rel in enumerate(relevances))


def score_query(query: dict[str, Any], query_vector: np.ndarray,
                vectors: np.ndarray, chunks: list[dict[str, Any]]) -> dict[str, Any]:
    chunk_scores = vectors @ query_vector
    page_scores: dict[str, float] = {}
    for chunk, score in zip(chunks, chunk_scores):
        page_id = chunk["page_id"]
        score = float(score)
        if page_id not in page_scores or score > page_scores[page_id]:
            page_scores[page_id] = score
    ranked = sorted(page_scores.items(), key=lambda item: (-item[1], item[0]))
    relevant = set(query["relevant_page_ids"])
    ranks = [i + 1 for i, (page_id, _) in enumerate(ranked) if page_id in relevant]
    first_rank = min((rank for rank in ranks if rank <= TOP_K), default=None)
    recall5 = sum(rank <= 5 for rank in ranks) / len(relevant)
    recall10 = sum(rank <= 10 for rank in ranks) / len(relevant)
    relevance_at_10 = [int(page_id in relevant) for page_id, _ in ranked[:TOP_K]]
    ideal = [1] * min(len(relevant), TOP_K)
    return {
        "ranked_pages": [{"page_id": pid, "score": score} for pid, score in ranked[:TOP_K]],
        "relevant_ranks": ranks,
        "metrics": {
            "recall_at_5": recall5,
            "recall_at_10": recall10,
            "mrr_at_10": 1.0 / first_rank if first_rank is not None else 0.0,
            "ndcg_at_10": dcg(relevance_at_10) / dcg(ideal) if ideal else 0.0,
        },
    }


def summarize(records: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "query_count": len(records),
        "metrics": {
            name: mean(record["metrics"][name] for record in records) if records else 0.0
            for name in METRIC_NAMES
        },
    }


def markdown_report(report: dict[str, Any]) -> str:
    lines = [
        "# Dense Retrieval Baseline v1", "",
        f"Script: `{report['script_path']}` (version `{report['script_version']}`)", "",
        "## Scope and method", "",
        "This is development-only evaluation using AI-assisted silver labels, not human-verified gold labels or a held-out evaluation. The dense chunk collection contains 8,023 chunks. To match the BM25 eligible scope and honor page restrictions, only chunks whose page IDs are among the 1,615 IDs emitted by the chapter map are decoded for text metadata or retrieved. All other chunk rows are checked only for ID alignment; their text is not decoded, encoded, or scored. This also omits unmapped pages from the 2,211-page corpus.", "",
        f"Model: `{report['model']['name']}`; dimensions: {report['model']['dimensions']}; max sequence length: {report['model']['max_sequence_length']}; query encoding batch size: {report['model']['query_batch_size']}; vector normalization: {report['model']['normalization']}. Similarity is cosine via dot product after verifying normalized document and query vectors.", "",
        "Each chunk score is mapped by the verified row-aligned chunk ID; page score is the maximum chunk score for that page. Rankings contain unique pages, sorted by descending score then page ID for deterministic ties. Metric definitions match the BM25 baseline.", "",
        f"Evaluated **{report['query_counts']['evaluable']}** queries; excluded uncertain **{report['query_counts']['excluded_uncertain']}** query: {', '.join(report['query_counts']['excluded_query_ids'])}.", "",
        "## Metrics", "",
        "| Group | Queries | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for group_key, label in (("all_evaluable", "All evaluable"), ("inherited_ai_proposal", "inherited_ai_proposal"), ("codex_ai_page_review", "codex_ai_page_review")):
        group = report["groups"][group_key]
        m = group["metrics"]
        lines.append(f"| {label} | {group['query_count']} | {m['recall_at_5']:.4f} | {m['recall_at_10']:.4f} | {m['mrr_at_10']:.4f} | {m['ndcg_at_10']:.4f} |")
    lines += ["", "## Per-query results", "", "| Query ID | Review method | Status | Recall@5 | Recall@10 | MRR@10 | nDCG@10 | Relevant ranks | Top 10 page IDs |", "|---|---|---|---:|---:|---:|---:|---|---|"]
    for row in report["per_query_results"]:
        if row["status"] == "evaluated":
            m = row["metrics"]
            metrics = f"{m['recall_at_5']:.4f} | {m['recall_at_10']:.4f} | {m['mrr_at_10']:.4f} | {m['ndcg_at_10']:.4f}"
            ranks = ", ".join(map(str, row["relevant_ranks"]))
            top_ids = ", ".join(page["page_id"] for page in row["ranked_pages"])
        else:
            metrics, ranks, top_ids = "— | — | — | —", "—", "—"
        lines.append(f"| {row['query_id']} | {row['review_method']} | {row['status']} | {metrics} | {ranks} | {top_ids} |")
    lines += ["", "## Empty rankings", "", "None." if not report["empty_ranking_query_ids"] else ", ".join(report["empty_ranking_query_ids"]), "", "## Runtime", "", f"Total runtime from input validation through model loading, query encoding, and scoring (Python startup/import time excluded): **{report['runtime_seconds']:.3f} seconds**.", "", "## Validation", ""]
    lines.extend(f"- {item}" for item in report["validation"])
    lines += ["", "## SHA-256", ""]
    lines.extend(f"- `{name}`: `{digest}`" for name, digest in report["sha256"].items())
    return "\n".join(lines) + "\n"


def main() -> None:
    started = time.perf_counter()
    for path in (SILVER_PATH, MAP_PATH, CHUNKS_PATH, MANIFEST_PATH, EMBEDDINGS_PATH, CHUNK_IDS_PATH):
        if not path.is_file():
            raise FileNotFoundError(path)
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    if manifest.get("model") != EXPECTED_MODEL:
        raise ValueError(f"Unexpected model in index manifest: {manifest.get('model')}")
    if manifest.get("dimensions") != EXPECTED_DIMENSIONS:
        raise ValueError(f"Unexpected index dimensions: {manifest.get('dimensions')}")
    if manifest.get("max_sequence_length") != EXPECTED_MAX_SEQUENCE_LENGTH:
        raise ValueError(f"Unexpected max sequence length: {manifest.get('max_sequence_length')}")
    if manifest.get("normalized") is not True or manifest.get("similarity_metric") != "cosine":
        raise ValueError("Index normalization/similarity settings do not support verified cosine dot product")
    if manifest.get("chunk_file_sha256") != sha256_file(CHUNKS_PATH):
        raise ValueError("Dense chunk input hash does not match index manifest")

    labels = load_jsonl(SILVER_PATH)
    if not labels:
        raise ValueError("Silver labels are empty")
    for index, row in enumerate(labels, 1):
        missing = REQUIRED_LABEL_FIELDS - row.keys()
        if missing:
            raise ValueError(f"Silver query {index} missing fields: {sorted(missing)}")
    if len({row['query_id'] for row in labels}) != len(labels):
        raise ValueError("Duplicate silver query IDs")
    eligible = [row for row in labels if row["decision"] == "relevant" and row["relevant_page_ids"]]
    excluded = [row for row in labels if row["decision"] == "uncertain"]
    if len(eligible) != 24 or [r["query_id"] for r in excluded] != ["PCM12-MAT-004"]:
        raise ValueError("Expected 24 evaluable queries and only PCM12-MAT-004 excluded as uncertain")

    allowed_ids = load_allowed_page_ids(MAP_PATH)
    relevant_ids = {pid for row in eligible for pid in row["relevant_page_ids"]}
    if not relevant_ids <= allowed_ids:
        raise ValueError(f"Relevant page IDs outside eligible map: {sorted(relevant_ids-allowed_ids)}")

    embeddings = np.load(EMBEDDINGS_PATH, mmap_mode="r")
    mapping_ids = load_mapping(CHUNK_IDS_PATH)
    if embeddings.ndim != 2 or embeddings.shape[1] != EXPECTED_DIMENSIONS:
        raise ValueError(f"Unexpected embedding shape: {embeddings.shape}")
    if embeddings.shape[0] != len(mapping_ids):
        raise ValueError(f"Embedding rows ({embeddings.shape[0]}) != mapping rows ({len(mapping_ids)})")
    if list(embeddings.shape) != manifest.get("embedding_shape"):
        raise ValueError("Embedding shape does not match manifest")
    if str(embeddings.dtype) != manifest.get("dtype") or str(embeddings.dtype) != "float32":
        raise ValueError(f"Unexpected embedding dtype: {embeddings.dtype}")
    if not np.isfinite(embeddings).all():
        raise ValueError("Embeddings contain NaN or infinite values")
    vector_norms = np.linalg.norm(embeddings, axis=1)
    if not np.allclose(vector_norms, 1.0, atol=1e-4):
        raise ValueError("Stored document embeddings are not unit-normalized")
    if len(mapping_ids) != manifest.get("chunk_count"):
        raise ValueError("Chunk mapping row count does not match index manifest")

    chunks, eligible_rows, chunk_counts = load_aligned_eligible_chunks(CHUNKS_PATH, mapping_ids, allowed_ids)
    if chunk_counts["chunks_total"] != len(mapping_ids):
        raise ValueError("Dense chunk row count does not match chunk mapping")
    page_ids_with_indexed_chunks = {row["page_id"] for row in chunks}
    if not relevant_ids <= page_ids_with_indexed_chunks:
        raise ValueError(f"Relevant page IDs missing from eligible dense index: {sorted(relevant_ids-page_ids_with_indexed_chunks)}")
    eligible_vectors = np.asarray(embeddings[eligible_rows], dtype=np.float32)

    # All encoding is deterministic inference; use the exact model/settings from the index builder.
    torch.manual_seed(0)
    torch.use_deterministic_algorithms(True)
    model = SentenceTransformer(EXPECTED_MODEL, local_files_only=True)
    if model.max_seq_length != EXPECTED_MAX_SEQUENCE_LENGTH:
        raise ValueError(f"Loaded model max sequence length changed: {model.max_seq_length}")
    model.eval()
    query_vectors = model.encode(
        [row["query"] for row in eligible],
        batch_size=ENCODE_BATCH_SIZE,
        show_progress_bar=False,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )
    query_vectors = np.asarray(query_vectors, dtype=np.float32)
    if query_vectors.shape != (len(eligible), EXPECTED_DIMENSIONS):
        raise ValueError(f"Unexpected query embedding shape: {query_vectors.shape}")
    if not np.isfinite(query_vectors).all():
        raise ValueError("Query embeddings contain NaN or infinite values")
    if not np.allclose(np.linalg.norm(query_vectors, axis=1), 1.0, atol=1e-4):
        raise ValueError("Query embeddings are not unit-normalized")

    results = []
    for row, vector in zip(eligible, query_vectors):
        result = score_query(row, vector, eligible_vectors, chunks)
        results.append({
            "query_id": row["query_id"], "query": row["query"],
            "decision": row["decision"], "review_method": row["review_method"],
            "status": "evaluated", "relevant_page_ids": row["relevant_page_ids"],
            **result,
        })
    empty_ids = [row["query_id"] for row in results if not row["ranked_pages"]]
    runtime = time.perf_counter() - started

    groups = {
        "all_evaluable": summarize(results),
        "inherited_ai_proposal": summarize([r for r in results if r["review_method"] == "inherited_ai_proposal"]),
        "codex_ai_page_review": summarize([r for r in results if r["review_method"] == "codex_ai_page_review"]),
    }
    excluded_rows = [{
        "query_id": row["query_id"], "query": row["query"], "decision": row["decision"],
        "review_method": row["review_method"], "status": "excluded_uncertain",
        "excluded_reason": "decision_uncertain", "relevant_page_ids": row["relevant_page_ids"],
        "metrics": None, "ranked_pages": [], "relevant_ranks": [],
    } for row in excluded]
    all_results = results + excluded_rows
    by_original_order = {row["query_id"]: i for i, row in enumerate(labels)}
    all_results.sort(key=lambda row: by_original_order[row["query_id"]])

    validation = [
        f"Embedding matrix has shape {list(embeddings.shape)}, dtype {embeddings.dtype}, all finite values, and unit norms within 1e-4; query vectors have {EXPECTED_DIMENSIONS} dimensions and unit norms.",
        f"Embedding rows, chunk mapping rows, manifest chunk_count, and dense chunk rows agree: {len(mapping_ids)}.",
        f"All {len(mapping_ids)} mapping IDs are unique and match dense chunk IDs in exact row order.",
        f"The eligible index contains {chunk_counts['chunks_indexed']} chunks across {chunk_counts['eligible_pages_indexed']} pages; all {len(relevant_ids)} relevant ground-truth page IDs exist in it.",
        "Only page IDs in the exact 1,615-ID BM25 eligible map were parsed for chunk text or scored; other chunk text was not decoded, encoded, or retrieved.",
        "Page-level scores use the maximum chunk score; rankings and metrics count unique pages.",
        "CSV and JSON rows are compared for IDs, statuses, labels, metrics, relevant ranks, and ranked pages.",
    ]
    report: dict[str, Any] = {
        "schema_version": "1.0",
        "script_version": SCRIPT_VERSION,
        "script_path": "src/run_dense_baseline.py",
        "python_executable": sys.executable,
        "model": {
            "name": EXPECTED_MODEL,
            "dimensions": EXPECTED_DIMENSIONS,
            "max_sequence_length": EXPECTED_MAX_SEQUENCE_LENGTH,
            "query_batch_size": ENCODE_BATCH_SIZE,
            "document_batch_size_from_index_manifest": manifest["batch_size"],
            "normalization": "unit L2; normalize_embeddings=True for query encoder; document vectors verified",
            "similarity": "cosine by dot product on normalized vectors",
            "preprocessing": "plain query text passed to SentenceTransformer.encode; document chunks were encoded as plain chunk text by the existing builder",
            "device": str(model.device),
        },
        "index": {
            "manifest": str(MANIFEST_PATH.relative_to(ROOT)).replace("\\", "/"),
            "embedding_shape": list(embeddings.shape),
            "embedding_dtype": str(embeddings.dtype),
            "vector_norm_min": float(vector_norms.min()),
            "vector_norm_median": float(np.median(vector_norms)),
            "vector_norm_max": float(vector_norms.max()),
            "chunks_total": chunk_counts["chunks_total"],
            "chunks_indexed": chunk_counts["chunks_indexed"],
            "eligible_pages_indexed": chunk_counts["eligible_pages_indexed"],
        },
        "retrieval_scope": {
            "corpus_pages": 2211,
            "eligible_page_ids": len(allowed_ids),
            "allowlist_source": str(MAP_PATH.relative_to(ROOT)).replace("\\", "/"),
            "scope_note": "Same allowlist as BM25; unmapped page IDs are also excluded so their text is not inspected.",
        },
        "query_counts": {
            "silver_records": len(labels), "evaluable": len(results),
            "excluded_uncertain": len(excluded), "excluded_query_ids": [r["query_id"] for r in excluded],
            "evaluable_by_review_method": {
                "inherited_ai_proposal": sum(r["review_method"] == "inherited_ai_proposal" for r in results),
                "codex_ai_page_review": sum(r["review_method"] == "codex_ai_page_review" for r in results),
            },
        },
        "ground_truth": {"unique_relevant_page_ids": len(relevant_ids), "all_exist_in_eligible_dense_index": True},
        "groups": groups,
        "per_query_results": all_results,
        "empty_ranking_query_ids": empty_ids,
        "runtime_seconds": runtime,
        "validation": validation,
    }

    csv_fields = ["query_id", "query", "decision", "review_method", "status", "excluded_reason", "relevant_page_ids", "relevant_ranks", *METRIC_NAMES, "ranked_pages"]
    PER_QUERY_CSV.parent.mkdir(parents=True, exist_ok=True)
    with PER_QUERY_CSV.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=csv_fields)
        writer.writeheader()
        for row in all_results:
            metrics = row.get("metrics") or {}
            writer.writerow({
                "query_id": row["query_id"], "query": row["query"], "decision": row["decision"],
                "review_method": row["review_method"], "status": row["status"],
                "excluded_reason": row.get("excluded_reason", ""),
                "relevant_page_ids": json.dumps(row["relevant_page_ids"], ensure_ascii=False),
                "relevant_ranks": json.dumps(row.get("relevant_ranks", [])),
                **{name: metrics.get(name, "") for name in METRIC_NAMES},
                "ranked_pages": json.dumps(row["ranked_pages"], ensure_ascii=False),
            })

    input_paths = [SILVER_PATH, MAP_PATH, CHUNKS_PATH, MANIFEST_PATH, EMBEDDINGS_PATH, CHUNK_IDS_PATH]
    report["sha256"] = {
        str(path.relative_to(ROOT)).replace("\\", "/"): sha256_file(path)
        for path in input_paths
    }
    report["sha256"]["src/run_dense_baseline.py"] = sha256_file(Path(__file__).resolve())
    REPORT_JSON.parent.mkdir(parents=True, exist_ok=True)
    REPORT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    with PER_QUERY_CSV.open("r", encoding="utf-8", newline="") as handle:
        csv_rows = list(csv.DictReader(handle))
    if len(csv_rows) != len(all_results):
        raise ValueError("CSV/JSON per-query row count mismatch")
    json_lookup = {row["query_id"]: row for row in all_results}
    for csv_row in csv_rows:
        row = json_lookup[csv_row["query_id"]]
        for field in ("query", "decision", "review_method", "status"):
            if csv_row[field] != row[field]:
                raise ValueError(f"CSV/JSON {field} mismatch for {row['query_id']}")
        if json.loads(csv_row["relevant_page_ids"]) != row["relevant_page_ids"]:
            raise ValueError(f"CSV/JSON relevant page ID mismatch for {row['query_id']}")
        if json.loads(csv_row["relevant_ranks"]) != row.get("relevant_ranks", []):
            raise ValueError(f"CSV/JSON relevant ranks mismatch for {row['query_id']}")
        if json.loads(csv_row["ranked_pages"]) != row["ranked_pages"]:
            raise ValueError(f"CSV/JSON ranked pages mismatch for {row['query_id']}")
        metrics = row.get("metrics") or {}
        for name in METRIC_NAMES:
            if metrics:
                if abs(float(csv_row[name]) - metrics[name]) > 1e-12:
                    raise ValueError(f"CSV/JSON {name} mismatch for {row['query_id']}")
            elif csv_row[name] != "":
                raise ValueError(f"Excluded CSV row should have empty {name}: {row['query_id']}")
    report["validation"].append("CSV and JSON agree for all 25 per-query rows, including metrics and rankings.")
    REPORT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    REPORT_MD.write_text(markdown_report(report), encoding="utf-8")

    print(json.dumps({
        "status": "complete",
        "outputs": [str(REPORT_JSON), str(REPORT_MD), str(PER_QUERY_CSV)],
        "index": report["index"],
        "query_counts": report["query_counts"],
        "groups": report["groups"],
        "runtime_seconds": runtime,
        "empty_ranking_query_ids": empty_ids,
        "validation": report["validation"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
