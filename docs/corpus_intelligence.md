# SmartEd corpus intelligence and retrieval research

## Finding

Both Class 12 Chemistry volumes were already present. Their SHA-256 values and page counts matched the active inventory, and canonical extraction had 167 of 172 physical pages for Part I and 160 of 164 for Part II. The production page map admitted only 19 Amines pages because the previous pagination calibration had no accepted offset for Part I and only a short accepted span for Part II. Mapping restricted retrieval eligibility before ranking. The dense index already contained vectors for the missing coverage.

The new development repair scans the 88–94% footer band in each verified PDF. It observed 135 matching folios in Part I and 138 in Part II. Printed minus physical page number is −32 for Part I and +138 for Part II. The repair checks those observations against the recorded table-of-contents chapter ranges and joins by the exact registered file, SHA-256, edition, subject, class, part, and physical page. It checks agreement with the existing Amines mapping. It admits direct observations and retains existing approved pages unless they are protected. Folio gaps remain gaps.

The staged map has **273 eligible pages across all ten Class 12 Chemistry chapters**, representing 96.1% of the 284 printed chapter pages in the table of contents. The existing dense index already covers 967 chunks from those pages. The staged research map excludes protected source pages, including one pre-existing mapped page detected by the stricter local evaluation allowlist. The production map remains the published application input. The staged map and reports live under ignored `data/` paths.

## Reproduce the audit and review packet

Use SmartEd's existing Python environment and its authorized local source inventory. Run from the project root:

```powershell
$env:PYTHONPATH = 'src'
$py = '.\venv\Scripts\python.exe'
$audit = 'data/corpus-intelligence/audit-next'
& $py -B -m corpus.audit --stage-chemistry --output-dir $audit
$map = "$audit/staged-map.json"
$packet = 'data/evaluation/pcm-bench/corpus-next-development'
& $py -B -m corpus.draft_questions --map $map --output-dir $packet
& $py -B -m evaluation.pcm_bench validate --map $map --dataset "$packet/review-packet.jsonl"
```

The audit writes `audit.json` and `audit.md` for all 74 chapters. The JSON records the expected and actual PDF page counts, verified asset hashes, duplicates, source extraction coverage, mapped chapter coverage, quality flags, exclusions and index memberships. Formula coverage comes from the existing development crop artifact. There is no corpus-wide diagram annotation inventory. Suspicious text counts are a screening heuristic, with short text and replacement characters flagged for inspection.

The missing-assets manifest is empty for the mapped PCM inventory in this checkout. If a later inventory identifies a missing or unverified asset, use a legally available copy from the publisher or an authorized institutional source. Verify the edition, pages and SHA-256 against the local inventory before adopting it. A different edition requires its own mapping evidence. Preserve the existing source files, manifests and research results.

The 178-question packet spans all 74 chapters and contains 142 conceptual, six numerical, six formula, six diagram, six multi-concept and 12 boundary drafts. It combines existing SmartEd practice questions and their misconception variants with original scenarios and diagrams. It records candidate evidence and candidate hard negatives with page provenance. All judgments are unjudged. Treat bank-derived items as development material, and commission independent questions for the frozen test. Reviewers must verify answers, improve category balance, and directly approve evidence and hard negatives. See the [PCM-Bench review and release workflow](pcm_bench.md).

## Development retrieval experiments

Start with the exact silver development export from the existing replay workflow. The research runner can use the published map or a staged map without changing the tutor's retrieval policy. It assesses a shared chunk pool with BM25, MiniLM, BGE-small and E5-base, weighted RRF, and optional cross-encoder reranking. The historical application runner remains the reference for app-path numbers. The standalone research scorer rebuilds its BM25 index over the requested evaluation strata and applies a stricter protected-page filter, so its scores belong in a separate table.

The optional packages are the existing Sentence Transformers and PyTorch research dependencies. Install `psutil` if process RSS is needed. Provision public model snapshots into `data/corpus-intelligence/model-cache/` with `huggingface_hub.snapshot_download` and the `TORCH_SNAPSHOT_FILES` allowlist from the runner. Inference uses local files only. Model cards describe the [BGE query instruction](https://huggingface.co/BAAI/bge-small-en-v1.5), [E5 query and passage prefixes](https://huggingface.co/intfloat/e5-base-v2), and [MiniLM cross-encoder](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2).

```powershell
@'
from huggingface_hub import snapshot_download
from evaluation.research_retrieval import RESEARCH_DIR, TORCH_SNAPSHOT_FILES

revisions = {
    "BAAI/bge-small-en-v1.5": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
    "intfloat/e5-base-v2": "f52bf8ec8c7124536f0efb74aca902b2995e5bcd",
    "cross-encoder/ms-marco-MiniLM-L6-v2": "233902d25c440f23af6f7d6e94d2946bac0bee0a",
}
for model, revision in revisions.items():
    snapshot_download(model, revision=revision, cache_dir=RESEARCH_DIR / "model-cache",
                      allow_patterns=TORCH_SNAPSHOT_FILES)
'@ | & $py -B -
```

Pinned downloads may leave only the commit snapshot in cache. Pass `--revision` with the corresponding BGE or E5 commit when running from that cache.

```powershell
$ds = 'data/evaluation/runs/pcm-bench-ablation-20261229-081358/queries.jsonl'
& $py -B -m evaluation.research_retrieval --dataset $ds --mode bm25 --output data/corpus-intelligence/bm25-next.json
& $py -B -m evaluation.research_retrieval --dataset $ds --mode dense --model bge-small --revision 5c38ec7c405ec4b44b94cc5a9bb96e735b38267a --grade 11 --subject Chemistry --cpu-threads 4 --output data/corpus-intelligence/bge-next.json
& $py -B -m evaluation.research_retrieval --dataset $ds --mode dense --model e5-base --revision f52bf8ec8c7124536f0efb74aca902b2995e5bcd --grade 11 --subject Chemistry --cpu-threads 4 --output data/corpus-intelligence/e5-next.json
& $py -B -m evaluation.research_retrieval --dataset $ds --mode hybrid --weights 1 1 --depth 15 --map $map --output data/corpus-intelligence/fusion-next.json
& $py -B -m evaluation.research_retrieval --dataset $ds --mode hybrid --weights 1 1 --depth 15 --map $map --rerank --output data/corpus-intelligence/rerank-next.json
```

Reports include shared retrieval metrics, per-subject and per-reasoning-type results, cold first-query time, warm P50/P95, process RSS when available, vector bytes, index setup time, model revisions and dataset and map fingerprints. The historical labels lack reasoning types. Their breakdown correctly reports that dimension as unavailable. Cold time includes building or loading the index for the run. Process RSS is a before/after snapshot. It does not measure peak RSS.

The completed cross-encoder comparison used the same 24 historical silver queries, scope, equal RRF weights, and a 15-page candidate depth in both runs. These are single-machine timings.

| Method | Precision@5 | Recall@5 | MRR@5 | nDCG@5 | Warm P50 | Warm P95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| MiniLM + BM25 weighted RRF | 0.1667 | 0.7500 | 0.5965 | 0.6229 | 88 ms | 107 ms |
| Same fusion with MiniLM cross-encoder | 0.1833 | 0.8333 | 0.7431 | 0.7496 | 3,581 ms | 3,819 ms |

The cross-encoder improved nDCG@5 for 10 queries, regressed one, and left 13 unchanged. The largest subject gain was Mathematics, from 0.3694 to 0.6043 across nine queries. Physics improved from 0.7511 to 0.8551 across ten. Class 11 Chemistry fell from 0.8226 to 0.8000 across five.

The silver set has no Class 12 Chemistry questions, so the ranking scores cannot validate the Chemistry repair. The repair is supported by verified source pagination and index coverage. Re-run retrieval on independently reviewed Chemistry queries before changing application behavior.

The scoped embedding comparison used all eligible Class 11 Chemistry pages and the same five silver queries for every ranker. All three dense runs used the same dense-chunk file. The MiniLM run reused stored vectors, while BGE and E5 encoded the chunks for their runs.

| Ranker | Recall@5 | MRR@5 | nDCG@5 | Warm P50 |
| --- | ---: | ---: | ---: | ---: |
| BM25 | 0.9000 | 0.6500 | 0.6611 | 11 ms |
| MiniLM | 0.9000 | 0.5833 | 0.6528 | 36 ms |
| BGE-small | 0.9000 | 0.8500 | 0.8088 | 42 ms |
| E5-base | 0.7000 | 0.5500 | 0.5635 | 123 ms |

BGE-small ranked better in this five-query sample. The sample supports a shortlist for further evaluation, with no evidence for selecting a model across PCM. Raw run files retain exact cold-start and indexing times, RSS snapshots, and model revisions. Compare cold timings only across runs with matching index reuse and machine conditions.

A separate run used `--top-k 5 --lexical-shortlist 5` with each dense model. The shared BM25 prefilter admitted 24 distinct pages across the five queries. E5 and MiniLM each had 0.9000 Recall@5 after reordering their query-specific candidate sets. MiniLM reached 0.7875 nDCG@5 and E5 reached 0.7226. These scores measure ordering within a fixed shortlist. The report records the lexical prefilter's time separately.

## Fine-tuning readiness

```powershell
& $py -B -m evaluation.train_retriever --model-smoke
& $py -B -m evaluation.train_retriever --release data/evaluation/pcm-bench/future-v1 --map $map
```

The first command checks the contrastive objective and optional local model forward pass on synthetic CPU inputs. The second checks the reviewed training and validation inputs without taking optimizer steps. A later authorized training run can add `--execute --device cuda --output data/evaluation/pcm-bench/checkpoints/v1`. CPU is the default. The training script uses an explicit positive page and a confirmed hard negative, seeded shuffling, validation-loss early stopping, versioned checkpoints and a loss-history manifest. Its split reader opens train and validation only. Content is materialized only for reviewed eligible page IDs.

| Gate | Status |
| --- | --- |
| Corpus coverage across subjects | Staged coverage for all 74 chapters. Review the remaining page gaps before promotion. |
| Human-reviewed positives | Pending. |
| Verified hard negatives | Pending. |
| Leakage-free train and validation splits | Validation checks implemented. Actual splits pending independent review. |
| Frozen independent test set | Pending. Keep it with the designated reviewer. |
| Strong pretrained baselines | Development runs completed. Confirm on reviewed validation data. |
| Reproducible training and evaluation scripts | CLI, split checks and CPU forward dry run verified. No optimizer steps were taken. |
