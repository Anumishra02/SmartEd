"""Build a reproducible dense vector index for PCM chunks."""

import hashlib
import json
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parent.parent

CHUNKS = ROOT / "data/processed/retrieval_chunks_dense_v1/chunks_200.jsonl"
OUT = ROOT / "data/processed/dense_index_v1"

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
BATCH_SIZE = 64


def file_sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main():
    if not CHUNKS.is_file():
        raise FileNotFoundError(CHUNKS)

    OUT.mkdir(parents=True, exist_ok=True)

    embeddings_path = OUT / "embeddings.npy"
    ids_path = OUT / "chunk_ids.jsonl"
    manifest_path = OUT / "index_manifest.json"

    for path in (embeddings_path, ids_path, manifest_path):
        if path.exists():
            raise FileExistsError(
                f"Output already exists; refusing to overwrite: {path}"
            )

    chunk_ids = []
    texts = []

    with CHUNKS.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            chunk = json.loads(line)

            if not chunk.get("chunk_id") or not chunk.get("text"):
                raise ValueError(f"Invalid chunk at line {line_number}")

            chunk_ids.append(chunk["chunk_id"])
            texts.append(chunk["text"])

    if len(chunk_ids) != len(set(chunk_ids)):
        raise ValueError("Duplicate chunk IDs detected")

    print(f"Chunks loaded: {len(texts)}")
    print(f"Loading model: {MODEL_NAME}")

    model = SentenceTransformer(MODEL_NAME)

    if model.max_seq_length != 256:
        raise RuntimeError(
            f"Unexpected model limit: {model.max_seq_length}"
        )

    print(f"Device: {model.device}")
    print(f"Maximum sequence length: {model.max_seq_length}")

    vectors = model.encode(
        texts,
        batch_size=BATCH_SIZE,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )

    vectors = np.asarray(vectors, dtype=np.float32)

    if vectors.shape != (len(texts), 384):
        raise ValueError(f"Unexpected embedding shape: {vectors.shape}")

    if not np.isfinite(vectors).all():
        raise ValueError("Embeddings contain NaN or infinite values")

    norms = np.linalg.norm(vectors, axis=1)

    if not np.allclose(norms, 1.0, atol=1e-4):
        raise ValueError("Embedding normalization check failed")

    np.save(embeddings_path, vectors)

    with ids_path.open("x", encoding="utf-8") as handle:
        for chunk_id in chunk_ids:
            handle.write(json.dumps({"chunk_id": chunk_id}) + "\n")

    manifest = {
        "schema_version": "1.0",
        "model": MODEL_NAME,
        "dimensions": int(vectors.shape[1]),
        "max_sequence_length": model.max_seq_length,
        "normalized": True,
        "similarity_metric": "cosine",
        "batch_size": BATCH_SIZE,
        "chunk_count": len(chunk_ids),
        "embedding_shape": list(vectors.shape),
        "dtype": str(vectors.dtype),
        "chunk_file": str(CHUNKS.relative_to(ROOT)),
        "chunk_file_sha256": file_sha256(CHUNKS),
        "embeddings_file": embeddings_path.name,
        "chunk_ids_file": ids_path.name,
    }

    with manifest_path.open("x", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2)

    print("\nDENSE INDEX BUILD SUCCESSFUL")
    print("Embedding shape:", vectors.shape)
    print("Embedding dtype:", vectors.dtype)
    print("Mean vector norm:", float(norms.mean()))
    print("Embeddings:", embeddings_path)
    print("Chunk IDs:", ids_path)
    print("Manifest:", manifest_path)


if __name__ == "__main__":
    main()
