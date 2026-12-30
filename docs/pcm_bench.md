# SmartEd-PCM-Bench

PCM-Bench is the private human-review dataset for SmartEd 2.0. The 24 historical silver queries remain a separate development regression suite. Use the new benchmark to compare retrieval models, choose operating points on validation, and measure final results on an independently reviewed test set.

## Review the first pilot

The initial local batch has 24 original draft questions, four per Class 11/12 and subject combination. It covers conceptual, numerical, formula, multi-concept and corpus-coverage questions. Add genuine diagram inputs and additional abstention cases before expanding to 150–300 reviewed questions.

The current corpus has eligible Class 12 Chemistry text for Amines only. The revised pilot uses three Amines drafts and one corpus-coverage draft for that stratum. A chapter-disjoint benchmark covering Class 12 Chemistry in every split needs additional eligible chapters. Keep this coverage gap visible when interpreting aggregate scores.

The [corpus intelligence milestone](corpus_intelligence.md) provides a separate staged map with eligible pages across all ten Class 12 Chemistry chapters and an expanded review packet. Use its map explicitly when reviewing or freezing those questions.

The [private Review Lab](milestone3.md) supports PDF evidence review, autosave, and independent agreement exports from that packet.

The [Milestone 4 protocol](milestone4.md) defines the focused eight-question Chemistry cohort, paired scoring, and the gates for independent test creation and model training.

The review packet puts BM25 and application hybrid candidate pages into one deduplicated pool, sorted by page ID. Rankings are hidden from reviewers. Search the chapter and add relevant pages the pool missed. Candidate pages start as unjudged.

Each JSONL row contains:

| Fields | Reviewer task |
| --- | --- |
| `query_id`, `query`, `grade`, `subject`, `chapter_id` | Confirm the wording, scope and anchor chapter. |
| `chapter_group`, `question_family`, `split` | Assign related topics and paraphrases to the same split. Combine chapter groups that share substantially the same material. |
| `reasoning_type`, `difficulty`, `image_path` | Label the reasoning and difficulty. For diagram questions, retain the private image reference. |
| `answerability`, `expected_answer`, `evidence` | Write a model-independent answer or abstention rationale. Use a page ID and a locator such as a section, paragraph or figure. |
| `judgments`, `hard_negative_page_ids` | Mark candidate pages direct, partial, irrelevant or unjudged. Designate confusing, explicitly irrelevant pages as hard negatives. |
| `adjudication_state`, `reviewers`, judgment `reviewers` | Record actual reviewer IDs. Use an independent second reviewer for test questions and resolve disagreements before release. |
| `corpus_snapshot` | Keep the SHA-256 fingerprint supplied with the packet. |

Keep working files under the ignored `data/evaluation/pcm-bench/` directory. The command checks page IDs against eligible application pages and checks chapter, question family and duplicate-question boundaries. Reviewers still need to check near-duplicates and topic overlap manually. Inspect coverage by class, subject and reasoning type before freezing a release.

## Local commands

From the repository root in PowerShell, using the existing SmartEd environment and local PCM corpus:

```powershell
$env:PYTHONPATH = 'src'
$bench = 'data/evaluation/pcm-bench'
$py = '.\venv\Scripts\python.exe'
& $py -B -m evaluation.pcm_bench validate --dataset "$bench/pilot-review-v1.jsonl"
& $py -B -m evaluation.pcm_bench pool --dataset "$bench/pilot-drafts-v1.jsonl" --output "$bench/pilot-review-v2.jsonl"
```

Preserve the original packet and edit a copy. After review, provide a validation-only file to export it to the existing application runner. Train, validation and test records use the same schema. A freeze validates the combined release, writes each split separately, and records hashes in a manifest. Use a new version directory for every release.

```powershell
& $py -B -m evaluation.pcm_bench freeze --dataset "$bench/reviewed-release.jsonl" --output "$bench/v0.1"
& $py -B -m evaluation.pcm_bench export-validation --dataset "$bench/v0.1/validation.jsonl" --output "$bench/v0.1-app-validation.jsonl"
& $py -B -m evaluation.app_runner --dataset "$bench/v0.1-app-validation.jsonl" --output-dir "$bench/runs" --bm25-only
& $py -B -m evaluation.app_runner --dataset "$bench/v0.1-app-validation.jsonl" --output-dir "$bench/runs" --minilm-only
& $py -B -m evaluation.app_runner --dataset "$bench/v0.1-app-validation.jsonl" --output-dir "$bench/runs"
```

Keep the frozen test split with a designated reviewer. The model-selection workflow consumes validation only. Later training exports should use the training split and its judged evidence and negatives, with a model revision and input fingerprint in each experiment manifest.

## Experiment order

1. Re-run BM25, MiniLM and hybrid fusion using the same reviewed queries, corpus fingerprint and evaluation cutoffs. The MiniLM-only ablation keeps the app's lexical gate and class and subject filters, then scores pages by their highest dense chunk similarity. The application report separates first-query latency from subsequent-query P50 and P95.
2. Compare BGE-small, E5-base and BGE-M3 as separate dense runs. Carry the best quality/latency trade-off into hybrid fusion.
3. Evaluate reranking and rewriting independently, then check whether their gains hold when combined. Record availability and fallback modes, indexing time, memory, and P50/P95 query latency separately from quality.
4. Fine-tune only after the training split has trustworthy positives and hard negatives. Record the pretrained checkpoint, loss, hyperparameters, data hashes, learning curves and failure examples.

Formula, chemistry and diagram recognition require separate annotations and acceptance metrics. The adaptive learning prototype needs consented activity data to validate learning estimates. Connect the Evaluation Studio to versioned run outputs as these workstreams produce measured results.

## First application ablation

The 29 December 2026 run used the same 24 historical silver development queries, local corpus and top-five cutoff in all three modes. Every request ran in its requested mode. Latency is the adapter time on one local machine. P50/P95 cover 23 queries after the first request, which includes lazy initialization where applicable.

| Ranker | Precision@5 | Recall@5 | MRR@5 | nDCG@5 | First query (ms) | P50 (ms) | P95 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Application BM25 | 0.1917 | 0.8542 | 0.5542 | 0.6131 | 16.9 | 14.1 | 18.0 |
| MiniLM only | 0.1417 | 0.6458 | 0.4340 | 0.4873 | 27,104.8 | 54.2 | 64.3 |
| BM25 + MiniLM with RRF | 0.1667 | 0.7500 | 0.5965 | 0.6229 | 23,751.0 | 158.7 | 258.6 |

BM25 led on recall and latency, while hybrid led on MRR and nDCG. The silver sample is suitable for regression checks. Model selection needs the human-reviewed benchmark. The local reports are in `data/evaluation/runs/pcm-bench-ablation-20261229-081358/`.
