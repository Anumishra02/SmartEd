# Milestone 7 — Training data repair and evidence-aware fine-tuning

## Audit of the 49 training triplets

I reviewed all 49 original triplets against the mapped local textbook pages. The versioned AI-assisted release retains the original triplet, original question and family, revised judgments and replacement page where applicable. Each decision includes the source PDF checksum, physical and printed page numbers, a rationale, and character offsets into fingerprinted extracted text. The original release, earlier reports and checkpoints were preserved. The seven weak-training chapters and seven evaluation chapters remain disjoint. The reserved independent test chapters did not enter indexing, scoring, or supervision.

| Assessment of the original negative | Count | Disposition |
| --- | ---: | --- |
| Verified irrelevant | 35 | Kept as the negative |
| Direct answer evidence | 3 | Replaced |
| Partial or contextual support | 9 | Replaced |
| Uncertain judgment | 2 | Replaced and retained as uncertain in the audit |

The three definite false negatives share one page. The printed equation for acceleration as signed velocity change over time solves the braking question and can be rearranged for both final-velocity questions. That page was replaced with the chapter introduction, which discusses rectilinear motion without the required equation. Other repairs excluded the matrix-order background page from transpose negatives and an electrochemical table with an incidental temperature that could supply a numerical shortcut. Four instantaneous-velocity examples moved from the page illustrating the derivative to the page that explicitly identifies the position–time tangent slope. A legacy mass question was normalized to use `g/mol`.

The audit checked 20 distinct source pages with 20 distinct text fingerprints, and found 14 distinct corrected positive/negative page pairs. Seven legacy items use the same concept as newer questions, bringing the family count from 21 to 14 after merging. The corrected queries have zero exact normalized overlap and zero declared family overlap with development evaluation. All 49 records have an eligible direct positive and a verified irrelevant negative. Page reuse means 49 rows provide relatively few independent evidence contrasts. The experiment samples at most two questions per merged family per epoch.

## Where the evidence disappeared

The original positive pages had a median of 655 tokens, 90th percentile of 849 and range of 478–953. The old negatives had a median of 631, 90th percentile of 849 and range of 351–953. Counts include special tokens and are weighted by the 49 original triplets. MiniLM and BGE-small produced the same counts for these pages. Actual encoder limits were 256 tokens for the MiniLM checkpoint and 512 for BGE-small.

| Preprocessing | MiniLM train spans retained | BGE train spans retained | MiniLM development spans retained | BGE development spans retained |
| --- | ---: | ---: | ---: | ---: |
| 128-token head | 17/49 | 17/49 | 3/11 | 3/11 |
| Overlapping 128-token fixed windows | 49/49 | 49/49 | 11/11 | 11/11 |
| Sentence-boundary windows | 49/49 | 49/49 | 11/11 | 11/11 |
| Equation-aware windows | 49/49 | 49/49 | 11/11 | 11/11 |
| Native longer head | 21/49 | 45/49 | 4/11 | 10/11 |
| Training-only evidence-centered window | 49/49 | 49/49 | — | — |

Head truncation lost the checked span in **32 of 49 training triplets (65.3%)** and **8 of 11 selected development cases (72.7%)**. The development retention audit uses one checked text span per answerable question from the Milestone 6 cohort. It measures whether any indexed passage contains that exact span after retokenization. It does not measure whether a model ranks that passage first or understands a rendered figure. For a diagram the retained item is its verified textual caption or explanation. The ranking evaluation retains the original 61 development queries and their frozen silver relevance judgments.

Fixed windows use 24 tokens of overlap. Sentence mode prefers punctuation boundaries after half the content budget, and equation mode also adjusts boundaries around short display-like expressions detected from symbols and line structure. Overlength expressions can still split. Each passage is an exact substring of the available extraction, including its equations, symbols and units. This preserves source offsets and avoids silently rewriting OCR, and the rendered originals remain available for review. During boundary QA, retokenization of a small number of windows added one token after a split inside a word. The final frozen-encoder rerun enforces the token cap at encoding time, as the training evaluation already did. The first ablation reports are retained.

## Evaluation design

The five inference configurations use the same 212 development pages and no checked evidence spans. For normalized embeddings, cosine similarity reduces to a dot product. Page scoring uses the maximum cosine across that page's chunks, then sorts eligible pages within the same class and subject. More windows can improve recall and also give long pages more chances to receive a high score. Recall counts recovered known direct and partial pages. MRR uses the reciprocal of the first relevant rank in the top ten. nDCG@5 weights gains of 2 and 1 by inverse log rank and normalizes by the ideal ordering of known labels. Paired 95% percentile intervals resample the seven answerable chapter clusters. They describe this development sample, with sparse and AI-assisted relevance labels.

Passage spans centered on labeled evidence are built only for training. The activity that produces the inference index accepts source text and chunk settings. Development answer-bearing spans are checked in a separate diagnostic after segmentation, with no access to gold answers or page relevance in the passage construction algorithm. Experiments use CPU, local pinned checkpoints and the original weak-supervision split.

### Frozen encoder results

| Encoder and passage mode | Recall@5 | Recall@10 | MRR@10 | nDCG@5 | Query P50 / P95 ms | Passages | Float32 index MiB | Process RSS MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| MiniLM head 128 | .455 | .657 | .417 | .376 | 40.0 / 51.1 | 212 | .31 | 187 |
| MiniLM fixed | .639 | .799 | .496 | .493 | 37.0 / 73.3 | 1,140 | 1.67 | 190 |
| MiniLM sentence | .639 | .796 | .514 | .525 | 39.4 / 74.2 | 1,279 | 1.87 | 191 |
| MiniLM equation | .631 | .800 | .539 | .529 | 34.2 / 46.2 | 1,293 | 1.89 | 192 |
| MiniLM head 256 | .472 | .634 | .434 | .404 | 37.9 / 46.7 | 212 | .31 | 194 |
| BGE-small head 128 | .466 | .638 | .434 | .405 | 55.3 / 102.0 | 212 | .31 | 407 |
| BGE-small fixed | .652 | .820 | .549 | .547 | 54.5 / 64.6 | 1,140 | 1.67 | 410 |
| BGE-small sentence | .720 | .883 | .615 | .622 | 50.7 / 61.8 | 1,279 | 1.87 | 411 |
| BGE-small equation | .639 | .876 | .584 | .565 | 49.6 / 61.1 | 1,293 | 1.89 | 413 |
| BGE-small head 512 | .593 | .748 | .526 | .515 | 54.6 / 65.3 | 212 | .31 | 413 |

| Encoder and passage mode | Chemistry nDCG@5 (25) | Mathematics (14) | Physics (14) |
| --- | ---: | ---: | ---: |
| MiniLM head 128 | .566 | .197 | .216 |
| MiniLM fixed | .690 | .269 | .366 |
| MiniLM sentence | .769 | .301 | .315 |
| MiniLM equation | .768 | .317 | .316 |
| MiniLM head 256 | .588 | .246 | .233 |
| BGE-small head 128 | .576 | .174 | .331 |
| BGE-small fixed | .776 | .291 | .393 |
| BGE-small sentence | .795 | .560 | .376 |
| BGE-small equation | .781 | .397 | .349 |
| BGE-small head 512 | .704 | .397 | .295 |

Preprocessing alone improved retrieval for both encoders. The MiniLM equation-aware mode gained .154 nDCG@5 over the 128-token head, with a paired 95% chapter interval of [.053, .262]. The BGE-small sentence variant gained .217 [.095, .336] and led the compared systems overall. Longer heads gained .028 [−.009, .064] for MiniLM and .110 [−.014, .267] for BGE-small. Both lengthy heads retained fewer checked spans than the overlapping alternatives. The fixed windows gave the highest Physics score for each encoder.

Page-level metrics use 53 answerable queries and latency uses all 61. Float32 index size counts the passage vectors. Each RSS reading is a shared-process snapshot while the model and temporary embeddings are resident. Query elapsed time includes query encoding, scoring and page ranking. It excludes index construction. CPU load changed during the experiments, including overlap with the local training run, so the timings are descriptive. The private `m7-minilm-chunking-v2.json` and `m7-bge-chunking-v2.json` reports retain per-query rankings, cutoff metrics, coverage, stage memory, total index-encoding time and per-subject latency. The strict rerun changed only a few top-ten lists and preserved the reported score ordering.

## Controlled experiment protocol

The MiniLM comparison crosses two matched frozen baselines with two corrected training conditions. The corrected-label head arm trains on the audited page pairs with the original 128-token head and retrieves from the head index. The evidence-centered arm trains on both corrected spans and retrieves from a query-independent equation-aware index. Comparing each arm to its own frozen baseline separates the effect of updating weights from the change in inference segmentation. The comparison between trained arms changes both training passages and inference segmentation.

Seeds 351 and 617 each use one epoch, batch size four, AdamW at 1e-5 and temperature .05. The two-way loss for each query is `log(1 + exp(-(cos(q,p) - cos(q,n))/.05))`. It separates the labeled positive from the audited negative and does not model all candidate pages. The reference monitoring loss uses 64 original development triplets under the same 128-token head in both arms. It is a diagnostic. Development retrieval determines checkpoint selection. The selection rule requires a positive matched point difference in both seeds and a score above the strongest frozen MiniLM configuration. Wider generalization needs more independently judged chapters and evidence.

| MiniLM configuration | Seed | Recall@5 | Recall@10 | MRR@10 | nDCG@5 | Paired Δ nDCG@5 [95%] | Final monitor loss |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| Frozen head 128 | — | .455 | .657 | .417 | .376 | Baseline | .5108 |
| Frozen equation windows | — | .631 | .800 | .539 | .529 | Baseline | .5108 |
| Corrected labels, head | 351 | .451 | .676 | .407 | .371 | −.005 [−.012, .002] | .5138 |
| Corrected labels, head | 617 | .489 | .676 | .416 | .391 | +.015 [−.006, .036] | .5119 |
| Corrected labels and centered training | 351 | .631 | .800 | .537 | .528 | −.002 [−.019, .012] | .5013 |
| Corrected labels and centered training | 617 | .669 | .803 | .547 | .548 | +.019 [.002, .038] | .5127 |

Each run sampled 28 questions across the 14 families and performed seven actual optimizer updates. The four optimization times were 18.6, 20.4, 35.2 and 35.6 seconds in seed and arm order. In that same order, the mean batch losses were .3341, .0955, .5087 and .3321. The receipts contain the full seven-step loss sequences, selected query IDs and checkpoint digests. The best point estimate on one seed was encouraging, but the other seed was slightly below its matched frozen comparison. The lower development pair loss in centered seed 351 did not produce higher retrieval nDCG@5. The selection decision retains the frozen model.

The strict re-comparison uses the four already saved checkpoints and records their original 28 updates. It performs zero new updates. Private outputs are `m7-controlled-minilm-v1/report.json` and `m7-controlled-minilm-v2/report.json`. The latter re-pairs the saved outcomes with the strict MiniLM baselines.

Take frozen BGE-small sentence windows and the faster frozen MiniLM equation windows into the next comparison. Judge their pooled candidate pages with existing BM25 and hybrid baselines on a new, balanced development cohort, since the current labels were created for earlier systems. Include answer-bearing passage support in review before choosing a production retriever or allocating another training run.

## Scientific tutor benchmark

The Milestone 6 harness remains the live evaluation entry point. It fixes 12 cases and records citation evidence, status, response latency, model and code fingerprints. The offline rerun on the same development release returned `generation_unavailable` for all 12 cases, with no provider configured. The verifier fixtures detected wrong signs, units, molecular charge and unsupported citations. Generated answer correctness, completeness, abstention, faithfulness and provider latency remain unmeasured. The independent live outcome rubric and grading workflow are in [Milestone 6](milestone6.md).

Live capture requires an authorized provider and the explicit `--allow-provider` flag. Set the authorized text model ID and inject the API key into the environment for that PowerShell session. An approved OpenAI-compatible endpoint can be set through `OPENAI_BASE_URL`. Live calls send question and retrieval context to that endpoint.

```powershell
$env:PYTHONPATH = 'src'
$py = '.\venv\Scripts\python.exe'
$bench = 'data/evaluation/pcm-bench'
$dataset = "$bench/m5-silver-v1/silver.jsonl"
$map = 'data/corpus-intelligence/audit-v4/staged-map.json'
$secret = Read-Host -Prompt 'Approved provider API key' -AsSecureString
$env:OPENAI_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
$env:OPENAI_TEXT_MODEL = Read-Host -Prompt 'Approved text model ID'
try {
  & $py -B -m evaluation.m6_tutor --dataset $dataset --map $map --allow-provider --output "$bench/m7-live-tutor-v1.json"
} finally {
  Remove-Item Env:OPENAI_API_KEY
  Remove-Variable secret
}
```

## Reproduction

Run from the repository root. The audit specs and text references stay private. The commands use separate output versions and the pinned MiniLM and BGE-small snapshots from Milestone 5. The independent gold trainer and review rules are unchanged.

```powershell
$env:PYTHONPATH = 'src'
$py = '.\venv\Scripts\python.exe'
$bench = 'data/evaluation/pcm-bench'
$dataset = "$bench/m5-silver-v1/silver.jsonl"
$map = 'data/corpus-intelligence/audit-v4/staged-map.json'
& $py -B -m evaluation.m7_audit --dataset $dataset --map $map --specs "$bench/m7-training-audit-specs-v2.json" --output-dir "$bench/m7-corrected-train-next"
& $py -B -m evaluation.m7_audit --development-retention --dataset $dataset --map $map --specs "$bench/m7-development-retention-specs-v1.json" --output-dir "$bench/m7-development-retention-next"
& $py -B -m evaluation.m7_retrieval --model minilm --dataset $dataset --map $map --output "$bench/m7-minilm-chunking-next.json"
& $py -B -m evaluation.m7_retrieval --model bge-small --dataset $dataset --map $map --output "$bench/m7-bge-chunking-next.json"
& $py -B -m evaluation.m7_train --dataset $dataset --map $map --corrections "$bench/m7-corrected-train-next" --baseline "$bench/m7-minilm-chunking-next.json" --output-dir "$bench/m7-controlled-minilm-next" --execute-cpu
& $py -B -m evaluation.m6_tutor --dataset $dataset --map $map --output "$bench/m7-offline-tutor-next.json"
```

To reproduce the recorded strict comparison from the existing checkpoints without updating weights, run:

```powershell
& $py -B -m evaluation.m7_train --dataset $dataset --map $map --corrections "$bench/m7-corrected-train-v1" --baseline "$bench/m7-minilm-chunking-v2.json" --prior-results "$bench/m7-controlled-minilm-v1/report.json" --output-dir "$bench/m7-controlled-minilm-recheck"
```

## AI engineering interview questions

- What did a source check add beyond the negative-margin audit? Explain why a model score cannot establish relevance, then show how rearranging the acceleration equation resolves a supposedly irrelevant page.
- Why did some labeled positives fail under head truncation? Identify the checked offsets and effective retained tokens. Follow up with why truncation of a negative can also change the learning objective.
- Why do BGE-small and MiniLM favor different chunk boundaries? Compare retention, contextual information and page scoring. Follow up by controlling passage count to test for the maximum-score bias.
- How would you detect oracle leakage in a pipeline review? Trace query and evidence inputs separately through training and indexing, then write a test showing that altering annotations leaves inference chunks unchanged.
- How did you separate training gains from better preprocessing? Compare each adapted model to its matched frozen inference pipeline. Follow up with a fully crossed experiment and independently adjudicated page and answer labels.
