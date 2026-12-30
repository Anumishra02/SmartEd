# Milestone 4 · Gold benchmark and controlled experiments

## Readiness

The [AI-assisted development report](milestone4_silver.md) contains the corrected silver labels, measured corpus comparison, ranker results and weak-supervision preflight. The workflow below covers independent human scoring.

The staged corpus covers all ten Class 12 Chemistry chapters. Chemical Kinetics gained 27 eligible pages and Amines increased from 19 to 21. These counts measure available evidence. All eight first-pass decisions were saved and exported as AI-assisted. The cohort still has zero completed independent reviews. Gold retrieval scores, end-to-end tutor scores, checkpoint training and independent test evaluation are pending.

The focused first-pass workspace is on port 8772. A clean workspace serves the original eight drafts at http://127.0.0.1:8773 using a separate database. It contains the original prompts, draft answers, diagrams and candidate pages only. Keep the first-pass notes and evidence audit out of this session until both independent reviewers have submitted. The broader Review Lab uses port 8771.

The first-pass archive contains the saved decision and latest recoverable revision for each question, with SHA-256 receipts. Earlier revisions that predate the revision log were not recorded by the old workspace. Future saves append revision records. The AI-assisted bundle contains no scored validation split and the lab blocks its reviewer ID from independent exports in that workspace.

### Review launch and exact checklist

```powershell
$env:PYTHONPATH = 'src'
$py = '.\venv\Scripts\python.exe'
$private = 'data/evaluation/pcm-bench'
$source = "$private/corpus-v5-development"
$plan = "$source/milestone-4-provisional-split.json"
$map = 'data/corpus-intelligence/audit-v4/staged-map.json'
$focus = "$private/m4-chemistry-independent"
# To regenerate, use a new private directory for the value of $focus.
& $py -B -m evaluation.focus_review --plan $plan --packet "$source/review-packet.jsonl" --map $map --output-dir $focus
& $py -B -m evaluation.review_lab --packet "$focus/review-packet.jsonl" --map $map --port 8773
```

1. Assign two distinct human reviewer IDs. Both independently review all eight questions in the focused packet, preserving corrections, answerability, evidence and hard-negative decisions.
2. Export a dual-review bundle. Record both the number of jointly judged pages and agreement or kappa. Verify low-confidence cases, including candidates that answer only part of a question.
3. Give disputes to a third reviewer. Keep both original records. For the controlled corpus comparison, each positive judgment needs two distinct supporting reviewers. When a question must be dropped or rewritten, version the protocol before rerunning either corpus arm.
4. Commission fresh test questions for the reserved d- and f-Block Elements and Coordination Compounds chapters. Keep the four existing bank-derived drafts in the original packet for reference and outside the test split. Obtain independent human review for the new items before freezing.
5. Freeze a chapter- and question-family-disjoint release and archive its manifests. Keep the independent test with its designated evaluator. Use validation only for parameter selection.

See [Review Lab and adjudication commands](milestone3.md) and the [release contract](pcm_bench.md).

Use **Supports abstention** for evidence that explains why a requested answer cannot be determined. For example, the first-order half-life equation identifies the missing rate constant without supplying a numeric half-life. Record the supporting locator. Such pages are stored under `abstention_evidence`, cannot be hard negatives, and do not count as answer relevance. The paired comparison separately reports abstention-support availability and recall. Answer abstention rates still require separately reviewed tutor responses.

## Paired corpus comparison

**Hypothesis.** The staged map improves evidence availability on Chemical Kinetics while the overlapping Amines chapter provides a reference. Search class and subject scope stays fixed, so the repair can also introduce new same-subject distractors.

```powershell
$reviewed = "$private/REVIEWED_RELEASE/validation.jsonl"
& $py -B -m evaluation.chemistry_comparison --dataset $reviewed --staged-map $map --plan $plan --mode bm25 --output data/corpus-intelligence/m4-chemistry-bm25-gold.json
& $py -B -m evaluation.chemistry_comparison --dataset $reviewed --staged-map $map --plan $plan --mode dense --output data/corpus-intelligence/m4-chemistry-minilm-gold.json
```

Keep the same eight query IDs, adjudicated page judgments, cutoffs and ranking parameters in each arm. Only eligibility changes. BM25 statistics are built from each map's eligible population. MiniLM reuses the same hashed chunk vectors and selects each map's eligible members. Recall and nDCG retain the entire reviewed reference in both arms, including pages the original map could never return. Precision, recall, MRR, nDCG, judged coverage, cold and warm adapter latency, and eligible gold counts are recorded by query and chapter, with an answerability breakdown.

An empty ranking is a retrieval outcome. False abstention and incorrect answers require actual, reviewed tutor responses. Eight questions provide a paired development diagnostic. Publish denominators with each metric, inspect per-query differences, and avoid generalizing across the curriculum.

## Tutor outcome protocol

Capture both corpus arms with the same provider model and revision, prompt template, temperature, decoding limits and evaluation environment. Archive a single hashed generation configuration, retrieval fingerprints and the actual context IDs sent to the provider. For each query, use independent human judgments of scientific correctness, optional mathematical correctness, and claim support. Define reference essential claim IDs before reading either generated answer. Use an empty claim list for a genuine abstention and a null correctness value. For answered cases, a human marks scientific correctness explicitly and labels essential claims, semantic support and citation links. Include unsupported signs, wrong units, misleading citations, malformed equations and ambiguous inputs in separate authored cases.

```powershell
& $py -B -m evaluation.tutor_outcomes --dataset $reviewed --outcomes "$private/PAIRED_RUN/outcomes.jsonl" --map $map --plan $plan --output data/corpus-intelligence/m4-chemistry-tutor-gold.json
```

Each private outcome row has `variant` (`approved` or `staged`), `query_id`, `answerability`, `answer_status`, `run_config_sha256`, `review_method: independent_human`, two reviewer IDs, `scientifically_correct`, optional `mathematically_correct`, `claims`, `available_evidence_ids`, `expected_essential_claim_ids`, and `response_latency_ms`. Record `input_tokens`, `output_tokens` and `cost_usd` when available. Claim records reuse the [RAG assessment contract](RAG_EVALUATION.md). The scorer separates context membership from human-reviewed support and counts omitted reference claims against completeness. It gives separate denominators for false abstention, inappropriate answers and correctness.

## Scaling the dataset

Use 360 questions as a working target within the 300–500 range. Plan for about 60 per class/subject combination and revise counts after checking page and chapter capacity. Sample independent chapter groups before authoring. Retain source and question-family IDs for paraphrases and repeated problem templates. Record coverage by class, subject, family, grade and source, plus abstention and hard-negative counts.

Commission conceptual, numerical, formula derivation, diagram, reaction/structure, multi-step, multi-chapter, ambiguous and unanswerable items. Existing contract categories support finer-grained authoring tags. Use original diagrams or authorized source previews. Keep a multi-chapter item's relevant and negative evidence within its assigned topic group. Draft hard negatives can come from high-scoring candidates, then require reviewers to confirm why each fails to answer the specific question. Do agreement checks before scaling reviewer throughput. Keep the two reserved Chemistry chapters' fresh test items outside model development.

## Domain adaptation experiment design

1. Record pinned MiniLM and BGE-small pretrained results on the same reviewed validation rows, candidate pool, chunking and cutoffs. Preserve those runs even if a fine-tuned checkpoint later performs worse.
2. Start with a bi-encoder contrastive objective using one reviewed positive and one verified hard negative. The implemented reader never opens test records. It screens page IDs and exact text copies that are positive elsewhere in the same question family. Review non-exact near duplicates and ambiguous negatives separately.
3. Use the seeded bi-encoder runner with validation early stopping and versioned checkpoints. Record base revision, train/validation hashes, loss curves, timings, hardware and checkpoint sizes. Evaluate quality, throughput and memory against the pretrained checkpoint. Treat GPU use as a separate approval decision.
4. Prepare a second, conditional experiment for the cross-encoder. Keep the same retrieval candidates, compare the pretrained checkpoint to a domain-trained pairwise ranking objective, and report ranking changes and additional inference cost. This training path still needs the verified triads.
5. Compare BM25, the selected dense ranker, and weighted hybrid fusion in validation. Freeze the selected systems and evaluation plan before the designated test evaluator runs the locked comparison.

The existing CPU smoke run validates the model forward path. Benchmark selection, actual training and held-out evaluation remain gated on independent gold.

## Adaptive routing audit

The repeatable audit evaluated the existing agreement heuristic and an added relative RRF score margin on 24 silver development queries. Whole chapter groups gave 12 calibration and 12 check queries. Threshold selection used only calibration. All reranking used the existing ONNX INT8 artifact and a 256-token input cap. Mean rerank work excludes shared retrieval time. Scores are descriptive development results.

| Policy | Calls on check fold | nDCG@5 | Mean rerank work |
| --- | ---: | ---: | ---: |
| Never rerank | 0/12 | 0.636 | 0 ms |
| Adaptive, depth 5 | 7/12 | 0.668 | 221 ms |
| Always, depth 5 | 12/12 | 0.699 | 376 ms |
| Adaptive, depth 10 | 7/12 | 0.676 | 442 ms |
| Always, depth 10 | 12/12 | 0.775 | 761 ms |

The measured frontier in order of increasing mean rerank work:

```mermaid
flowchart LR
    A["Never · 0 ms · nDCG 0.636"] --> B["Adaptive depth 5 · 221 ms · 0.668"]
    B --> C["Always depth 5 · 376 ms · 0.699"]
    C --> D["Always depth 10 · 761 ms · 0.775"]
```

The margin signal selected the same queries as agreement at both depths. Depth-10 adaptive routing missed gains on three queries and spent calls without gains on five. Depth-5 adaptive used fewer milliseconds but hurt one query. Always depth 5 dominated adaptive depth 10 on this fold. Keep the baseline configuration and repeat with independently reviewed relevance judgments.

```powershell
& $py -B -m evaluation.routing_audit --dataset data/evaluation/runs/pcm-bench-ablation-20261229-081358/queries.jsonl --onnx data/corpus-intelligence/m3-rerank-profile/minilm-int8.onnx --output data/corpus-intelligence/m4-routing-audit-next.json
```

## Interview discussion

- **How did you isolate a coverage gain from a ranker gain?** Keep one gold denominator and the same retrieval configuration. A page absent from the old eligibility map cannot rank. Reporting this separately prevents a data-availability win from being attributed to the model. **Follow-up:** BM25 corpus statistics also change when the eligible corpus changes, so interpret the comparison as a full coverage intervention.
- **Why can agreement and kappa disagree?** Kappa adjusts for marginal label frequencies. A small, imbalanced page-judgment set can have high observed agreement with little information about minority classes. **Follow-up:** Report jointly judged counts and adjudicate both sparse and repeated disagreements.
- **Why use RRF?** Each branch contributes a decreasing reciprocal rank contribution, so BM25 and dense scores need no common raw scale. A rank or margin is a routing signal, not a calibrated probability. **Follow-up:** Compare rank quality and added rerank work on a disjoint development fold before deployment.
- **How do you detect a false negative in contrastive training?** A page can be judged irrelevant for one prompt but support a paraphrase in the same question family. Audit page and text overlap, then ask reviewers to resolve semantic overlap. **Follow-up:** In-batch negatives require extra care when multiple queries share supporting passages.
- **What can symbolic verification prove?** It can check supported expressions, units and numerical tolerances within a stated domain. Citation membership can show a linked span was in context. Human evidence review is required to judge whether it actually supports the scientific claim.
