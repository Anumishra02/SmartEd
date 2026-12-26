# SmartEd Retrieval Evaluation Lab — milestone 1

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
- Unjudged retrieved pages are not silently treated as irrelevant; report their count and judged coverage. Metric values are provisional lower bounds when retrieved results remain unjudged. Metric values are provisional lower bounds when retrieved results remain unjudged.
- Queries with no relevant judgments have undefined recall, nDCG and MRR. Aggregate output reports each metric's denominator.
- Report cutoffs only when the adapter can actually return at least that many results. The current application default returns at most eight pages, so application runs must use `--cutoffs 5`; the saved full-ranking replay can use `--cutoffs 5,10`.

## Initial commands

The saved replay runner accepts a protected local JSONL dataset:

```powershell
$env:PYTHONPATH = 'src'
python -m evaluation.runner --dataset data/evaluation/pcm_retrieval_pilot_v1.jsonl
```

The saved report defaults to `reports/hybrid_rrf_v1.json`. Run artifacts are written with exclusive creation under `data/evaluation/runs/`, which is ignored by Git.

For the actual application path, run:

```powershell
$env:PYTHONPATH = 'src'
python -m evaluation.app_runner --dataset data/evaluation/pcm_retrieval_pilot_v1.jsonl --cutoffs 5
```

The app runner starts SmartEd locally without making tutor/provider calls. It records the retrieval mode (`hybrid`, `lexical_gate`, `bm25`, `bm25_fallback`, `out_of_scope`, or `empty_query`) and any fallback reason per query. The current app result limit is eight pages, so do not request `@10` from this adapter.

## Application adapter

Construct `ApplicationRetrievalAdapter(app.state.retrieval, max_results=8)` inside a controlled local evaluation harness and call `evaluate_dataset` with the same query records. This calls the app's actual retrieval policy, including its lexical gate, scope filters, lazy index initialization and fallback. Do not initialize a public API or send student data to a provider for retrieval-only evaluation.

## Validation and limitations

The synthetic tests cover metric denominators, duplicate handling, unjudged results, group leakage, reviewer provenance, saved order replay and the app retrieval contract.

This first milestone is not complete until the saved 24-query baseline is reproduced against the historical labels, app results (including empty rankings and fallback reasons) are captured, and the human-reviewed 60-query pilot is independently adjudicated. The application harness is included, but runtime asset-backed replay must be run in the protected local workspace.
