# Milestone 6 — Evaluation reliability and fine-tuning failure analysis

## Blinded relevance review

The original 110-question release, checkpoints, and prior experiment reports were preserved. This milestone added a separate AI-assisted review bundle. Its predeclared cohort used 12 distinct question families, two per subject and grade group. It included one easy and eleven medium questions, which are the only difficulty levels available in the development split. The 12 questions cover all seven development chapters. Eleven are answerable, and the missing-rate-constant question is evaluated separately for abstention support.

The packet deduplicates physical pages across BM25, BM25 + MiniLM RRF and BM25 + BGE-small RRF. It includes all 78 distinct top-five query–page pairs. Six queries, one from each grade–subject group, extend to the full top-ten union and bring the total to 114 pairs. The evidence assessment packet randomizes candidate order and exposes question text, an opaque candidate ID and the local textbook locator. It omits model names, rank positions, prior judgments and suggested answers. Provenance and the predeclared selection stay in a separate manifest. These are single AI-assisted judgments. Prior work on some sources was already available to the assistant, so the review does not establish independent agreement or statistical blinding.

Source answers and relevance were checked against local textbook pages. The audit used physical PDF and printed page locators, extracted page text and rendered-page inspection for key diagrams, resonance structures and worked equations. The revised labels include 31 direct, 28 partial, 46 irrelevant, four abstention-supporting and five unresolved pairs. Two of the unresolved pairs are in the top-five union. The review added 46 previously unjudged direct or partial pairs and downgraded one previous direct page to partial. The kinetic example treats the formula `t½ = ln(2)/k` as evidence of the missing rate constant. It leaves the numerical answer undetermined without that input.

## Reproduced retrieval and label sensitivity

All three systems reproduced all 61 top-ten rankings with pinned MiniLM and BGE-small encoders, a fresh encode of the same passage chunks, the same 212 eligible development pages, grade and subject filters, and equal-weight RRF with rank constant 60 and depth 30. The full-cohort original-label run still scored .515, .542 and .551 nDCG@5 in system order. Median CPU latency on those 61 requests was 3.4, 25.6 and 45.6 ms. The table below uses the 11 answerable questions in the selected subset for quality and all 12 for latency and coverage. P95 is descriptive at this sample size.

| System | Labels | Recall@5 | Recall@10 | MRR@10 | nDCG@5 | P50 / P95 ms | Judged@5 | Judged@10 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | Original | .515 | .803 | .349 | .356 | 3.6 / 7.8 | 15/60 | 22/120 |
| BM25 | Reviewed | .674 | .877 | .871 | .723 | 3.6 / 7.8 | 59/60 | 93/120 |
| MiniLM hybrid | Original | .606 | .818 | .434 | .454 | 26.4 / 43.0 | 15/60 | 21/120 |
| MiniLM hybrid | Reviewed | .708 | .946 | .886 | .741 | 26.4 / 43.0 | 59/60 | 94/120 |
| BGE-small hybrid | Original | .606 | .727 | .443 | .468 | 48.1 / 73.2 | 15/60 | 21/120 |
| BGE-small hybrid | Reviewed | .751 | .930 | .894 | .802 | 48.1 / 73.2 | 59/60 | 94/120 |

All three fell from 75.0% to 1.7% unjudged at five. At ten, BM25 fell from 81.7% to 22.5%, and both hybrids fell from 82.5% to 21.7%. The rankings are identical in the before-and-after comparison, so the changes measure sensitivity to the judgments. Adding an alternative relevant page can raise nDCG or MRR by fixing its apparent gain while lowering Recall if the page is outside the cutoff and expands its denominator. For example, BM25 Mathematics Recall@5 fell from .750 to .596 while its nDCG@5 increased from .472 to .715.

| Subject | System | Recall@5 | Recall@10 | MRR@10 | nDCG@5 |
| --- | --- | ---: | ---: | ---: | ---: |
| Chemistry (3) | BM25 | .778 | .833 | .750 | .715 |
| Chemistry (3) | MiniLM hybrid | .778 | 1.000 | .750 | .752 |
| Chemistry (3) | BGE-small hybrid | .889 | 1.000 | .778 | .831 |
| Mathematics (4) | BM25 | .596 | .944 | .833 | .715 |
| Mathematics (4) | MiniLM hybrid | .696 | .944 | .875 | .764 |
| Mathematics (4) | BGE-small hybrid | .682 | .950 | .875 | .759 |
| Physics (4) | BM25 | .675 | .842 | 1.000 | .738 |
| Physics (4) | MiniLM hybrid | .667 | .908 | 1.000 | .709 |
| Physics (4) | BGE-small hybrid | .717 | .858 | 1.000 | .825 |

The paired percentile intervals use 2,000 resamples of the six chapters with answerable questions. A sampled chapter carries all its selected questions. The statistic is the pooled mean paired difference over questions in the resample. These intervals are conditional on the selected cohort and labels, and do not account for model-pool bias or reviewer uncertainty.

| Reviewed difference | Δ Recall@5 [95%] | Δ Recall@10 [95%] | Δ MRR@10 [95%] | Δ nDCG@5 [95%] |
| --- | --- | --- | --- | --- |
| MiniLM hybrid vs. BM25 | +.033 [−.008, .106] | +.070 [−.007, .145] | +.015 [.000, .045] | +.017 [−.020, .049] |
| BGE-small hybrid vs. BM25 | +.077 [.031, .119] | +.054 [−.007, .123] | +.023 [.000, .053] | +.079 [.027, .131] |
| BGE-small hybrid vs. MiniLM hybrid | +.043 [−.036, .110] | −.016 [−.055, .006] | +.008 [.000, .023] | +.061 [.010, .109] |

As a rank-level diagnostic, removing unjudged results from the saved top ten before scoring changes BM25's nDCG@5 from .723 to .737 and leaves both hybrids' rounded scores unchanged. A second diagnostic treats any remaining unknown page in the three-arm top-ten union as potentially relevant. Let `p` be known positives in the prefix, `P` all known positives, `Uin` unknown pages in the prefix and `Uout` unknown pages outside it but in the union. Then Recall is between `p/(P+Uout)` and `(p+Uin)/(P+Uin)` under that restricted universe. The macro-average envelopes were [.458, .679], [.465, .708] and [.496, .751] at five, and [.764, .915], [.817, .957] and [.796, .944] at ten. Unknown pages outside the union are excluded from this exercise. MRR discounts by the first positive rank, and nDCG normalizes log-discounted gains of 2 for direct and 1 for partial evidence by the ideal order of known judgments. Each system's abstention-evidence recall is available in the private report with a denominator of one. The evaluated model set helped create the review pool, so a new arm may retrieve good pages that this study never judged.

## Why the MiniLM pilot underperformed

This audit loaded the frozen pretrained and two adapted checkpoints in evaluation mode and performed zero optimizer updates. The 49 triplets reused just 15 distinct training pages across positive and negative slots. There were 14 distinct negative pages. Reconstruction of the original seeded schedule gave 35 examples in each epoch and 44 distinct triplets seen across both epochs. The 49 training questions have 21 families across seven chapters. The 61 evaluation questions have 31 families across seven different chapters. There are eight structure and eight boundary prompts in evaluation and none in training. Training and evaluation share no physical label pages, and exact duplicate and within-family conflicts had already passed the earlier guard.

For normalized embeddings, let `m = cos(q,p) - cos(q,n)`. The two-way contrastive loss is `log(1 + exp(-m/T))` for temperature `T=.05`. This objective rewards pair separation and cannot account for all competing passages. The figures below use the original full-page inputs and 128-token limit, with all rows re-encoded in evaluation mode. They are separate from the online training-loss trajectory.

| Checkpoint | Train mean cosine positive / negative | Train median margin | Train nonpositive margins | Development pair loss | Retrieval nDCG@5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Pretrained | .440 / .312 | .130 | 14/49 | .51084 | .461 |
| Epoch 1 | .456 / .290 | .175 | 6/49 | .50493 | .437 |
| Epoch 2 | .470 / .287 | .185 | 3/49 | .51604 | .431 |

Train margin 10th–90th percentiles moved from [−.088, .396] to [−.074, .356] and [.051, .332]. Development median margins moved in the other direction, .146 to .140 to .133. Optimization loss recorded during the original updates fell from .747 to .392. Epoch 1 was selected by development triplet loss. Epoch 2 had lower retrieval nDCG@5, Recall@10 of .774 versus .793 pretrained, and MRR@10 of .433 versus .459 pretrained. From pretrained to epoch 2, nDCG@5 moved from .628 to .582 in Chemistry, .349 to .300 in Physics, and .274 to .293 in Mathematics. The paired nDCG@5 changes were −.024 [−.055, .003] and −.030 [−.066, .003] for epochs 1 and 2. The audit used the original sparse relevance labels for checkpoint comparisons, since those rankings did not contribute to the three-arm review pool.

**A specific label failure.** A targeted source audit found three training triplets that assign the same Chapter 2 Physics page (printed p. 15) as irrelevant. Equation 2.2 explicitly gives signed acceleration as the velocity change divided by elapsed time. Rearranging it answers the other two uniform-acceleration questions. These are definite page-level false negatives in one family. Two other spot checks found partial support, one remained unresolved, and one was a defensible negative. The targeted seven-item check cannot estimate the prevalence across the entire dataset.

**A specific preprocessing failure.** Every one of the 15 training and 28 validation triplet pages exceeded the 128-token cap. Direct inspection of the actual token prefixes found three labeled positives whose evidence was beyond the retained text, including the uniform-acceleration relation, the matrix transpose rule and the mole-fraction definition. This means correct page labels can still supervise the wrong span. The false-negative page's own acceleration equation was also beyond its retained prefix. Full-page training input and chunk-level retrieval add another mismatch. None of these findings isolates how much each issue contributed to the regression.

Keep further optimization paused. First audit all remaining training negatives, relabel alternative evidence, and construct passage windows around checked locators. Freeze the reviewed passage-level triplets and a separate, denser development evaluation cohort. Verify that the target equation or diagram reference survives tokenization. Use the pretrained systems to measure the new baseline, and check whether checkpoint selection by retrieval agrees with pair loss before drawing conclusions about domain tuning.

## Live tutor benchmark readiness

The new harness fixes 12 text cases covering missing information, unsupported current information, false premises, charge and structure, signs, units and a symbolic domain. An offline run followed the actual RAG orchestration with a scoped, staged BM25 retriever. All 12 returned `generation_unavailable`. Of the seven answerable cases, four had known answer evidence in the returned context under the original silver labels. The missing-rate-constant probe retrieved two known abstention-support pages. P50/P95 for the 11 requests after the first were 6.9/9.7 ms. The older offline results and verifier fixtures are preserved. No generation provider credentials were configured. Scientific and numerical answer correctness, claim faithfulness, citation precision, completeness, abstention decisions and provider latency therefore remain unmeasured.

The live mode requires explicit authorization with `--allow-provider` and a configured text provider. It sends the selected question and retrieval context to that provider. The capture records model identity, case list, retrieval provenance, code fingerprints, context, response, citations and elapsed time. For scoring, each scorable response needs one combined outcome record with two independent reviewer IDs, the declared answerability, observed answer status, factual correctness, optional numerical correctness, expected essential claim IDs, available evidence IDs and claim-level support and citation links. Provider and citation failures remain in the run ledger and are excluded from answer-quality denominators. The offline artifact cannot be submitted to the live scorer. The existing gold-release validator was not changed.

## Reproduction

Run from the repository root with the private sources, snapshots and staged map in place. The private cohort plan and completed decisions are part of the local bundle. The regeneration command writes a separate blinded packet for a new review. Keep the textbook evidence, labels and generated responses local.

```powershell
$env:PYTHONPATH = 'src'
$py = '.\venv\Scripts\python.exe'
$bench = 'data/evaluation/pcm-bench'
$research = 'data/corpus-intelligence'
$dataset = "$bench/m5-silver-v1/silver.jsonl"
$map = "$research/audit-v4/staged-map.json"
$old = "$research/m5-pretrained-v2-pinned.json"
$rerun = "$research/m6-pretrained-next.json"
$bundle = "$bench/m6-blind-review-v1"
& $py -B -m evaluation.m5_retrieval --pretrained-hybrids-only --dataset $dataset --map $map --output $rerun
& $py -B -m evaluation.m6_review packet --dataset $dataset --map $map --rankings $old --plan "$bench/m6-review-plan-v1.json" --bundle "$bench/m6-blind-review-next"
& $py -B -m evaluation.m6_review score --dataset $dataset --map $map --rankings $old --fresh $rerun --bundle $bundle --score-name results-next.json
& $py -B -m evaluation.m6_training_audit --dataset $dataset --map $map --pilot "$bench/m5-weak-minilm-v1" --output "$bench/m6-training-audit-next.json"
& $py -B -m evaluation.m6_tutor --dataset $dataset --map $map --output "$bench/m6-offline-tutor-next.json"
# Authorized text-provider capture, then scoring after independent review
& $py -B -m evaluation.m6_tutor --dataset $dataset --map $map --allow-provider --output "$bench/m6-live-tutor-v1.json"
& $py -B -m evaluation.m6_tutor --dataset $dataset --map $map --capture "$bench/m6-live-tutor-v1.json" --reviews "$bench/m6-live-reviews-v1.jsonl" --output "$bench/m6-live-scores-v1.json"
```

The recorded scores are in `m6-blind-review-v1/results-v2.json`. Private receipts include `m6-pretrained-v1.json`, `m6-training-audit-v1.json`, `m6-training-negative-spot-audit-v1.json` and `m6-offline-tutor-v1.json`.

## Interview cross-questions

- If rankings are unchanged, why did MRR move more than Recall? Describe what happens when a newly judged relevant page was already at rank one. Follow up with an example where an outside-cutoff positive lowers Recall.
- Does the hybrid's positive chapter-bootstrap interval establish generalization? Explain the conditional cohort, limited independent clusters, the pooling bias and the absence of inter-reviewer agreement.
- How would you catch a false negative beyond duplicate matching? Audit alternative derivations and equivalent formulas on the physical pages. Compare that with semantic-margin triage and explain which one establishes relevance.
- How would you catch label–input mismatch? Compare the human-readable locator to the exact retained tokens and score evidence-centered windows against head truncation before changing the loss.
- What would make a valid end-to-end tutor launch result? Separate candidate evidence recall, successful generation, abstention behavior, numerical correctness and claim-level citation support. Explain how provider errors affect the denominator.
