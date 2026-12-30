# SmartEd Retrieval Evaluation Lab — milestone 1

For the new human-review dataset, see [SmartEd-PCM-Bench](pcm_bench.md).

## Scope

This milestone creates shared dataset contracts and ranking metrics, plus two adapters:

1. Saved-ranking replay for historical experiment artifacts.
2. Application adapter using the same `retrieve(query, subject, grade)` contract called by the tutor.

The adapters must feed the same metric implementation. This milestone does not select a new embedding model, regenerate an index, alter historical reports, or access the frozen test split.

## Privacy boundary

- Keep NCERT PDFs, extracted page text, images, chunks, embeddings, human annotations and query text in the protected local `data/` tree.
- Commit only code, synthetic fixtures, schema documentation and aggregate metrics that contain no textbook excerpts or sensitive annotations.
- Do not commit the 60-query pilot dataset. Store it locally and record its SHA-256 in each run manifest.

## Dataset contract

Each JSONL query record contains:

- `query_id`, `query`, `grade`, `subject`
- `chapter_group`, `question_family`, `corpus_snapshot`, `split`
- `adjudication_state`: `silver`, `single_review`, `double_review`, or `adjudicated`
- `answerability`: `answerable`, `unanswerable`, or `out_of_scope`
- `judgments`: page IDs with `direct`, `partial`, `irrelevant`, or `unjudged` labels and reviewer provenance

A chapter/topic group may occur in only one split. An answerable query must have at least one direct or partial judgment. The pilot target is approximately ten queries per grade/subject stratum. The held-out test set must be independently frozen before tuning.

## Metrics

- Precision@K uses K as its denominator, so short result lists are penalized.
- Recall@K and MRR treat direct and partial pages as relevant.
- nDCG uses gains 2 for direct, 1 for partial and 0 for irrelevant.
- Duplicate retrieved page IDs count once, preserving their first rank.
- Unjudged retrieved pages are not silently treated as irrelevant; report their count and judged coverage. Metric values are provisional lower bounds when retrieved results remain unjudged.
- Queries with no relevant judgments have undefined recall, nDCG and MRR. Aggregate output reports each metric's denominator.
- Report cutoffs only when the adapter can actually return at least that many results. The current application default returns at most eight pages, so application runs must use `--cutoffs 5`; the saved full-ranking replay can use `--cutoffs 5,10`.

## Historical silver replay

Import the historical labels into the versioned JSONL contract. The importer verifies the label file and page map against the saved report digests. It keeps the original binary relevant-page set, encodes historical positives as `direct` for metric compatibility, and preserves silver provenance. The `legacy:` question-family identifiers are placeholders for this development replay. Human review and family assignment belong to the separate pilot.

```powershell
$env:PYTHONPATH = 'src'
$run = 'data/evaluation/runs/legacy-silver-review'
& .\venv\Scripts\python.exe -B -m evaluation.legacy --output "$run/queries.jsonl"
& .\venv\Scripts\python.exe -B -m evaluation.runner --dataset "$run/queries.jsonl" --output-dir $run
```

The default saved report is `reports/hybrid_rrf_v1.json`. The runner verifies each historical metric available at the requested cutoffs against the saved results for every evaluated query. Use a new output directory when repeating the import. The commands write exclusively under the ignored local `data/` tree.

For the actual application path, run:

```powershell
$env:PYTHONPATH = 'src'
& .\venv\Scripts\python.exe -B -m evaluation.app_runner --dataset "$run/queries.jsonl" --output-dir $run `
  --report reports/hybrid_rrf_v1.json --cutoffs 5 --diagnose-scope
& .\venv\Scripts\python.exe -B -m evaluation.app_runner --dataset "$run/queries.jsonl" --output-dir $run --bm25-only
```

The runner instantiates the same retrieval service used by SmartEd without starting an HTTP server or initializing a provider or student database. It records the retrieval mode (`hybrid`, `lexical_gate`, `bm25`, `bm25_fallback`, `out_of_scope`, or `empty_query`) and per-query timing. Metrics at K are emitted only for requested, attainable cutoffs. Use `@5` for the eight-result application configuration. `--diagnose-scope` saves the unscoped hybrid top five for every changed ranking to check whether the class and subject policy accounts for the discrepancy.

## Application adapter

Construct `ApplicationRetrievalAdapter(Retrieval(Curriculum(), True), max_results=8)` and call `evaluate_dataset` with the same query records. The adapter uses the actual lexical gate, class/subject filters, lazy index initialization and fallback. The runner checks the corpus digest against the imported dataset and records fingerprints for the local retrieval artifacts and code used in the run.

## Local validation on 27 December 2026

The importer kept 24 silver development queries and excluded one uncertain query. All four historical metrics matched on each of the 24 queries. The saved run reported **0.7500 Recall@5**, **0.8542 Recall@10**, **0.6076 MRR@10**, and **0.6597 nDCG@10**.

| Actual app mode | Recall@5 | MRR@5 | nDCG@5 | Empty rankings |
| --- | ---: | ---: | ---: | ---: |
| Hybrid | 0.7500 | 0.5965 | 0.6229 | 0/24 |
| Configured page-level BM25 | 0.8542 | 0.5542 | 0.6131 | 0/24 |

The hybrid adapter served all 24 requests in hybrid mode. On the same local corpus, a simulated missing-index run fell back to BM25 for all 24 and produced the exact same rankings as configured BM25. The page-level BM25 numbers come from the application fallback scorer, which differs from the saved BM25-400 chunk benchmark. The silver sample favors page-level BM25 on recall and hybrid on rank-sensitive metrics. This comparison leaves model selection open for human-labelled evaluation.

The scope diagnostic accounted for all 14 changed top-five rankings. Thirteen changed membership and one only changed order. The unscoped hybrid reproduced the saved top five exactly for all 14. Eight unscoped top fives contained at least one page outside the requested class or subject. For the other six, filtering and reranking each BM25 and dense list before fusion still changed the final top five. No query changed Recall@5. The local run report lists the removed pages, added pages and shared rank changes for each discrepancy.

The full test suite passed **83 tests and three subtests**. The human-reviewed 60-query pilot is a separate dataset and remains pending. The silver replay used no held-out test data. Per-query artifacts, query text and judgments are local under `data/evaluation/runs/legacy-silver-validation-20261227/`.
