# Project audit

Audit date: 2026-11-13  
Scope: initial read-only audit of `D:\tutor` and public product research. Follow-up benchmark work added a versioned scorer, tests, documentation, and development-only reports; no PDFs, extracted source data, gold labels, or test data were changed.

## A. What exists

- An extraction-focused Python project with 19 Python scripts under `src\extraction`.
- Eleven local PCM PDFs totaling 2,342 pages. The original PDFs remain local.
- `data\extracted\pages.jsonl` has 2,876 page records, including Biology records from PDFs no longer present. The PCM records account for 2,295 pages.
- A fixed sample manifest with 60 rows: 45 PCM rows (30 development, 15 test) and 15 stale Biology rows. The Biology source PDFs referenced by those rows are missing.
- Sixty sample gold JSON files; 17 have some labels, including Biology labels. No test-split gold file is populated. After excluding Biology, the populated PCM gold covers 13 pages.
- Development output reports for PyMuPDF, Tesseract, Docling, and MinerU, plus formula-comparison reports. There is no final held-out test report.
- `data\processed`, `data\labels`, and `notebooks` currently contain no files. The test directory now contains targeted v2 scorer unit tests.
- No application frontend, API, database, student model, formula-review UI, or deployable learning product was found.

## B. What is incomplete

| Area | Status | Evidence and limitation |
|---|---|---|
| PDF inventory and native text extraction | Partially complete | Scripts and extracted text exist; `extract_text.py` drops pages with fewer than 50 extracted characters and does not provide an OCR fallback. |
| Page-quality triage | Partially complete | Two heuristic scripts and CSVs exist; v2 vocabulary includes a Biology book despite Biology being out of scope. |
| Development extraction comparisons | Partially complete | Historical reports cover different numbers of pages. V2 development scores exist for Docling and MinerU; Tesseract is excluded until equation-bounded candidates exist. No test score is reported. |
| Held-out test evaluation | Not implemented | Fifteen PCM test pages exist in the manifest, but none has gold labels and no test score is reported. |
| Formula review and verification | Not implemented | Formula candidates and page images exist, but there is no reviewer workflow or verification state. |
| Structured curriculum and knowledge base | Not implemented | No versioned chapter/topic/concept/formula/figure schema was found. |
| Grounded tutor and retrieval | Not implemented | No retrieval service, citations, or tutor API was found. |
| Student-facing application and learning features | Not implemented | No onboarding, lessons, assessment, mastery, recommendations, spaced repetition, or analytics UI was found. |
| Automated tests and setup documentation | Partially complete | Targeted v2 scorer tests exist, but there is no broader application test suite; `README.md` and `requirements.txt` are empty, and the referenced `start.ps1` is absent. |

Statuses above use the requested vocabulary: Complete, Partially complete, or Not implemented.

## C. What should be reused

- Keep the existing PDFs local and retain the current extraction outputs as provenance; do not replace them with generated or remote copies.
- Reuse `inspect_pdfs.py`, `extract_text.py`, `run_docling.py`, `collect_mineru.py`, the sample images, and the existing gold annotations as research assets.
- Reuse the current Python 3.13 environment for ordinary scripts and Docling, and the existing Python 3.11 MinerU environment. No environment or package changes were made.
- Preserve the 45-row PCM split and the 15-page test set. Do not run a test evaluation until its gold labels and protocol are reviewed and frozen.
- Treat legacy reports as historical evidence and v2 outputs as development diagnostics, not release-quality claims.

## D. What should be redesigned

1. Make the PCM scope explicit in the manifest and all pipeline entry points. The manifest still carries 15 Biology rows whose source PDFs are absent; the raw PDF folder itself contains only PCM books.
2. The historical scorer was asymmetric: `score_formulas.py` imported `expand` from `latex_norm.py` but defined a local `nl` for gold, and its candidate expansion could reuse synthetic neighbor pairs. A separate v2 scorer now applies one conservative normalizer to both sides, counts exact one-to-one matches, and reports similarity only as a review diagnostic. See [formula_scoring.md](formula_scoring.md).
3. Make evaluation row coverage explicit. Historical formula reports contain different page/equation populations: the Docling report has 33 rows from 9 page IDs, while MinerU and Tesseract each have 26 rows from 7 page IDs. V2 coverage and scores are documented separately in [formula_scoring.md](formula_scoring.md).
4. Separate extraction records from verified educational facts. Store immutable model output, source page/image references, reviewer corrections, and verification state as distinct fields.
5. Add reproducible environment and run documentation before introducing application dependencies. No Git repository was detected. `.gitignore` now excludes the local `data` tree and CSV/TXT reports to help keep source and derived textbook content local.

The scorer correction is documented in [formula_scoring.md](formula_scoring.md). The held-out test protocol and data have not been changed.

## E. New modules eventually needed

- Versioned curriculum and content model.
- Extraction provenance and quality/evaluation pipeline.
- Formula, figure, and table review tools.
- Source-grounded retrieval and citation service.
- Deterministic answer checking and assessment.
- Student progress, mistake taxonomy, mastery, recommendations, and review scheduling.
- Student-facing lesson/tutor/practice application.
- Authentication, privacy controls, and administration appropriate for school-age users.
- Automated tests, evaluation datasets, setup and deployment documentation.

## F. Recommended implementation order

1. Reconcile the manifest and stale Biology artifacts without deleting source data.
2. Complete PCM development labels and prepare the test gold set. Run the held-out test only once after protocol review.
3. Build the formula-review workflow and content provenance model.
4. Structure the NCERT curriculum and verified content records.
5. Build a small textbook-grounded lesson/practice workflow with deterministic checking and citations.
6. Add progress and adaptive recommendations using a transparent, testable baseline.
7. Add image/handwriting/voice/drawing workflows only after text and formula accuracy gates pass.

The competitor research and proposed architecture are in the sibling documents under `docs\research` and `docs`.

## G. Main risks

- **Evaluation validity:** historical development reports use unequal page/equation populations. The legacy scorer used candidate expansion, permitted candidate reuse, and had normalization asymmetry; the new v2 contract reduces those issues but textual equivalence is not proof of mathematical correctness.
- **Test leakage and protocol drift:** gold is incomplete and the held-out test protocol is not frozen. The held-out test must remain untouched until the protocol is approved.
- **Scope drift:** Biology remains in extracted JSONL, gold labels, and manifest rows despite being removed from the current product scope.
- **Copyright:** raw PDFs are locally present; extracted text and page images are also derived textbook content. The directory is not a Git repository; `.gitignore` now excludes the local `data` tree and CSV/TXT reports, but future generated formats should also be reviewed.
- **Reproducibility:** the stated startup script is absent, dependency manifests are empty, and there is no automated test suite.
- **Educational correctness:** inaccurate OCR, especially for symbols, subscripts, vectors, or fractions, can make plausible but wrong answers. Every formula needs source linkage and review state.
- **Student privacy:** the target population includes minors. Minimize collected personal data, define retention and access controls, and evaluate applicable child/student privacy obligations before deployment.
- **Multimodal operations:** images, handwriting, voice, and video introduce privacy, latency, cost, and ambiguity risks. External processing must not receive NCERT documents or student data without explicit authorization.

## H. Complexity and dependencies

| Workstream | Complexity | Depends on |
|---|---|---|
| Benchmark reconciliation and test protocol | Medium | Confirmed manifest, completed PCM labels, frozen scorer |
| Formula-review and provenance workflow | Medium–High | Stable extraction record schema, page/crop references |
| Structured curriculum and verified knowledge base | High | Versioned syllabus, verified content, provenance |
| Grounded tutor and retrieval | High | Verified content, retrieval evaluation, citation policy |
| Learning MVP with assessments and progress | High | Content model, deterministic question checking, privacy model |
| Adaptive mastery and recommendations | High | Assessment history, explicit mastery algorithm, validation data |
| Cross-modal tutor | Very High | Stable tutor/session model, image and symbol evaluation, privacy and cost controls |
| Production deployment for students | Very High | Security, child privacy, monitoring, data governance, operations |

Complexity is relative; no calendar estimate is defensible without team size, deployment constraints, and model/provider decisions.

## Environment and repository facts

- `D:\tutor\venv\Scripts\python.exe`: Python 3.13.9; observed packages include PyMuPDF 2.1, pandas 3.1.1, Docling 2.150.0, RapidFuzz 3.14.6, and pytesseract 0.3.13.
- `D:\anaconda\envs\mineru\python.exe`: Python 3.11.18; MinerU 4.2.1 is installed.
- Tesseract exists at `C:\Program Files\Tesseract-OCR\tesseract.exe`, matching the hard-coded path in `run_docling.py`.
- No `start.ps1` was found in the project or `D:\`; run paths in scripts are relative to the project root.
- No `D:\tutor\.git` directory was found.

## Benchmark observations

These are summaries of historical CSVs only. The development-only v2 results are documented separately in [formula_scoring.md](formula_scoring.md).

| Existing report | Rows | Reported mean |
|---|---:|---|
| `bench_docling_dev.csv` | 10 | CER 0.0026; formula score 0.7096 |
| `bench_mineru_dev.csv` | 10 | CER 0.0037; formula score 0.7956 |
| `bench_tesseract_dev.csv` | 10 | CER 0.0022; formula score 0.6873 |
| `bench_pymupdf_dev.csv` | 8 | CER 0.2067; formula score 0.6404 |
| `formulas_mineru.csv` | 26 equations | Similarity 0.9703 |
| `formulas_docling.csv` | 33 equations | Similarity 0.6963 |
| `formulas_tesseract.csv` | 26 equations | Similarity 0.2881 |

The different row counts and scorer implementations prevent treating this table as a final head-to-head result. The high formula similarity is not a verified-equation rate.

## Public research evidence

Research was limited to the public product pages and the Maya public demo, on 2026-11-13. No account was created, access controls were not bypassed, and no product claims about internal models or algorithms were inferred. The Maya demo explicitly identifies itself as client-side mocks; feature behavior in the authenticated product remains unverified.

- [MedIQ analysis](research/mediq_analysis.md)
- [DataCamp analysis](research/datacamp_analysis.md)
- [Maya analysis](research/maya_analysis.md)
- [Competitive research](competitive_research.md)
- [Product requirements](product_requirements.md)
- [System architecture](system_architecture.md)
