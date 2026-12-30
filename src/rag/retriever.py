"""Eligible-page BM25 + dense retrieval with page-level RRF."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Iterable

import numpy as np
from rank_bm25 import BM25Okapi

ROOT = Path(__file__).resolve().parents[2]
WORD = re.compile(r"\w+", re.UNICODE)
PAGE_ID = re.compile(rb'"page_id"\s*:\s*"([^"\\]+)"')
CHUNK_ID = re.compile(rb'"chunk_id"\s*:\s*"([^"\\]+)"')
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


def tokenize(text: str) -> list[str]:
    return WORD.findall(text.lower())


def iter_eligible_json_rows(lines: Iterable[bytes], allowed_page_ids: set[str]):
    """Yield parsed rows only for allowed IDs; excluded text bytes are never decoded."""
    for line_no, raw in enumerate(lines, 1):
        if not raw.strip():
            continue
        match = PAGE_ID.search(raw)
        if not match:
            raise ValueError(f"Missing page_id in JSONL row {line_no}")
        try:
            page_id = match.group(1).decode("ascii")
        except UnicodeDecodeError as exc:
            raise ValueError(f"Non-ASCII page_id in JSONL row {line_no}") from exc
        if page_id not in allowed_page_ids:
            continue
        yield line_no, json.loads(raw.decode("utf-8"))


def load_eligible_page_metadata(map_path: Path = ROOT / "reports/pcm_chapter_page_map_v2.json") -> tuple[set[str], dict[str, dict[str, Any]]]:
    mapping = json.loads(map_path.read_text(encoding="utf-8"))
    allowed: set[str] = set()
    metadata: dict[str, dict[str, Any]] = {}
    for chapter in mapping.get("chapters", []):
        title = chapter.get("chapter_title")
        for page in chapter.get("mapped_physical_pages", []):
            page_id = page.get("page_id")
            if not page_id:
                continue
            allowed.add(page_id)
            if page_id in metadata:
                raise ValueError(f"Duplicate mapped page assignment: {page_id}")
            metadata[page_id] = {
                "chapter_title": title,
                "printed_page": page.get("printed_page"),
            }
    if len(allowed) != 1615:
        raise ValueError(f"Expected exact 1,615-page eligible map; found {len(allowed)}")
    return allowed, metadata


class HybridRetriever:
    """Loads existing BM25-400 and MiniLM artifacts; never rebuilds an index."""

    def __init__(self, *, top_pages: int = 8, map_path: Path | None = None):
        from sentence_transformers import SentenceTransformer

        if top_pages < 1:
            raise ValueError("top_pages must be positive")
        self.top_pages = top_pages
        map_path = map_path or ROOT / "reports/pcm_chapter_page_map_v2.json"
        self.allowed_page_ids, self.map_metadata = load_eligible_page_metadata(map_path)
        self.chunks: list[dict[str, Any]] = []
        chunk_path = ROOT / "data/processed/retrieval_chunks_v1/chunks_400.jsonl"
        seen: set[str] = set()
        with chunk_path.open("rb") as handle:
            for _, chunk in iter_eligible_json_rows(handle, self.allowed_page_ids):
                if chunk["chunk_id"] in seen:
                    raise ValueError(f"Duplicate BM25 chunk ID: {chunk['chunk_id']}")
                seen.add(chunk["chunk_id"])
                if chunk["chunk_size"] != 400:
                    raise ValueError("Expected existing BM25 400-token chunks")
                chunk["tokens"] = tokenize(chunk["text"])
                self.chunks.append(chunk)
        if not self.chunks:
            raise ValueError("No eligible BM25 chunks loaded")
        self.bm25 = BM25Okapi([chunk["tokens"] for chunk in self.chunks])

        index_dir = ROOT / "data/processed/dense_index_v1"
        manifest = json.loads((index_dir / "index_manifest.json").read_text(encoding="utf-8"))
        if (manifest.get("model") != MODEL_NAME or manifest.get("normalized") is not True
                or manifest.get("similarity_metric") != "cosine"):
            raise ValueError("Dense index configuration is not the expected normalized MiniLM cosine index")
        dense_path = ROOT / "data/processed/retrieval_chunks_dense_v1/chunks_200.jsonl"
        vectors = np.load(index_dir / manifest["embeddings_file"], mmap_mode="r")
        with (index_dir / manifest["chunk_ids_file"]).open(encoding="utf-8") as handle:
            vector_chunk_ids = [json.loads(line)["chunk_id"] for line in handle if line.strip()]
        if vectors.shape != (len(vector_chunk_ids), manifest["dimensions"]):
            raise ValueError("Dense vectors and mapping row counts/dimensions disagree")
        if len(vector_chunk_ids) != len(set(vector_chunk_ids)):
            raise ValueError("Duplicate dense chunk IDs")
        if not np.isfinite(vectors).all() or not np.allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-4):
            raise ValueError("Dense vectors are invalid or not normalized")

        dense_chunks: list[dict[str, str]] = []
        vector_rows: list[int] = []
        seen_dense: set[str] = set()
        row_count = 0
        with dense_path.open("rb") as handle:
            for row_index, raw in enumerate(handle):
                if not raw.strip():
                    continue
                cm, pm = CHUNK_ID.search(raw), PAGE_ID.search(raw)
                if not cm or not pm:
                    raise ValueError(f"Missing dense IDs at row {row_index}")
                cid, pid = cm.group(1).decode("ascii"), pm.group(1).decode("ascii")
                if cid in seen_dense:
                    raise ValueError(f"Duplicate dense chunk ID: {cid}")
                seen_dense.add(cid)
                if cid != vector_chunk_ids[row_index]:
                    raise ValueError(f"Dense vector/chunk alignment error at row {row_index}")
                row_count += 1
                if pid not in self.allowed_page_ids:
                    continue
                row = json.loads(raw.decode("utf-8"))
                if row["chunk_id"] != cid or row["page_id"] != pid:
                    raise ValueError(f"Dense chunk metadata mismatch at row {row_index}")
                dense_chunks.append({"chunk_id": cid, "page_id": pid})
                vector_rows.append(row_index)
        if row_count != len(vector_chunk_ids):
            raise ValueError("Dense chunk row count differs from vector mapping")
        self.dense_vectors = np.asarray(vectors[vector_rows], dtype=np.float32)
        self.dense_chunks = dense_chunks
        self.indexed_pages = {chunk["page_id"] for chunk in dense_chunks}
        self.indexed_pages &= {chunk["page_id"] for chunk in self.chunks}
        self.model = SentenceTransformer(MODEL_NAME, local_files_only=True)
        if self.model.max_seq_length != manifest["max_sequence_length"]:
            raise ValueError("Loaded MiniLM sequence length differs from index manifest")
        self.model.eval()

        self.page_records: dict[str, dict[str, Any]] = {}
        corpus_path = ROOT / "data/processed/pcm_pages_v1.jsonl"
        with corpus_path.open("rb") as handle:
            for _, page in iter_eligible_json_rows(handle, self.allowed_page_ids):
                if page["page_id"] in self.page_records:
                    raise ValueError(f"Duplicate eligible corpus page: {page['page_id']}")
                self.page_records[page["page_id"]] = page
        if self.indexed_pages - self.page_records.keys():
            raise ValueError("An eligible indexed page is missing from the canonical corpus")

    def retrieve(self, query: str, *, subject: str | None = None,
                 grade: int | None = None, dense_only: bool = False) -> list[dict[str, Any]]:
        query_tokens = tokenize(query)
        if not query_tokens:
            return []
        bm25_page_scores: dict[str, float] = {}
        if not dense_only:
            bm25_scores = self.bm25.get_scores(query_tokens)
            for chunk, score in zip(self.chunks, bm25_scores):
                pid = chunk["page_id"]
                bm25_page_scores[pid] = max(bm25_page_scores.get(pid, -math.inf), float(score))
        bm25_pages = [pid for pid, _ in sorted(bm25_page_scores.items(), key=lambda x: (-x[1], x[0]))]

        query_vector = self.model.encode([query], batch_size=64, show_progress_bar=False,
                                         convert_to_numpy=True, normalize_embeddings=True)[0]
        if not np.isfinite(query_vector).all() or not np.isclose(np.linalg.norm(query_vector), 1.0, atol=1e-4):
            raise ValueError("Query embedding is invalid or not normalized")
        dense_scores = self.dense_vectors @ query_vector
        dense_page_scores: dict[str, float] = {}
        for chunk, score in zip(self.dense_chunks, dense_scores):
            pid = chunk["page_id"]
            dense_page_scores[pid] = max(dense_page_scores.get(pid, -math.inf), float(score))
        dense_pages = [pid for pid, _ in sorted(dense_page_scores.items(), key=lambda x: (-x[1], x[0]))]

        def in_scope(pid: str) -> bool:
            record = self.page_records[pid]
            if grade is not None and str(record["class"]) != str(grade):
                return False
            if subject is not None:
                requested = "math" if subject.strip().lower() in {"math", "mathematics"} else subject.strip().lower()
                actual = "math" if str(record["subject"]).strip().lower() in {"math", "mathematics"} else str(record["subject"]).strip().lower()
                if requested != actual:
                    return False
            return True

        bm25_pages = [pid for pid in bm25_pages if in_scope(pid)]
        dense_pages = [pid for pid in dense_pages if in_scope(pid)]

        fused: dict[str, float] = {}
        if not dense_only:
            for pages in (bm25_pages, dense_pages):
                for rank, pid in enumerate(pages, 1):
                    fused[pid] = fused.get(pid, 0.0) + 1.0 / (60 + rank)
        ranked = dense_pages if dense_only else sorted(fused, key=lambda pid: (-fused[pid], pid))
        results = []
        for rank, pid in enumerate(ranked[:self.top_pages], 1):
            page = self.page_records[pid]
            results.append({
                "page_id": pid,
                "class": page["class"],
                "subject": page["subject"],
                "source_pdf": page["source_pdf"],
                "physical_pdf_page": page["pdf_page"],
                "chapter_title": self.map_metadata.get(pid, {}).get("chapter_title"),
                "printed_page": self.map_metadata.get(pid, {}).get("printed_page"),
                **({"dense_rank": rank, "dense_score": dense_page_scores[pid]} if dense_only
                   else {"rrf_rank": rank, "rrf_score": fused[pid]}),
                "text": page["text"],
            })
        return results
