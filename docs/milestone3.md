# Milestone 3 · Review, retrieval efficiency and scientific verification

## Local Review Lab

The Review Lab is a separate loopback FastAPI process. It does not mount the review packet, PDFs, or annotation endpoints in the student app. The lab verifies the staged map and source PDF hashes, renders eligible pages on demand, and serves the images with local-only, no-store responses. The server rejects foreign hosts and origins. It is designed for a trusted local machine.

```powershell
$env:PYTHONPATH = 'src'
$py = '.\venv\Scripts\python.exe'
$map = 'data/corpus-intelligence/audit-v4/staged-map.json'
$packet = 'data/evaluation/pcm-bench/corpus-v5-development/review-packet.jsonl'
& $py -B -m evaluation.review_lab --packet $packet --map $map
```

Open http://127.0.0.1:8771 and enter your assigned reviewer ID. Use a different ID for each actual reviewer. The service checks distinct IDs and agreement. Your review process establishes that the two people worked independently.

1. Filter the queue by class, subject, chapter, difficulty or reasoning type. Search by wording or ID.
2. Read the question, answer draft, and any supplied diagram. Open the answer preview for simple superscripts and subscripts. Use the original textbook image to inspect equations in context.
3. Confirm the printed and physical page numbers. Mark a page as direct evidence when it supports the answer, partial when it supports only part, or irrelevant. Record a heading, paragraph or figure for each positive. Mark a hard negative only when it is irrelevant but plausibly confusable. Open another chapter in the same class and subject when the suggested pages miss the answer.
4. Edit the expected answer or abstention rationale. Choose **Approve**, **Correct**, **Reject** or **Ambiguous**. Include a note for corrections. A later edit returns the decision to draft until you confirm it again. Alt + Left/Right navigates and Ctrl + S saves. Completed saves live in SQLite. Session storage recovers edits that had yet to save in the same browser tab.
5. Choose a new version at the bottom and enter the other reviewer ID. The bundle always preserves each reviewer's original decisions, answers, page labels, notes, revision and timestamp in `independent-reviews.jsonl`. It writes a separate `validation.jsonl` when labels qualify for scoring. The manifest records joint page-label counts, observed agreement, Cohen’s kappa when defined, and file hashes. Kappa is computed only on pages both reviewers explicitly judged, so interpret it alongside the number of jointly judged pages and incomplete reviews.

### Adjudicate before freezing

Assign a third person who did not submit either independent review. They read the original evidence and both records in `independent-reviews.jsonl`. Copy `adjudication-queue.jsonl` within the private workspace and fill each row's `resolution` with an `accept`, `reject`, or `defer` disposition and a rationale. Keep every query ID. An acceptance also needs the final `answerability`, `expected_answer`, and final judgment objects with `page_id`, `label`, `locator`, and `hard_negative`. The command archives the original labels alongside the resolution and records who actually supported each final page label.

```powershell
$bundle = 'data/evaluation/pcm-bench/.../exports/review-1'
$resolutions = "$bundle/resolutions-reviewed.jsonl"
Copy-Item "$bundle/adjudication-queue.jsonl" $resolutions
# The adjudicator edits the copied resolution file here.
& $py -B -m evaluation.adjudicate_reviews --bundle $bundle --packet $packet --map $map --resolutions $resolutions --adjudicator reviewer-c --output-dir 'data/evaluation/pcm-bench/adjudicated-v1'
```

Review the unresolved cases and group boundaries before freezing. Have independent authors and reviewers prepare the final test and keep it outside model-selection and training inputs. See [PCM-Bench release commands](pcm_bench.md). The Chemistry comparison runs on an eligible reviewed validation release. Embedding and reranker training depend on the frozen benchmark and independently supported labels. End-to-end tutor evaluation should use reviewed claims, citations, correctness and abstention cases.

The dashboard exports development validation only. Preserve the original draft packet and use an independent review process for the frozen final test. The question bank is visible in the product, so bank-derived questions belong in development rather than in the independent test.

## Class 12 Chemistry repair evaluation

Coverage moved from 19 to 273 eligible pages across 10 chapters. The historical silver data contains no Class 12 Chemistry queries. Use a doubly reviewed or adjudicated validation export with independently supported positives for the following comparison.

```powershell
$reviewed = 'data/evaluation/pcm-bench/.../exports/chemistry-review-1/validation.jsonl'
& $py -B -m evaluation.chemistry_comparison --dataset $reviewed --staged-map $map --mode bm25 --output data/corpus-intelligence/chemistry-before-after.json
```

The runner checks the export digest, staged map and corpus fingerprint. It holds the reviewed query set, judgments, ranker and cutoffs constant. A page added by the repair remains part of the gold denominator in both runs. If the approved map cannot retrieve it, the report counts a coverage failure. Remaining categories distinguish empty rankings, misses with eligible gold, partial retrieval and abstention cases. The report includes Recall@1/5/10, MRR@5, nDCG@5, chapter-level eligible pages and workbench latency. Incomplete judgments still make ranking metrics provisional. Inspect judgment coverage before interpreting them.

Definitive accuracy comparison is pending independent human judgments. Source pagination and index membership verify the coverage improvement.

## Cross-encoder profiling

```powershell
$ds = 'data/evaluation/runs/pcm-bench-ablation-20261229-081358/queries.jsonl'
& $py -B -m evaluation.rerank_profile --dataset $ds --output-dir data/corpus-intelligence/profile-next --profile-queries 6 --threads 4 --small --onnx
& $py -B -m evaluation.rerank_profile --dataset $ds --output-dir data/corpus-intelligence/thread-next --profile-queries 6 --thread-study 1 2 4
```

The profile uses six evenly spaced historical development queries, the same candidate ranking for every variant, max sequence length 256, and CPU inference. All requested depths were attainable on the measured sample. The no-rerank nDCG@5 on those six queries was 0.572. P50 and P95 are warm reranking wall time over five queries after each variant's first call. Full retrieval time is reported separately. Results are single-machine exploratory measurements.

| Reranker | Depth | Warm P50 | Warm P95 | nDCG@5 |
| --- | ---: | ---: | ---: | ---: |
| MiniLM PyTorch batch | 5 | 618 ms | 712 ms | 0.667 |
| MiniLM PyTorch batch | 10 | 1,331 ms | 1,627 ms | 0.718 |
| MiniLM PyTorch batch | 20 | 2,701 ms | 2,881 ms | 0.718 |
| MiniLM PyTorch batch | 50 | 7,886 ms | 9,565 ms | 0.711 |
| MiniLM PyTorch individual | 10 | 1,735 ms | 1,999 ms | 0.718 |
| TinyBERT PyTorch batch | 10 | 85 ms | 85 ms | 0.646 |
| MiniLM ONNX FP32 | 10 | 1,029 ms | 1,281 ms | 0.718 |
| MiniLM ONNX dynamic INT8 | 10 | 795 ms | 840 ms | 0.731 |

TinyBERT, MiniLM batch depth 5 and MiniLM INT8 depth 10 were on the measured reranker Pareto frontier. MiniLM INT8 cut warm P50 by about 40% against the matched PyTorch depth-10 batch on this machine. The apparent nDCG change from quantization comes from a six-query sample. Verify it on reviewed data before interpreting it as a quality gain.

At depth 10, median MiniLM PyTorch inference was 1,313 ms versus 15 ms for paired tokenization. The implementation profiles both separately and records candidate preparation and model loading. Pair tokenization remains uncached because inference dominated this run and each pair includes the current question. ONNX graph files were approximately 91 MB and 59 MB for FP32 and INT8. Whole-process RSS was about 615 MiB before loading the rerankers and 804 MiB at the end of profiling. RSS readings are snapshots, including the retrieval process, so they are not per-model peaks.

The local run used Windows, an AMD64 CPU with 12 logical processors, four requested inference threads, PyTorch 2.12.1, Transformers 5.22.2 and ONNX Runtime 1.31.1. Model revisions and dependency versions are recorded in the profile. Optional dependencies remain outside the student runtime. Provision [TinyBERT](https://huggingface.co/cross-encoder/ms-marco-TinyBERT-L2-v2) like the other research checkpoints in the [corpus intelligence guide](corpus_intelligence.md). See [ONNX Runtime dynamic quantization](https://onnxruntime.ai/docs/performance/model-optimizations/quantization.html).

In a separate matched PyTorch depth-10 thread sweep, warm P50 was 2,238 ms at one thread, 1,559 ms at two threads and 1,166 ms at four threads. Warm P95 was 2,547, 1,742 and 1,331 ms, respectively. The rankings produced the same 0.718 nDCG@5 at every setting. Compare thread counts within this sweep. Its host-load conditions can differ from the separate backend profile.

## Adaptive policy

The prototype scores agreement at five, first-ranked agreement, presence of numeric/formula cues, question length, and candidate coverage. The score orders queries for routing. It is a heuristic with no probability interpretation. A chapter-group split uses 12 silver development queries to choose a threshold under a 60% calibration budget. A separate 12-query development fold checks the result. Reranking uses ONNX INT8 at depth 10 when available. Latency is replayed from measured work and excludes the shared base ranking.

| Policy | Reranked | nDCG@5 |
| --- | ---: | ---: |
| Never | 0 / 12 | 0.636 |
| Always | 12 / 12 | 0.775 |
| Adaptive | 7 / 12 | 0.676 |

The adaptive rule saved five reranker calls and preserved part of the ranking gain. Its P95 reranking overhead matched always-rerank in this fold. Treat these as development diagnostics and keep routing experimental.

## Scientific verification and readiness

The verifier separates bounded SymPy arithmetic, deterministic numeric and unit checks, and claim judgments marked human-reviewed or model-assisted. The symbolic path accepts explicit arithmetic and bounded integer powers over named real variables. It handles global sign changes for complete equations, preserves sign and exponent differences in expressions, and abstains on unsupported syntax or domain-sensitive simplification. Unit checks use a small documented SI vocabulary and compare numeric quantities after converting them to the same scale. Claim checks use the existing assessment contract and require cited available evidence for essential claims, with model-assisted-only results abstaining. These checks concern individual claims.

The historical CSV importer now validates status against the status vocabulary and keeps the error category in its own field. Regression tests cover incorrect signs, exponents, import provenance, loopback protections and dual review exports.

The training validator requires an independent frozen-test manifest receipt and two distinct declared reviewers on every positive or hard negative used for training, in addition to chapter and question-family split checks. The training reader opens train and validation only. The independent reviewer keeps the test dataset; its hash is represented by the receipt. Reviewed positives and verified hard negatives are still pending. Fine-tuning remains gated on the signed-off release.

```powershell
& $py -B -m evaluation.train_retriever --model-smoke
& $py -B -m pytest -q tests/test_milestone3.py tests/test_corpus_intelligence.py tests/test_pcm_bench.py
```
