# Milestone 4 · AI-assisted PCM-Bench development report

## Scope and method

The original eight-question AI-assisted archive is preserved byte-for-byte. The separate silver release contains 20 questions across the six class/subject strata. It includes the eight focused Chemistry questions and 12 additional authored questions. Seven questions in seven chapters provide candidate weak-training examples. Thirteen questions in seven other chapters form the development evaluation partition. Chapter and question-family validation also checks the pages used for evidence and hard negatives. The d- and f-Block Elements and Coordination Compounds reserves are excluded from both partitions and from the measured rankers' search scope.

Each page judgment has a local source hash, printed and physical page number, locator, and AI-assisted rationale. Source PDFs were verified against the registered hashes and inspected at the page level. The focused corrections include the order-of-reaction rule on printed page 68, the aniline and anilinium resonance argument on printed page 269, the natural-log slope sign in first-order kinetics, and inverse-time units for the rate constant. The placeholder answer was replaced. The underdetermined half-life item now has separate abstention-supporting evidence. The live pharmacy question has no textbook answer or artificial hard negative.

The initial judgments were expanded using the union of the top five returned pages across the six measured arms. The pooled release keeps uncertain exercise pages unjudged and preserves the same questions and answerability. The final report re-scores the original rankings. Timing is carried over from the actual ranking run. Private release manifests keep source, archive, corpus and label hashes. All labels in the silver release are AI-assisted.

## Controlled comparison

**Hypothesis.** Adding verified Chemical Kinetics pages makes previously unavailable answer and abstention evidence retrievable. Amines gives a partial reference because the approved map already covers much of that chapter.

The same eight questions, gold denominator, BM25 implementation, result limits and selected chapters were used for both maps. Kinetics coverage went from 0 to 27 pages and Amines from 19 to 21. BM25 recomputes document statistics from the eligible pages in each arm. The staged ranker comparison uses the same 48-page scope. Dense systems use the same chunk representation with MiniLM or BGE-small embeddings. Hybrid uses equal-weight reciprocal rank fusion, with 30 candidates per branch and ten reported results. INT8 reorders the hybrid top five using the existing cross-encoder and a 256-token pair cap.

| Arm | Recall@5 | MRR | nDCG@5 | Judged top-five slots | Warm P50 | Warm P95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Approved BM25 | 0.202 | 0.333 | 0.294 | 40/40 | 0.9 ms | 2.0 ms |
| Staged BM25 | 0.609 | 0.867 | 0.678 | 32/40 | 1.5 ms | 2.2 ms |
| Staged MiniLM | 0.629 | 0.889 | 0.701 | 35/40 | 32.5 ms | 35.6 ms |
| Staged BGE-small | 0.643 | 0.833 | 0.777 | 35/40 | 65.6 ms | 106.0 ms |
| Staged hybrid RRF | 0.643 | 0.806 | 0.678 | 33/40 | 28.1 ms | 38.1 ms |
| Staged hybrid + ONNX INT8 | 0.643 | 0.833 | 0.675 | 33/40 | 341.1 ms | 371.0 ms |

Quality metrics in this table macro-average the six answerable questions. The two abstention questions are reported separately. Judged slots count all eight questions. Warm P50 and P95 use seven sequential observations after the first request on the local CPU. Cold-start and setup times are in the JSON and have only one observation per arm. Reused MiniLM vectors and freshly encoded BGE vectors make cold-index timings unsuitable for direct speed comparisons.

The BM25 intervention increased questions with at least one eligible answer-evidence page from 2/6 to 6/6 and the number of eligible judged answer pages across query rows from 13/33 to 33/33. BGE-small had the highest nDCG@5 in this run. MiniLM had the highest MRR. ONNX INT8 did not improve hybrid nDCG@5 and added substantial latency at this depth. Recall@5 is invariant to reordering an unchanged top-five set.

## Query-level analysis

| Question suffix | Approved BM25 Recall@5 | Staged BM25 Recall@5 | BGE-small Recall@5 | Diagnosis |
| --- | ---: | ---: | ---: | --- |
| 3-A | 0.000 | 0.667 | 0.667 | The approved map had no eligible Kinetics answer evidence. |
| 3-B | 0.000 | 0.800 | 0.600 | The staged map restores evidence for the concentration-exponent correction. |
| 9-A | 0.500 | 0.667 | 0.667 | Relevant Amines pages already existed in the approved map. |
| 9-B | 0.714 | 0.571 | 0.571 | The larger staged scope changed competition for top-five slots and this query regressed under BM25. |
| 3-D | 0.000 | 0.750 | 0.750 | The retrieved evidence is about the text-described task. These systems did not process the diagram pixels. |
| 3-M | 0.000 | 0.200 | 0.600 | BM25 recovered some evidence. Dense search found more pages supporting the two-part half-life calculation. |
| 3-U | — | — | — | Abstention-support Recall@5 was 0/3, 2/3 and 3/3, respectively. |
| 3-X | — | — | — | All rankers returned pages for a live pharmacy-hours request. This is a missing scope-gate signal, not a measured tutor answer. |

The private report contains complete per-question rankings, top-five labels, failure categories, latency and chapter summaries. Abstention-support retrieval is distinct from answerable-query recall. No tutor generation or human answer adjudication was run, so false-abstention and incorrect-answer rates are unavailable.

The silver labels are sparse outside the evaluated pool and still leave marginal pages unjudged. Pooling makes comparisons more interpretable, but may favor the systems that contributed candidates. The six answerable rows include two paraphrase pairs. The results are descriptive and do not establish statistical superiority or readiness to change the student application's retrieval policy.

## Reproduction

Run on the local authorized corpus and existing model snapshots. Use new output paths. Keep the original archive and both silver versions.

```powershell
$env:PYTHONPATH = 'src'
$py = '.\venv\Scripts\python.exe'
$bench = 'data/evaluation/pcm-bench'
$packet = "$bench/m4-chemistry-validation/review-packet.jsonl"
$plan = "$bench/corpus-v5-development/milestone-4-provisional-split.json"
$map = 'data/corpus-intelligence/audit-v4/staged-map.json'
$onnx = 'data/corpus-intelligence/m3-rerank-profile/minilm-int8.onnx'
$archive = Get-ChildItem "$bench/m4-chemistry-validation" -Recurse -Filter manifest.json |
  Where-Object { $_.Directory.Name -eq 'chemistry-first-ai-assisted-v1' } | Select-Object -First 1
& $py -B -m evaluation.silver_development --specs "$bench/m4-silver-specs-v1.jsonl" --packet $packet --map $map --archive $archive.FullName --output-dir "$bench/m4-silver-next"
& $py -B -m evaluation.silver_retrieval --dataset "$bench/m4-silver-v1/silver.jsonl" --plan $plan --staged-map $map --onnx $onnx --output data/corpus-intelligence/m4-silver-retrieval-next.json
& $py -B -m evaluation.silver_development --specs "$bench/m4-silver-specs-v2-pooled.jsonl" --packet $packet --map $map --archive $archive.FullName --output-dir "$bench/m4-silver-pooled-next"
& $py -B -m evaluation.silver_retrieval --dataset "$bench/m4-silver-v2-pooled/silver.jsonl" --plan $plan --staged-map $map --onnx $onnx --prior-dataset "$bench/m4-silver-v1/silver.jsonl" --prior-report data/corpus-intelligence/m4-silver-retrieval-v1.json --output data/corpus-intelligence/m4-silver-rescore-next.json
& $py -B -m evaluation.weak_training --dataset "$bench/m4-silver-v2-pooled/silver.jsonl" --map $map --output-dir "$bench/m4-weak-training-next" --smoke-model minilm
```

## Weak-supervision decision

Prepared seven versioned triplets from seven chapter-disjoint weak-training questions. The preflight verifies source hashes and checks for duplicate positive/negative evidence. The MiniLM CPU smoke test executes a weakly supervised forward pass without parameter updates. The separate preprocessing tool cannot publish a gold release or invoke the gold trainer. Seven triplets are enough for a workflow check. They are too few for a useful model-quality claim.

The next experiment should compare the unmodified MiniLM and BGE-small checkpoints on a larger chapter-disjoint silver development pool, including unfamiliar query families and explicit scope handling. Then add a small preregistered weak-training ablation with enough verified negatives and evaluate against an unchanged development reference. Reserve the independent test chapters for genuinely independent item authoring and evaluation.

## Interview follow-ups

- **How did you separate corpus coverage from ranker quality?** Keep one relevance denominator and hold ranking configuration fixed. Report whether relevant pages were available before interpreting changes in top-k metrics.
- **What does pooled silver evaluation miss?** Its precision and nDCG depend on which pages were judged. Pool several systems, publish judgment coverage, preserve uncertain labels and avoid drawing population-level conclusions from a tiny paraphrase-heavy set.
- **Why can an INT8 reranker lose on this sample after earlier gains?** The candidate set and query types are different. Reordering a fixed top five cannot improve Recall@5. It changes ordering quality and latency, so judge those on matched queries.
- **Why is abstention evidence separate?** A formula can explain which input is missing without supplying an answer. Mixing such pages into answer relevance would inflate the wrong metric.
