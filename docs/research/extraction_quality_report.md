# Phase 0A/0B preparation: extraction quality and knowledge layer

**Research date:** 2026-11-13  
**Scope:** Development split only. No test-set gold labels or tool outputs were opened, scored, or modified. No extractor, scorer, gold annotation, dependency, or historical report was changed. No NCERT content was uploaded.

## Executive summary

- The existing paired development comparison has **26 gold equation annotations on 7 pages** where both Docling and MinerU formula JSON outputs exist. At the existing comparison's `similarity >= 0.95` cutoff, it records **Docling 8/26 (30.8%)** and **MinerU 25/26 (96.2%)** gold-equation hits. This is exploratory string-similarity recall, not semantic correctness.
- A page-level precision estimate is **not defensible**: several gold pages are deliberately partial, some pages have no equation annotations despite inline mathematical notation, and the MinerU collector treats each inline math span as a candidate. The existing outputs also do not preserve candidate-to-gold one-to-one assignments.
- On the 10 paired development pages with both formula output files, the raw arrays contain **31 Docling formula items and 159 MinerU math spans**. These counts are not false-positive counts. MinerU's extraction wrapper explicitly selects both display and inline math; Docling emits `FormulaItem`s, not an exhaustive catalog of equations.
- Docling's strongest observed failure mode is **missed or malformed formula items**, including a visible duplicate on Physics page 170 and missing visible equations on Physics pages 54 and 170. Chemistry page 161 shows a symbol/line-layout error. The available evidence does not justify attributing every miss to the underlying model rather than its configuration or output filter.
- Five Chemistry development gold files remain blank. Existing Chemistry labels also mix equation, text, and figure-label fields. Formula, table, figure, and printed-page extraction therefore do not yet have a consistent gold contract.
- **Do not select a winning tool from aggregate F1.** Resolve annotation coverage, candidate granularity, scorer version/normalization, page provenance, and tool configuration first. MinerU is a promising recall source in the paired sample, but its candidate volume and the present contract make precision and operational suitability unknown.

## 1. Files and evidence inspected

### Source/configuration and annotation files

- [manifest.csv](../../data/sample/manifest.csv) — development/test IDs, page index, subject, split, and source PDF path. Only development artifacts were followed up.
- [run_docling.py](../../src/extraction/run_docling.py), [make_single_pdfs.py](../../src/extraction/make_single_pdfs.py), and [collect_mineru.py](../../src/extraction/collect_mineru.py) — Docling settings, page preparation, and MinerU Markdown-to-candidate parsing.
- [score_formulas.py](../../src/extraction/score_formulas.py), [latex_norm.py](../../src/extraction/latex_norm.py), [latex_norm_FROZEN.py](../../src/extraction/latex_norm_FROZEN.py), [compare_tools.py](../../src/extraction/compare_tools.py), and [diag_formulas.py](../../src/extraction/diag_formulas.py) — existing matching and diagnostic behavior.
- [fill_gold.py](../../src/extraction/fill_gold.py), [make_sample.py](../../src/extraction/make_sample.py), and [check_gold.py](../../src/extraction/check_gold.py) — annotation fields, page sampling, and completeness checks.
- Chemistry development annotations: `11_Chemistry_1_p161`, `11_Chemistry_1_p227`, `11_Chemistry_2_p69`, `11_Chemistry_2_p84`, and `12_Chemistry_1_p147`; the five blank Chemistry development records are listed below.
- Representative Physics and Math development annotations/images: `11_Physics_1_p54`, `11_Physics_1_p170`, `12_Physics_2_p103`, `11_Math_1_p209`, `12_Math_1_p166`, and `12_Math_2_p162`.

### Existing data and historical reports

- [pages.jsonl](../../data/extracted/pages.jsonl) and [page_quality_v2.csv](../../data/extracted/page_quality_v2.csv) — extracted page records and current heuristic page-quality output.
- [compare_tools.csv](../../reports/compare_tools.csv), [formulas_docling.csv](../../reports/formulas_docling.csv), [formulas_mineru.csv](../../reports/formulas_mineru.csv), [bench_docling_dev.csv](../../reports/bench_docling_dev.csv), [bench_mineru_dev.csv](../../reports/bench_mineru_dev.csv), and [diag_docling.txt](../../reports/diag_docling.txt) — pre-existing comparison, formula-score, page-benchmark, and manual diagnostic outputs.
- Development-only image checks: Chemistry `p161` and `p147`, Physics `p170`, Math `p166`. These were viewed locally; none were uploaded.

### Local scorer/version caveat

The inspected tree has `score_formulas.py` and a frozen normalizer, but no separately named or version-marked formula-scorer-v2 artifact or machine-readable contract version. The visible scorer imports `nl` and then defines a local function with the same name; its gold normalization can therefore differ from the imported normalization used inside `expand`. Existing `formulas_*.csv` and `compare_tools.csv` should not be assumed to share an identical normalization contract. I did not edit or rerun either scorer.

## 2. Benchmark reconciliation

### Coverage and comparison method

- The development manifest contains 10 PCM pages per subject (30 total); only 10 PCM development pages have both Docling and MinerU `.formulas.json` outputs.
- The paired pages contain 26 non-empty equation annotations across 7 pages. Three paired pages have zero annotated equations.
- `compare_tools.csv` contains 26 gold-equation rows from those 7 formula-bearing pages. The comparison uses the best candidate similarity for each gold formula, rather than a candidate-level one-to-one assignment.
- At the report's existing `0.95` similarity cutoff, the row counts are 8 Docling hits and 25 MinerU hits. The row-wise status is 8 “both agree”, 17 “one tool”, and 1 “neither”.
- The paired formula reports cover different page sets: `formulas_docling.csv` has 33 gold rows, including Docling-only Chemistry pages; `formulas_mineru.csv` has 26. Their aggregate values are not a fair head-to-head denominator. Use the existing paired comparison for the limited comparison below, and retain the other reports as historical evidence.
- The existing comparator stores a truncated page ID (`id[:18]`). It happens to identify the current Chemistry sample as `p16`, but can collide if another page with that prefix is added.

### Per-page candidate counts and gold-hit recall

Recall below counts gold equations whose best existing comparison similarity is at least `0.95`. “Raw items” are the entries in each tool's current formula JSON, before `expand` creates further fragments/pairs. **Precision is not estimable for every page** for the reasons in the next section.

| Development page | Gold equations | Docling raw items | Docling precision | Docling recall | MinerU raw items | MinerU precision | MinerU recall |
|---|---:|---:|---|---:|---:|---|---:|
| `11_Chemistry_1_p161` | 3 | 5 | N/E | 1/3 | 33 | N/E | 2/3 |
| `12_Chemistry_1_p147` | 0 | 0 | N/E | N/A | 14 | N/E | N/A |
| `12_Math_1_p166` | 5 | 13 | N/E | 3/5 | 29 | N/E | 5/5 |
| `12_Math_2_p162` | 5 | 5 | N/E | 2/5 | 11 | N/E | 5/5 |
| `11_Math_1_p209` | 5 | 4 | N/E | 0/5 | 21 | N/E | 5/5 |
| `11_Physics_1_p54` | 2 | 1 | N/E | 1/2 | 29 | N/E | 2/2 |
| `11_Physics_1_p42` | 0 | 0 | N/E | N/A | 1 | N/E | N/A |
| `11_Physics_1_p62` | 0 | 0 | N/E | N/A | 3 | N/E | N/A |
| `12_Physics_2_p103` | 1 | 1 | N/E | 0/1 | 11 | N/E | 1/1 |
| `11_Physics_1_p170` | 5 | 2 | N/E | 1/5 | 7 | N/E | 5/5 |

`N/E` means “not estimable,” not zero. `N/A` means the annotated gold equation count is zero. In particular, a zero gold count does not establish that all candidate math spans are false positives.

### Formula-family performance

These are **provisional manual family labels** assigned to the 26 existing annotations. They are useful for identifying coverage gaps, but are not yet a controlled family benchmark. Hits again use the existing `0.95` similarity cutoff.

| Provisional family | Gold equations | Docling hits | MinerU hits |
|---|---:|---:|---:|
| Chemical bond order / orbital sequence | 3 | 1/3 | 2/3 |
| Scalar function definitions (continuity exercise) | 5 | 3/5 | 5/5 |
| Vector relations | 5 | 2/5 | 5/5 |
| Algebraic identities | 5 | 0/5 | 5/5 |
| Kinematics relations | 2 | 1/2 | 2/2 |
| Coulomb-law expression | 1 | 0/1 | 1/1 |
| Rotational-inertia relations | 5 | 1/5 | 5/5 |
| **Total** | **26** | **8/26** | **25/26** |

The family table reflects matching against a partial, manually selected formula set. It does not measure table extraction, figure understanding, all equations on a page, or mathematical equivalence.

### Precision and F1: why they are not reported as scores

The gold data are not an exhaustive candidate inventory:

- The annotation for `12_Math_1_p166` explicitly notes that piecewise expressions in questions 5–13 were not typed. The page visibly contains many additional mathematical expressions.
- `12_Chemistry_1_p147` is annotated as having no equations, while its page contains oxidation-state/electron-configuration notation that MinerU returns as inline math spans.
- The gold schema generally records selected equations/examples, not every displayed and inline mathematical span. The MinerU collector emits both `$$...$$` display blocks and every `$...$` inline span.
- The current best-per-gold score does not record candidate indices and can reuse one extracted item for multiple gold equations. It does not support a reliable one-to-one true-positive/false-positive assignment.

Therefore candidate surplus, precision, and F1 cannot be computed honestly from these files. Do not treat raw candidate count minus gold count as false positives. A future benchmark needs a written annotation unit (equation vs. math span), exhaustive in-scope gold labels for scored pages, explicit page-level empty labels, and one-to-one candidate adjudication.

## 3. Candidate-to-gold errors and manual review examples

The examples below are grounded in the saved comparison/diagnostic output, extraction JSON, annotations, and the locally viewed development page images. Category counts are not presented where the present artifacts do not contain a reviewed candidate-level label.

| Error category | Observed development evidence | Interpretation / confidence |
|---|---|---|
| Missing equations | On Physics `p170`, five equations are annotated and visible, while Docling yields two raw items; its two items normalize to a duplicate of the first perpendicular-axes relation. On Physics `p54`, only one of two gold equations reaches the cutoff. | High confidence these are Docling output/coverage misses for these examples. Root cause within the extractor remains uncertain. |
| Duplicate equations or fragments | Docling `p170` repeats the same relation. A loose normalization audit found repeated short MinerU spans on Chemistry `p161` and Physics `p54`; Physics `p54` has repeated `y_0`/`\\tau^2`-like spans. | Duplicate span output is observed; some are repeated inline notation, not duplicate full equations. Gold omission prevents FP attribution. |
| Incorrect symbols | On Chemistry `p161`, the printed half coefficient in the bond-order definition is represented in a Docling candidate as a percent-like symbol/subscript. Physics `p103` has an equality-like glyph emitted as a box in Docling's best candidate. | Direct visual/output disagreement in sampled examples. |
| Missing or misread superscripts/subscripts | Chemistry `p161` has a dense orbital ordering with star and indexed terms; its Docling candidates are incomplete across the wrapped expression. On `12_Chemistry_1_p147`, the gold says no equations, but the page contains many superscripted electron configurations and MinerU returns 14 math spans. | Strong evidence the benchmark must distinguish notation spans from equations; precise missing-index error counts require explicit span-level labels. |
| Incorrect equation boundaries | The `collect_mineru.py` wrapper splits Markdown display math and each inline `$...$` span into separate candidates. Thus a variable, exponent, or short subexpression can count as a candidate even when the learning content expects a full equation. | High confidence this is a collector/granularity cause of candidate volume; it is not evidence that MinerU's full Markdown is intrinsically over-detecting equations. |
| Broken multi-line equations | Chemistry `p161` has a two-column orbital sequence wrapping over lines. Docling emits multiple versions/items for this sequence rather than one stable equation matching the gold. The existing `expand` helper tries line fragments and neighbor pairs, but not layout-aware reconstruction. | Observed boundary mismatch; more examples need candidate-level review. |

### Chemistry gold audit

There are 10 Chemistry development pages. Five have non-empty text excerpts; five remain unannotated:

- **Blank:** `11_Chemistry_1_p237`, `11_Chemistry_1_p140`, `11_Chemistry_1_p185`, `11_Chemistry_1_p234`, `11_Chemistry_1_p152`.
- **Annotated:** `11_Chemistry_1_p161`, `11_Chemistry_1_p227`, `11_Chemistry_2_p69`, `11_Chemistry_2_p84`, `12_Chemistry_1_p147`.

Field consistency issues in the existing labels:

- `11_Chemistry_2_p69` stores a chemical reaction in `figure_labels`, although that field is intended to name figures.
- `11_Chemistry_2_p84` puts one formula in `text_excerpt` and another reaction in `figure_labels`, while `equations_latex` is empty.
- `11_Chemistry_1_p227` labels six equations and mentions two tables in its notes, but the schema has no table cell/structure annotations.
- `11_Chemistry_1_p161` is a valuable formula-heavy/two-column example; its page image confirms orbital ordering, bond-order definitions, and the displayed half coefficient.
- `12_Chemistry_1_p147` is an exercise page with electron-configuration notation. The page illustrates that “no equation” is compatible with meaningful inline math spans; the annotation contract needs to say whether those spans are in scope.

The five blank Chemistry pages were inspected at the manifest/label level but were **not newly annotated**. They should be completed by an authorized reviewer before being included in a scored denominator. No gold file was changed.

## 4. Likely causes and extraction/input limitations

### Docling

- `run_docling.py` enables formula enrichment and writes items whose type is `FormulaItem`; the saved JSON is not a union of all math present in exported Markdown. Equations kept as text or embedded in layout may therefore be absent from the formula list.
- OCR is disabled for normal books. The `11-Physics-1` book is specially flattened at 200 dpi and sent through forced full-page Tesseract OCR because its native text is marked broken. The raster/OCR path can alter reading order, fraction glyphs, and equation boundaries.
- Chemistry `p161` is two-column and contains a wrapped sequence. Formula-item segmentation/reading order and the displayed half glyph are credible failure points, but the existing reports do not isolate which internal Docling stage caused each error.
- Table structure is explicitly disabled in the Docling run configuration. Current output files do not provide table-cell recall or diagram-object recall.

### MinerU

- `collect_mineru.py` extracts display blocks and inline spans with regular expressions and serializes both into the same `formulas.json` list. A list entry is consequently not guaranteed to be a complete equation.
- The wrapper does no equation-level grouping, type classification, or deduplication before candidate counts are reported. This is the primary established explanation for the large raw counts.
- Some pages genuinely have many mathematical spans, and the gold is incomplete. In particular, the `p166` candidate volume cannot be called a false-positive problem without completing the page gold.
- The MinerU invocation settings/version and source-file digests are not stored alongside the retained Markdown. `make_single_pdfs.py` shows how single-page inputs were prepared, but byte-for-byte input parity and runtime configuration cannot be reconstructed fully from the reports.

### Page numbering and quality dimensions

- `manifest.page` is treated by scripts as a **1-based PDF page index**. Extracted `pages.jsonl` rows have class, subject, part, page, and text; they do not have a printed-page field or bounding-box anchor.
- Printed page numbers vary by book/front matter: sampled evidence includes Chem PDF page 161 / printed 129, Physics PDF page 170 / printed 166, and Math PDF page 166 / printed 116. Chem `p227` is noted as printed page 195. Do not infer printed page from a global offset.
- Current gold has no consistent exhaustive formula family, equation-span, table, or diagram annotations. `figure_labels` is also used for non-figure content in Chemistry examples.
- `page_quality_v2.csv` is a lexical/page-type heuristic; it is not a formula, table, diagram, or printed-page accuracy benchmark.

## 5. Freeze the evaluation contract before the next scoring run

No contract was changed in this task. Before generating another score file, approve and version these decisions:

1. **Evaluation unit:** full displayed equation, multi-line equation group, inline math span, table formula, or a separately tagged combination.
2. **Gold coverage:** exhaustive enumeration of all in-scope units on each scored page, including explicit “none” annotations and an annotation-completeness flag.
3. **Matching:** candidate normalization and equivalence policy, a fixed similarity cutoff, one-to-one matching, duplicate handling, and unmatched prediction/gold treatment.
4. **Metrics:** micro and macro page-level precision/recall/F1; exact vs. tolerant/symbolic match; formula-family performance; and separate OCR/candidate-generation vs. grouping metrics.
5. **Taxonomy:** missing, duplicate, wrong symbol, missing/extra superscript or subscript, wrong boundary, broken multi-line grouping, and unreadable/ambiguous source labels.
6. **Reproducibility:** record tool/version, source PDF SHA-256, page index, derived input SHA-256, DPI/flatten/OCR settings, parser/collector version, normalizer/scorer contract version, and output artifact hashes.
7. **Split protection:** a command-level assertion that accepts only `split=dev`; test gold and test outputs stay unavailable to the scoring job.

The existing frozen scorer and historical reports should remain unchanged. The visible scorer/normalizer version discrepancy must be resolved through review before declaring its outputs equivalent to a future contract.

## 6. Proposed knowledge-layer schemas

Use stable logical IDs for curriculum/content identity and immutable revisions for changes. IDs must not depend on OCR text, PDF page order, or mutable display titles.

| Entity | Proposed fields | Stable ID / version rule |
|---|---|---|
| Curriculum node | `id`, `node_type`, `parent_id`, `grade`, `subject`, `book_edition_id`, `slug`, `title`, `order`, `learning_objective_ids`, `status` | Deterministic path ID such as `curriculum:ncert-2026-27:class12:math:part1:chapter05`; change in syllabus identity creates a new ID/version, not silent reparenting. |
| Concept | `id`, `slug`, `title`, `description`, `aliases`, `curriculum_node_ids`, `prerequisite_ids`, `outcome_ids`, `review_status` | Stable subject-scoped concept ID such as `concept:class12-math:continuity-at-a-point`; prerequisite relationships are versioned edges. A merge/split keeps an alias/crosswalk. |
| Source document | `id`, `publisher`, `title`, `class`, `subject`, `part`, `edition`, `language`, `rights_status`, `source_sha256`, `ingestion_version` | `source_document` identity includes edition and original-file digest; a reprint or replacement PDF has a distinct document ID even if the chapter title is unchanged. |
| Page/source anchor | `id`, `document_id`, `pdf_page_index_1based`, `printed_page_label`, `anchor_type`, `block_or_region_id`, `bbox_norm`, `text_or_asset_hash`, `extraction_run_id`, `confidence`, `review_status` | ID is derived from immutable document ID plus page/region identity. Keep PDF index and printed label as separate fields; never assume one offset. |
| Formula asset | `id`, `concept_id`, `family_id`, `canonical_ast_or_latex`, `notation_variants`, `variables`, `assumptions`, `units`, `dimension`, `derivation_step_ids`, `source_anchor_ids`, `review_status` | Stable authored ID such as `formula:class12-math:continuity-at-a-point:limit-equals-value`; normalization/extraction revisions create immutable versions and retain the raw transcription. |
| Figure/diagram asset | `id`, `concept_id`, `figure_kind`, `source_anchor_id`, `caption`, `labels`, `regions`, `relations`, `alt_text`, `review_status` | Stable ID scoped to the source figure or authored diagram; table assets use a distinct kind/schema rather than overloading `figure_labels`. |
| Question item | `id`, `concept_ids`, `prerequisite_ids`, `item_type`, `prompt_version`, `difficulty_version`, `source_anchor_ids`, `answer_key_id`, `rubric_id`, `validation_status`, `exposure_state` | Stable authored item ID independent of wording revisions. Material semantic changes create a new item ID; editorial revisions create immutable versions. |
| Reviewed answer/solution | `id`, `question_id`, `version`, `accepted_answers`, `solution_steps`, `error_rubric`, `equivalence_policy`, `source_anchor_ids`, `reviewer_id`, `reviewed_at`, `review_status` | Immutable versioned record. A changed answer, rubric, or accepted alternate solution gets a new version and review event. |

Every extraction artifact should additionally carry a `run_id` and the identities of the document bytes, tool/version/configuration, and parser/scorer version. Extraction output is evidence about the source, not a curriculum/content ID.

## 7. Recommended first vertical slice

### Chapter choice

**Class 12 Mathematics, Part 1, Chapter 5: Continuity and Differentiability.**

Evidence: the development sample `12_Math_1_p166` maps to PDF page index 166 and printed page 116, visibly marked Exercise 5.1. Both extractors have outputs on this page and five current gold function annotations. Existing paired recall is 3/5 for Docling and 5/5 for MinerU at the historical cutoff. It exercises scalar functions, rational expressions, exponents, absolute value, and piecewise boundaries—useful for validating the knowledge and deterministic-evaluation shapes.

This is a **suitable pilot, not production-ready gold**: its annotation explicitly omits piecewise formulas in questions 5–13. Complete and review the page annotation, then add a small set of fully labeled pages from the same chapter before using it to tune thresholds or claim chapter-level extraction quality. Do not use the incomplete `p166` annotation as exhaustive ground truth.

### Slice contents

1. **Chapter browsing:** Class 12 → Mathematics → Part 1 → Chapter 5 → concepts for continuity at a point, polynomial/rational continuity, one-sided limits, and piecewise boundaries. Prerequisites include functions and limits.
2. **Concept explanations:** Reviewer-authored short explanations with source anchors to the selected edition; keep generated explanation distinct from quoted/source text.
3. **Formula reference:** Continuity criterion at a point; domain condition for rational functions; explicit variable definitions and any required assumptions. Link each formula to a reviewed anchor and notation variant.
4. **One worked example:** An original, reviewer-checked example that evaluates left limit, right limit, and function value at a point, then compares them. Use new values and wording rather than copying a textbook exercise.
5. **Five reviewed practice questions:** one polynomial-at-a-point check, one rational-function/domain check, one absolute-value breakpoint, one piecewise continuity test, and one parameter chosen to make a piecewise function continuous. Author fresh instances and attach a step rubric.
6. **Deterministic evaluation:** Parse accepted exact expressions/numbers; evaluate left limit, right limit, and function value as separate rubric fields; accept mathematically equivalent forms under a fixed reviewed policy. Use exact rational arithmetic where possible. Reject/abstain on unsupported syntax rather than fallback to a language model. Store grader/rubric version with each result.

No chapter content, question bank, frontend, API, or RAG system was implemented in this task.

## 8. Dependencies, risks, and unresolved decisions

### Dependencies before the next benchmark

- Finish/review the five blank Chemistry development annotations if those pages remain in the benchmark.
- Complete Math `p166` piecewise annotations and define whether short inline symbols/configurations are in scope.
- Establish explicit figure/table/formula annotation fields and page-level “none” labels.
- Confirm each tool's exact input PDF digest, version, settings, and output-to-page mapping.
- Reconcile the frozen scorer/version and normalization contract; preserve old CSVs and write new runs to new filenames.
- Add formula-family labels and reviewer adjudication for candidate boundaries/duplicates on a small representative set.

### Risks

- A selected-example gold set can understate recall and make candidate “precision” appear artificially low.
- Raw MinerU span counts can be mistaken for equation-level predictions.
- A Docling-vs-MinerU comparison can be confounded by source preparation, OCR, configuration, and collector behavior.
- The current report's gold-to-best-candidate score does not resolve duplicate assignment or semantic equivalence.
- Printed-page citation errors will propagate into any future tutor unless both page schemes and source editions are stored explicitly.
- Formula accuracy alone does not validate textbook text, tables, diagrams, or mathematical meaning.
- Copyright/redistribution rights for NCERT-derived source display, excerpts, and derivative question content remain a launch dependency.

### Decisions requiring approval

1. Approve an exhaustive annotation unit and the schema for formulas, math spans, tables, figures, and page mapping.
2. Approve scorer-v2 contract/version metadata and any required correction to existing benchmark methodology; do not silently change the frozen contract.
3. Decide whether all five blank Chemistry development pages stay in scope and authorize their annotation.
4. Approve the proposed Class 12 Mathematics Chapter 5 pilot, contingent on completing its gold.
5. Confirm rights and allowed source display before publishing textbook-derived content.

## 9. Recommendation

Proceed with **annotation/evaluation-contract cleanup first**, not tool selection or RAG. Treat MinerU's higher existing gold-hit recall as a useful signal, not a winner declaration. Keep Docling and MinerU as candidate extraction inputs behind a review/quality gate until exhaustive development annotations, reproducible inputs, and one-to-one candidate metrics are available. Keep the held-out test split sealed for a later, approved final evaluation.
