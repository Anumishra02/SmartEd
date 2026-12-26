# Hybrid Retrieval with Reciprocal Rank Fusion v1

Development-only evaluation using AI-assisted silver labels; these are not human-verified gold labels or a held-out test set.

Evaluated 24 queries and excluded PCM12-MAT-004. Eligible retrieval scope: 1,615 mapped pages. RRF combines full unique-page rankings; baseline top-10 rankings were reproduced and checked before fusion.

## Overall results

| Configuration | Queries | Recall@5 | Recall@10 | MRR@10 | nDCG@10 | Runtime (s) |
|---|---:|---:|---:|---:|---:|---:|
| bm25_400_rrf_k_20 | 24 | 0.7083 | 0.8542 | 0.6062 | 0.6585 | 0.1271 |
| bm25_400_rrf_k_60 | 24 | 0.7500 | 0.8542 | 0.6076 | 0.6597 | 0.1001 |
| bm25_400_rrf_k_100 | 24 | 0.7500 | 0.8542 | 0.6076 | 0.6597 | 0.0867 |
| bm25_600_rrf_k_20 | 24 | 0.7500 | 0.8125 | 0.5604 | 0.6233 | 0.0945 |
| bm25_600_rrf_k_60 | 24 | 0.7500 | 0.8125 | 0.5604 | 0.6233 | 0.0873 |
| bm25_600_rrf_k_100 | 24 | 0.7500 | 0.8125 | 0.5604 | 0.6233 | 0.0926 |
| bm25_800_rrf_k_20 | 24 | 0.7500 | 0.8750 | 0.5914 | 0.6569 | 0.0952 |
| bm25_800_rrf_k_60 | 24 | 0.7500 | 0.8125 | 0.5826 | 0.6397 | 0.1125 |
| bm25_800_rrf_k_100 | 24 | 0.7500 | 0.8125 | 0.5826 | 0.6397 | 0.0853 |

## Best configuration per metric

- recall_at_5: bm25_400_rrf_k_60, bm25_400_rrf_k_100, bm25_600_rrf_k_20, bm25_600_rrf_k_60, bm25_600_rrf_k_100, bm25_800_rrf_k_20, bm25_800_rrf_k_60, bm25_800_rrf_k_100 (0.7500)
- recall_at_10: bm25_800_rrf_k_20 (0.8750)
- mrr_at_10: bm25_400_rrf_k_60, bm25_400_rrf_k_100 (0.6076)
- ndcg_at_10: bm25_400_rrf_k_60, bm25_400_rrf_k_100 (0.6597)

## Review-method metrics

| Configuration | Method | Queries | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |
|---|---|---:|---:|---:|---:|---:|
| bm25_400_rrf_k_20 | inherited_ai_proposal | 20 | 0.7500 | 0.8500 | 0.6275 | 0.6797 |
| bm25_400_rrf_k_20 | codex_ai_page_review | 4 | 0.5000 | 0.8750 | 0.5000 | 0.5524 |
| bm25_400_rrf_k_60 | inherited_ai_proposal | 20 | 0.8000 | 0.8500 | 0.6292 | 0.6812 |
| bm25_400_rrf_k_60 | codex_ai_page_review | 4 | 0.5000 | 0.8750 | 0.5000 | 0.5524 |
| bm25_400_rrf_k_100 | inherited_ai_proposal | 20 | 0.8000 | 0.8500 | 0.6292 | 0.6812 |
| bm25_400_rrf_k_100 | codex_ai_page_review | 4 | 0.5000 | 0.8750 | 0.5000 | 0.5524 |
| bm25_600_rrf_k_20 | inherited_ai_proposal | 20 | 0.8000 | 0.8000 | 0.6058 | 0.6540 |
| bm25_600_rrf_k_20 | codex_ai_page_review | 4 | 0.5000 | 0.8750 | 0.3333 | 0.4699 |
| bm25_600_rrf_k_60 | inherited_ai_proposal | 20 | 0.8000 | 0.8000 | 0.6058 | 0.6540 |
| bm25_600_rrf_k_60 | codex_ai_page_review | 4 | 0.5000 | 0.8750 | 0.3333 | 0.4699 |
| bm25_600_rrf_k_100 | inherited_ai_proposal | 20 | 0.8000 | 0.8000 | 0.6058 | 0.6540 |
| bm25_600_rrf_k_100 | codex_ai_page_review | 4 | 0.5000 | 0.8750 | 0.3333 | 0.4699 |
| bm25_800_rrf_k_20 | inherited_ai_proposal | 20 | 0.8000 | 0.9000 | 0.6431 | 0.7028 |
| bm25_800_rrf_k_20 | codex_ai_page_review | 4 | 0.5000 | 0.7500 | 0.3333 | 0.4274 |
| bm25_800_rrf_k_60 | inherited_ai_proposal | 20 | 0.8000 | 0.8000 | 0.6325 | 0.6733 |
| bm25_800_rrf_k_60 | codex_ai_page_review | 4 | 0.5000 | 0.8750 | 0.3333 | 0.4717 |
| bm25_800_rrf_k_100 | inherited_ai_proposal | 20 | 0.8000 | 0.8000 | 0.6325 | 0.6733 |
| bm25_800_rrf_k_100 | codex_ai_page_review | 4 | 0.5000 | 0.8750 | 0.3333 | 0.4717 |

## Comparison with BM25-only and dense-only

Improvement is assessed metric-by-metric against the corresponding BM25 chunk size and dense baseline. See the JSON `baseline_comparison` for exact values and boolean comparisons.
- bm25_400_rrf_k_20: improves over corresponding BM25 on 4/4 metrics and dense on 4/4 metrics.
- bm25_400_rrf_k_60: improves over corresponding BM25 on 4/4 metrics and dense on 4/4 metrics.
- bm25_400_rrf_k_100: improves over corresponding BM25 on 4/4 metrics and dense on 4/4 metrics.
- bm25_600_rrf_k_20: improves over corresponding BM25 on 4/4 metrics and dense on 3/4 metrics.
- bm25_600_rrf_k_60: improves over corresponding BM25 on 4/4 metrics and dense on 3/4 metrics.
- bm25_600_rrf_k_100: improves over corresponding BM25 on 4/4 metrics and dense on 3/4 metrics.
- bm25_800_rrf_k_20: improves over corresponding BM25 on 4/4 metrics and dense on 4/4 metrics.
- bm25_800_rrf_k_60: improves over corresponding BM25 on 4/4 metrics and dense on 3/4 metrics.
- bm25_800_rrf_k_100: improves over corresponding BM25 on 4/4 metrics and dense on 3/4 metrics.

## Per-query metrics

The JSON and CSV contain all per-query metrics and top-10 fused page rankings for each of the nine configurations. The uncertain query is included as an excluded row per configuration.

Reconstructed BM25 ranking time: 8.015s total; dense ranking time including query model loading/encoding: 1.954s; hybrid total runtime: 10.963s.

## Validation
- Same 25 query IDs, 24 evaluated and the same uncertain ID across silver labels and both baseline reports.
- Relevant page ID arrays and review methods agree across silver labels and both baselines.
- Both baselines report the same 1,615 eligible pages; reconstructed full rankings contain those unique page IDs.
- Reconstructed BM25 and dense top-10 rankings and all four metrics match their saved baseline outputs.
- Fused rankings contain unique page IDs; source ranks are 1-based and no raw retrieval score is used.
- Only eligible page text was decoded; excluded page chunk rows were scanned as bytes for ID alignment only.
- Hybrid per-query CSV and JSON results are checked for agreement.
- CSV and JSON agree for all 225 configuration/query rows.

## Input and artifact SHA-256
- `data/evaluation/pcm_queries_silver_v1.jsonl`: `d5e44bee17f6a76ea10535a309e9d8997644935026c7d37e1a29c9132cc2bca7`
- `reports/pcm_chapter_page_map_v2.json`: `14361be735ad549c89388918e444444ff2de118b0da920386ae084d630bdf433`
- `reports/bm25_baseline_v1.json`: `eaa1c076917a88f3d7689323aa109063dc9ab44d31578207ddb6f147a71976a4`
- `reports/dense_baseline_v1.json`: `ed7a5cadece68e555c7d130781529e8225b6ffa4e4836e8d5c50bcd39dd3e80f`
- `data/evaluation/bm25_baseline_per_query_v1.csv`: `8485b0a4976898dd03ff2615655875bf1f3161934b731a6504e58c76b3f469bf`
- `data/evaluation/dense_baseline_per_query_v1.csv`: `8b3caa050fd9e66f79cac8ebe08e59f2bec1feb4e816ab9ca9918d9aa21a42b5`
- `src/run_bm25_baseline.py`: `0e4242c47bfb7986be1c039654212f30303fd59b6018c1258de5dc2b1ce20963`
- `src/run_dense_baseline.py`: `ed47d93f9ea639377fb4820dbe09b32a557b2b60edf697a5c53181a6f521364a`
- `data/processed/retrieval_chunks_v1/chunks_400.jsonl`: `2403b3520aad7df2e13f3bf6ef80a91a971edbb7c31d040c850a1f39310c87a3`
- `data/processed/retrieval_chunks_v1/chunks_600.jsonl`: `232c71593f190dcc788984912efd1467cebd631aaedb6a26efaa830b83d58492`
- `data/processed/retrieval_chunks_v1/chunks_800.jsonl`: `f5c9a180fcd69b0e4110f8a68cd11dcce87ae6865e1ce2fc6f6a96098c390800`
- `data/processed/retrieval_chunks_dense_v1/chunks_200.jsonl`: `ec44ee92034fbeb51ee66c87a25369ee8c43e0c9813c6924e33d6ac782391c2d`
- `data/processed/dense_index_v1/index_manifest.json`: `f50c5db971cec2091428febf2d78e7626910353423556f57f4c983dd07ac6b33`
- `data/processed/dense_index_v1/embeddings.npy`: `2fd158f3f1fe0b7b9a60834dd57201b5020c7ee316376886bd4565ce08b766f5`
- `data/processed/dense_index_v1/chunk_ids.jsonl`: `d933959387eb69f7f47f6ad77b6c390092d34e71fb18f9982b8ecd85631266df`
- `src/run_hybrid_rrf.py`: `c256af8bbb33dce513d2f17358112e20f3f08ec1205410de8561b33f7318d6aa`
