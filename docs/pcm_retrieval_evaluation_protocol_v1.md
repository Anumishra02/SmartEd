# PCM-Wide Retrieval Evaluation Protocol v1.0

## 1. Objective

Evaluate retrieval quality across the complete NCERT Physics, Chemistry, and Mathematics corpus for Classes 11 and 12.

## 2. Corpus

- Source: `data/processed/pcm_pages_v1.jsonl`
- Pages: 2,211
- Subjects: Physics, Chemistry, Mathematics
- Classes: 11 and 12
- Corpus SHA-256: `40e58c3a485e89556cfbb3318d4a83ede4592fc73619da3aefe4d7e2f22c8b17`

## 3. Retrieval configurations

| Configuration | Chunking | Retrieval |
| ------------- | --------------------------------- | ---------------------- |
| BM25-400 | 400 tokens, 80 overlap | BM25 |
| BM25-600 | 600 tokens, 80 overlap | BM25 |
| BM25-800 | 800 tokens, 80 overlap | BM25 |
| Dense-200 | 200 tokens, 40 overlap | all-MiniLM-L6-v2 |
| Hybrid | Best development BM25 + Dense-200 | Reciprocal Rank Fusion |

Dense retrieval uses the existing validated embeddings. Do not regenerate embeddings during evaluation.

## 4. Evaluation dataset

Initial target: 60 independently authored questions.

- 10 questions per class/subject combination.
- Questions must be natural-language information needs.
- Questions must not be copied from textbook headings or TOC entries.
- Each question must have one or more manually verified relevant page IDs.
- Each question must be assigned a chapter/topic group.

## 5. Leakage prevention

Split by chapter/topic group before tuning.

- Development: approximately 40 questions.
- Test: approximately 20 questions.
- No chapter/topic group may occur in both splits.
- Freeze test questions and gold page IDs before retrieval tuning.
- Do not use test results to select chunk sizes, fusion weights, or model settings.

## 6. Metrics

Primary:

- Page-level Recall@5
- Page-level Recall@10
- Mean Reciprocal Rank (MRR)

Report:

- Per-query results
- Per-subject/class results
- Overall macro averages
- Query-level bootstrap confidence intervals

Deduplicate retrieved results by page ID before calculating page-level metrics.

## 7. Hybrid retrieval

Use Reciprocal Rank Fusion:

`RRF(d) = Σ 1 / (k + rank_i(d))`

Select fusion parameters using development data only.

## 8. Reproducibility

Record:

- Corpus hash
- Chunk-file hashes
- Embedding-index hash
- Model name and revision
- Retrieval parameters
- Evaluation dataset hash
- Random seeds
- Python and package versions

## 9. Reporting restrictions

- Do not combine this benchmark with the legacy Chemistry 11 TOC-derived benchmark.
- Do not claim statistical superiority without supporting confidence intervals.
- Do not publish copyrighted NCERT source text, PDFs, chunks, or extracted page content.
- Report limitations and evaluation-set size clearly.

## 10. Status

Protocol: DRAFT — not yet frozen.

No PCM-wide retrieval performance claims are authorized until the test set is frozen and evaluated.
