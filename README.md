# Formula extraction evaluation

## Goal

This project compares local formula candidates from Docling and MinerU on selected Physics, Chemistry, and Mathematics textbook pages. It separates automatic normalized-string matching from human judgments about mathematical correctness. A separate, fixed-query experiment evaluates retrieval for Class 11 Chemistry chapters.

Source PDFs, page images, extracted textbook text, and other NCERT-derived content are local inputs and are not included in the repository. The `.gitignore` excludes these files and the audit key.

## Pipeline

1. Select development and held-out test pages from the manifests. The test IDs, final gold, and protocol are frozen and hash-checked before scoring.
2. Run local Docling and MinerU extraction on the selected pages. Candidate arrays are retained with extraction records and source hashes.
3. Score each page with the frozen one-to-one normalized-string scorer. This is an automatic notation match, not a semantic judgment.
4. Adjudicate each test gold equation as `correct`, `wrong`, or `not_found`; calculate human recall and compare it with the automatic result.
5. Run the independently registered Chemistry retrieval experiment over its fixed query set and report query-bootstrap intervals.

The final test gold contains 163 equations across 15 pages (including one page with no equations). The same 15-page, 163-equation denominator is used for each reader.

## Formula results

The automatic-status match is a normalized-string metric. The automatic test result of **8/163 (4.91%)** for each reader does not measure semantic equivalence. Human results are reported separately. Wilson intervals are equation-level; bootstrap intervals resample pages with replacement (10,000 replicates, seed 42).

| Split / reader | Coverage | Gold / candidates | Automatic exact normalized matches | Automatic recall (95% Wilson; page bootstrap) | Human correct / denominator | Human recall (95% Wilson; page bootstrap) |
|---|---:|---:|---:|---:|---:|---:|
| Dev, Docling (historical) | 9/9 | 33 / 42 | 4 | 0.121 (intervals not recorded) | Not adjudicated | — |
| Dev, MinerU (historical common coverage) | 7/9 | 26 / 141 | 8 | 0.308 (intervals not recorded) | Not adjudicated | — |
| Test, Docling | 15/15 | 163 / 82 | 8 | 0.049 (0.025–0.094; 0.000–0.119) | 51/163 | 0.313 (0.247–0.388; 0.202–0.395) |
| Test, MinerU | 15/15 | 163 / 78 | 8 | 0.049 (0.025–0.094; 0.008–0.105) | 52/163 | 0.319 (0.252–0.394; 0.232–0.420) |

Candidate counts for the test are in the scorer artifacts; the table leaves them blank because candidate totals are not comparable to the gold-equation denominator. The development result (MinerU 25/26) and held-out test result (about 32%) come from different protocols, including gold completeness, extraction method, OCR setting, and judge; see below.

| Test precision sample | Correct / sampled | Precision (95% Wilson) |
|---|---:|---:|
| Docling | 20/40 | 0.500 (0.352–0.648) |
| MinerU | 25/40 | 0.625 (0.470–0.758) |

The official held-out scorer output is `reports/heldout_formula_eval_2026-11-23/aggregate_results.json`. A separately written `_rescored` output was checked against it; per-reader human counts, automatic-status counts, and precision-sample counts are identical. In the 40-candidate precision samples, Docling returned 16 fragments; MinerU returned 5 fragments and 5 duplicates.

### Blind audit

The blinded 40-row second-review sheet is `reports/heldout_formula_eval_2026-11-23/audit_sheet.html`; its identity and existing-label mapping is in the locally ignored `audit_key.csv`. Audit agreement, binary Cohen's kappa, and the Wilson interval are pending the reviewer’s exported labels.

| Audit measure | Result |
|---|---|
| Rows reviewed | [pending] |
| Correct/not-correct agreement | [pending] |
| Cohen's kappa | [pending] |
| 95% Wilson interval for agreement | [pending] |

### Exploratory breakdowns (not pre-registered)

The following union and subset results are exploratory, not pre-registered. They use only the saved human adjudication rows. Intervals are 95% percentile intervals from 10,000 page bootstrap resamples (seed 42); estimates are correct / gold equations. The paired Chemistry difference is Docling minus MinerU.

| Metric | Reader / group | Correct / gold | Recall or difference (95% page bootstrap) |
|---|---|---:|---:|
| Union recall | Either reader, all subjects | 75/163 | 0.460 (0.345–0.568) |
| Subject recall | Docling, Chemistry | 1/25 | 0.040 (0.000–0.143) |
| Subject recall | Docling, Math | 15/50 | 0.300 (0.152–0.396) |
| Subject recall | Docling, Physics | 35/88 | 0.398 (0.308–0.493) |
| Subject recall | MinerU, Chemistry | 7/25 | 0.280 (0.143–0.600) |
| Subject recall | MinerU, Math | 16/50 | 0.320 (0.143–0.442) |
| Subject recall | MinerU, Physics | 29/88 | 0.330 (0.234–0.500) |
| Equation type recall | Docling, display | 38/106 | 0.358 (0.198–0.495) |
| Equation type recall | Docling, inline | 13/57 | 0.228 (0.091–0.362) |
| Equation type recall | MinerU, display | 42/106 | 0.396 (0.270–0.522) |
| Equation type recall | MinerU, inline | 10/57 | 0.175 (0.070–0.319) |
| Paired Chemistry difference | Docling minus MinerU | −6/25 | −0.240 (−0.600–0.000) |

Machine-readable values are in `results/heldout/extra_breakdown.csv`. Similarity is only an automatic diagnostic, not a human label: among the 223 human-labeled misses, 183 have closest-candidate similarity strictly below 0.5 (185 are at or below 0.5).

## Retrieval results

Retrieval uses 72 fixed queries. A triggered-relevant query has at least one relevant page whose native text meets the registered mixed-case trigger. There are 29 triggered-relevant queries and 43 other queries. Intervals below are 95% percentile intervals from 10,000 query bootstrap resamples (seed 20261118).

| System | Text | Query subset | Recall@5 (95% bootstrap) | MRR (95% bootstrap) |
|---|---|---|---:|---:|
| BM25 | Native | Triggered-relevant (n=29) | 0.527 (0.411–0.650) | 0.787 (0.677–0.891) |
| BM25 | Native | Other (n=43) | 0.519 (0.430–0.608) | 0.770 (0.670–0.864) |
| BM25 | Repaired | Triggered-relevant (n=29) | 0.507 (0.399–0.623) | 0.744 (0.629–0.856) |
| BM25 | Repaired | Other (n=43) | 0.510 (0.423–0.599) | 0.748 (0.642–0.846) |
| MiniLM | Native | Triggered-relevant (n=29) | 0.294 (0.206–0.389) | 0.571 (0.422–0.722) |
| MiniLM | Native | Other (n=43) | 0.331 (0.247–0.418) | 0.456 (0.348–0.567) |
| MiniLM | Repaired | Triggered-relevant (n=29) | 0.367 (0.261–0.480) | 0.670 (0.527–0.809) |
| MiniLM | Repaired | Other (n=43) | 0.334 (0.251–0.420) | 0.451 (0.346–0.563) |

## Development versus test comparability

- **Gold completeness:** The test transcription was confirmed complete, frozen, and hash-checked for all 15 pages. Development gold is a separate, earlier working set; its transcription completeness was not certified by the final-test freeze. Historical MinerU dev coverage was 7/9 pages, so its dev result uses a smaller common-coverage denominator than Docling.
- **Extraction methods:** Test Docling candidates are `FormulaItem` items from a one-page conversion. Test MinerU candidates are `middle_json` blocks of type `equation`; inline math embedded in ordinary text blocks is not included. Dev Docling also selected `FormulaItem` items. Historical dev MinerU candidates were parsed from MinerU Markdown using display `$$...$$` and inline `$...$` delimiters. Thus dev MinerU could include inline formulas that the held-out test extraction omitted.
- **OCR settings:** Test Docling used `do_ocr=False`. In the dev Docling run, the known broken Physics book was flattened and processed with full-page OCR; the other dev pages used no OCR. Historical dev MinerU used Markdown output with OCR mode `ocr`; test MinerU used `middle_json` with `--ocr-mode auto`. These setting and candidate-type differences limit direct dev-to-test comparison.
- **Judge and metric:** Development results are automatic normalized-string matches used during development; there is no corresponding human adjudication result. Test results include the same frozen automatic scorer plus separate human labels. Human correctness does not replace or modify the automatic score.

## Limits

- The held-out formula set is small (15 pages) and covers only the selected books, editions, and subjects.
- Normalized-string matching can miss equivalent notation and can accept only exact normalized forms; it is not a proof of semantic correctness.
- Reader outputs differ in coverage and extraction granularity, particularly for inline formulas.
- Retrieval is measured on a fixed 72-query Class 11 Chemistry set and a 305-page corpus; results do not establish performance for other books or subjects.
- Blind-audit agreement is pending exported labels.

## Reproduction

Run commands from the repository root in the existing virtual environment. Source books and derived page content must remain local.

```powershell
# Reproduce the already-frozen test extraction only when explicitly authorized;
# it is not necessary to reproduce the checked-in reports.
.\venv\Scripts\python.exe .\src\extraction\final_formula_evaluation_v2.py score `
  --run-dir .\reports\heldout_formula_eval_2026-11-23

# Reproduce the recorded retrieval analysis from the registered inputs.
.\venv\Scripts\python.exe .\src\extraction\chem11_retrieval_v1.py

# After the blind audit export is saved as audit_labels_filled.csv:
.\venv\Scripts\python.exe .\src\extraction\score_blind_audit.py
```

The scorer refuses to overwrite existing results. To score the existing labels into a fresh directory, copy the frozen run metadata first and provide the completed CSVs:

```powershell
$repro = '.\reports\heldout_formula_eval_2026-11-23_reproduction'
New-Item -ItemType Directory $repro
Copy-Item .\reports\heldout_formula_eval_2026-11-23\run_metadata.json "$repro\run_metadata.json"
.\venv\Scripts\python.exe .\src\extraction\final_formula_evaluation_v2.py score `
  --run-dir $repro `
  --adjudication-csv .\reports\heldout_formula_eval_2026-11-23\human_adjudication_filled.csv `
  --precision-csv .\reports\heldout_formula_eval_2026-11-23\precision_adjudication_filled.csv
```

The final formula protocol and retrieval query set are frozen; no new protocol version is introduced by this README.
