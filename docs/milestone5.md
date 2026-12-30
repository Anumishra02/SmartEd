# Milestone 5 — Domain retrieval learning and tutor evaluation

## What was measured

PCM-Bench silver v1 contains 110 private AI-assisted development questions in 52 families. It retains the 20 earlier items and adds 84 variants from 28 new topic families plus six answerability probes. Physics and Mathematics contribute 30 questions each and Chemistry contributes 50. The chapter- and family-disjoint split has 49 weak-training questions and 61 development evaluation questions across seven chapters each. The evaluation partition contains 53 answerable questions, six with missing information and two out of scope. The two reserved Class 12 Chemistry test chapters stayed outside candidate generation, supervision and evaluation.

The release contains 30 conceptual, 25 numerical, 18 symbolic, 11 multi-concept, nine diagram, eight chemical-structure, eight boundary and one formula question. Related questions reuse concepts, so 110 is a question count. Diagram and molecular prompts describe the depicted features in words. Retrieval here measures text queries over PDF-derived content. It does not measure visual recognition or OCR.

AI-assisted authors checked formulas, units, diagrams, structures and evidence locators against local source pages. The builder verifies PDF fingerprints, physical page mapping and evidence anchors for every accepted locator. Each of the 84 new answerable variants has a direct source and a topical negative checked for the particular question. Exact query and family checks, chapter assignments, and the existing negative-conflict audit guard against duplicate supervision and identical passage text used with conflicting labels. Topically related negatives can still hide alternate derivations. The paper trail retains all original review artifacts. There were no new human judgments.

## Retrieval experiment

The hypotheses were that lexical and dense retrieval would complement one another, that pairwise reranking might improve the top ranks when candidates contain the evidence, and that domain adaptation might improve retrieval over a matched pretrained encoder. All seven arms searched the same 212 eligible pages from the seven development evaluation chapters with matching grade and subject filters. Both dense indexes were rebuilt from pinned checkpoints for the reported comparison. Page IDs are deduplicated. The cross-encoder scored the leading five or ten candidates of MiniLM RRF under the same INT8 checkpoint and a 256-token pair limit. Retrieval metrics use 53 answerable questions. Latency and judged coverage use all 61.

| CPU arm | Recall@5 | Recall@10 | MRR@10 | nDCG@5 | nDCG@10 | P50 / P95 ms | Judged@5 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | .656 | .816 | .509 | .515 | .571 | 3.6 / 6.3 | 69/305 |
| MiniLM | .637 | .784 | .493 | .502 | .552 | 23.3 / 30.7 | 75/305 |
| BGE-small | .639 | .793 | .517 | .533 | .580 | 44.3 / 55.4 | 75/305 |
| BM25 + MiniLM RRF | .694 | .861 | .526 | .542 | **.598** | 27.2 / 37.9 | 79/305 |
| BM25 + BGE-small RRF | .673 | .820 | **.542** | **.551** | .597 | 48.2 / 60.5 | 74/305 |
| MiniLM RRF + INT8 at 5 | .694 | .861 | .474 | .502 | .558 | 316.8 / 346.7 | 79/305 |
| MiniLM RRF + INT8 at 10 | .532 | .861 | .477 | .450 | .557 | 572.1 / 622.1 | 63/305 |

| CPU arm | Chemistry nDCG@5 (25) | Mathematics (14) | Physics (14) | Abstention evidence recall@5 / @10 |
| --- | ---: | ---: | ---: | ---: |
| BM25 | .641 | .511 | .295 | .333 / .733 |
| MiniLM | .697 | .313 | .344 | .533 / .600 |
| BGE-small | .716 | .363 | .376 | .800 / .800 |
| BM25 + MiniLM RRF | .692 | .456 | .362 | .533 / .733 |
| BM25 + BGE-small RRF | .721 | .405 | .393 | .533 / .933 |
| MiniLM RRF + INT8 at 5 | .669 | .347 | .358 | .533 / .733 |
| MiniLM RRF + INT8 at 10 | .674 | .135 | .366 | .533 / .733 |

Abstention evidence recall covers the five queries with a verified page explaining what is missing. The other three have undefined support recall. These figures measure retrieval of supporting material. Correct refusal requires answer generation and was not measured.

**Paired uncertainty.** The 95% percentile intervals resample seven chapter clusters with replacement, preserving correlated variants and using paired per-question deltas. The estimates are exploratory given the cluster count, sparse judgments and shared development data.

| Comparison | Δ nDCG@5 | Chapter bootstrap 95% interval |
| --- | ---: | ---: |
| MiniLM vs. BM25 | −.013 | [−.114, .069] |
| BGE-small vs. BM25 | +.017 | [−.102, .113] |
| MiniLM RRF vs. BM25 | +.027 | [−.042, .096] |
| BGE-small RRF vs. BM25 | +.035 | [−.070, .117] |
| INT8 at 5 vs. MiniLM RRF | −.040 | [−.086, .002] |
| INT8 at 10 vs. MiniLM RRF | −.092 | [−.205, .005] |

BM25 gave the lowest CPU latency and led Mathematics. MiniLM RRF achieved the highest Recall@10 and ran about 21 ms faster at P50 than BGE RRF. The deeper cross-encoder added about 545 ms at P50 relative to its input ranking and reduced recorded nDCG@5. Keep BM25 as the low-latency reference and compare both hybrids on denser labels before changing application defaults.

**Memory and setup.** Each dense index held 1,148,928 bytes of passage vectors (1.10 MiB). Windows process RSS was 220–223 MiB across BM25 setup, 741 MiB after MiniLM initialization, 836 MiB after BGE initialization and 883 MiB at the end of the shared-process run with the ONNX session and reference scorer loaded. These stage snapshots include runtime allocations and retained models. Initializing BM25 took 0.14 s. MiniLM and BGE-small took 59.8 s and 80.9 s respectively, including index encoding. Query latency excluded setup and is descriptive for this four-thread Windows CPU run.

## Reranker and evidence audit

Among 25 answerable Chemistry queries, the base RRF candidate prefix contained no known relevant page for two at depth five and zero at depth ten. Reranking at depth five reduced nDCG@5 on ten Chemistry queries and improved it on seven. At depth ten it reduced nDCG@5 on eleven and improved it on ten. The deeper arm moved the labeled aniline structure from rank 1 to 10 and the labeled o-nitrophenol figure from rank 1 to 8. Physics had more candidate omissions, with eight at depth five and six at depth ten. Reordering the same five items cannot improve their Recall@5.

Across arms the union contained 979 distinct query–page pairs. There were 55 direct, 20 partial, 52 irrelevant, seven abstention-supporting and 845 unjudged pairs. The score run gives unjudged pages no gain while preserving their unknown status. The follow-up source spot audit covered ten query–page pairs and kept provisional judgments in a separate receipt. One hydrogen-bonding alternative explains an intermolecular example and lacks the requested intramolecular distinction. An aniline nitration page mentions protonation to anilinium and provides partial support, and a nomenclature page explicitly identifies the neutral structure. A geometric progression page derives consecutive-term multiplication and gives a partial route to the ratio. Alternative Physics pages explicitly give the Ohm's law and resistivity equations. Two pages stayed unjudged because their partial relevance or mathematical transcription was unclear. These cases show both ranking mistakes and incomplete labels. Whole-page truncation, PDF text corruption, and the gap between general search relevance and textbook scientific evidence are plausible factors. This run did not isolate their effects or measure an FP32 control.

## Weak-supervision pilot

The training manifest contains 49 source-checked query–positive–hard-negative triplets compared with seven previously, representing 14 new families alongside earlier training items. Training authorization required at least 36 supported training questions, 12 new families, six training chapters and all three subjects. The pilot constrained batches to two examples per question family per epoch. It performed 18 actual CPU optimizer steps on MiniLM. Development evidence was used to score checkpoints and stayed outside the training batches. The independent gold-release gate was unchanged.

AdamW used a learning rate of 1e-5, batch size four, length 128, seed 351 and contrastive temperature .05. The pretrained development loss was .51084 across 64 validation triplets. Epoch 1 took 27.3 s, gave training loss .74704 and validation loss .50493, and was selected. Epoch 2 took 30.1 s, gave training loss .39235 and validation loss .51604. Both checkpoints are private. The selected checkpoint is approximately 87.3 MiB.

| Matched 128-token MiniLM | Recall@5 | Recall@10 | MRR@10 | nDCG@5 | nDCG@10 | P50 / P95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Pretrained | .627 | .793 | .459 | .461 | .518 | 23.4 / 29.1 |
| Weakly supervised | .589 | .793 | .444 | .437 | .506 | 21.3 / 27.4 |

The selected checkpoint reduced nDCG@5 by .024, with a chapter-bootstrap interval of [−.055, .003]. Lower triplet validation loss did not translate into better full-corpus ranking. The single-seed result does not justify replacing pretrained MiniLM. This comparison re-encoded passages for both arms with the same preprocessing. The seven-arm table uses the established retrieval adapter and is a separate comparison.

## Tutor evaluation

This environment had no configured generation provider. Eight offline requests exercised the actual tutor orchestration with a staged BM25 adapter. All returned `generation_unavailable`, with zero provider calls. One of the three answerable probes retrieved known answer evidence in the four displayed results. The missing-rate question retrieved two abstention-support pages, and the real-time probes had no known supporting evidence. Offline processing took 6.4 ms at P50 and 7.8 ms at P95 over seven requests after the first. There are no generated-answer scores for factual or numerical correctness, faithfulness, citation support, completeness, abstention or provider latency.

Explicit verifier fixtures detected a wrong sign and incompatible units, flagged malformed algebra as inconclusive, distinguished neutral aniline from protonated anilinium and matched equivalent SMILES serializations. An authored unsupported structure claim produced abstention despite including a context citation, and a citation absent from context was counted. Canonical SMILES checks require optional RDKit and cover structured molecular identity only. Claim support fixtures have predeclared support judgments. They do not show that the tutor inferred support automatically.

## Methods and reproduction

BM25 ranks lexical matches using term rarity with saturation and document length normalization. Dense retrieval ranks normalized embeddings by cosine similarity. RRF adds `1/(60 + rank)` per available input rank within each top-30 list. Recall counts recovered direct and partial pages over the known relevant pages. MRR averages the reciprocal rank of the first relevant result within ten. nDCG discounts a page's gain by `log2(rank + 1)` and divides by the ideal discounted gain. Direct and partial judgments have gains 2 and 1. For each triplet the contrastive optimizer computes query similarity to the matched positive and to its verified hard negative, divides both cosine logits by temperature, and applies cross-entropy with the positive as the target.

Run from the repository root with the private inputs in place. The initial release build uses the existing review packet and export receipt. Paths suffixed with `next` must be new. Keep source PDFs, exact labels, private reports and model checkpoints local. The recorded environment used PyTorch 2.12.1, Sentence Transformers 6.3.0, Transformers 5.22.2, ONNX Runtime 1.31.1, NumPy 2.5.4, rank-bm25 0.2.2 and RDKit 2026.9.2 for the optional structure check.

```powershell
$env:PYTHONPATH = 'src'
$py = '.\venv\Scripts\python.exe'
$bench = 'data/evaluation/pcm-bench'
$research = 'data/corpus-intelligence'
$map = "$research/audit-v4/staged-map.json"
$onnx = "$research/m3-rerank-profile/minilm-int8.onnx"
$dataset = "$bench/m5-silver-v1/silver.jsonl"
$packet = "$bench/m4-chemistry-validation/review-packet.jsonl"
$archive = Get-ChildItem "$bench/m4-chemistry-validation" -Recurse -Filter manifest.json |
  Where-Object { $_.Directory.Name -eq 'chemistry-first-ai-assisted-v1' } | Select-Object -First 1
& $py -B -m evaluation.silver_development --specs "$bench/m5-silver-specs-v1-verified.jsonl" --packet $packet --map $map --archive $archive.FullName --output-dir "$bench/m5-silver-next"
& $py -B -m evaluation.m5_retrieval --dataset $dataset --map $map --onnx $onnx --output "$research/m5-pretrained-next.json"
& $py -B -m evaluation.m5_pool --dataset $dataset --retrieval "$research/m5-pretrained-next.json" --output "$research/m5-pool-next.json"
& $py -B -m evaluation.weak_training --dataset $dataset --map $map --output-dir "$bench/m5-weak-triplets-next"
& $py -B -m evaluation.weak_pilot --dataset $dataset --map $map --output-dir "$bench/m5-weak-minilm-next" --execute-weak-pilot
& $py -B -m evaluation.m5_offline_tutor --dataset $dataset --map $map --output "$research/m5-offline-tutor-next.json"
```

The recorded run uses MiniLM revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`, BGE-small revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a` and the ONNX graph SHA-256 `676e0e3b7f8d882a96b42709ae4d363d14f45ebbec2a458b57863c175d8339ae`. Its text scorer reference is MS MARCO MiniLM revision `233902d25c440f23af6f7d6e94d2946bac0bee0a`. Local artifacts include `m5-pretrained-v2-pinned.json` with per-question results, `m5-pool-v3-pinned.json` and `m5-pool-spot-audit-v3-pinned.json`, `m5-weak-minilm-v1/report.json`, and `m5-offline-tutor-v2.json`. The data manifest records exact spec, corpus, map and original review hashes.

## Interview questions and next experiment

- How do you tell candidate recall failures from reranker failures? Show the evidence ceiling by candidate depth and inspect paired rank movement within the same pool.
- Why report a chapter-cluster interval? Variants share a topic and pages, so a question-level bootstrap can overstate precision.
- Why would validation contrastive loss decrease while nDCG worsens? The sampled negative task and ranking against a full chapter pool are different objectives. Discuss false negatives and checkpoint selection.
- How would you measure the effect of quantization? Compare FP32 and INT8 with the same passage windows, candidate lists and hardware, then inspect score-order changes and tail latency.
- How do you evaluate tutor abstention separately from evidence retrieval? Score supporting-page recall first. Score the final response against known answerability, the missing input and claim-level cited evidence.

Next, review a blinded, balanced slice of pooled development pages and freeze a second silver judgment release. Compare BM25 and the two hybrids on those revised judgments. For queries where candidate recall is already adequate, control the passage windows and compare FP32 and INT8 at five and ten candidates. Use the result to decide whether reranking earns its latency before spending additional training time. Keep the reserved test chapters sealed. When an authorized provider is available, run a paired tutor evaluation with a fixed prompt and retrieval configuration and record correctness and citation judgments per answer.
