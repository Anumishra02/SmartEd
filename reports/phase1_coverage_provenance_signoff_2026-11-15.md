# Phase 1 Coverage and Provenance Sign-off

**Audit date:** 2026-11-15 (Asia/Calcutta)  
**Scope:** Source manifest integrity and full-book native text extraction only. No held-out content was used for annotation or scoring.

## A. Executive summary

**Sign-off: PASS — Phase 1 coverage and provenance are accepted.** The 15-row source manifest has 11 active PCM PDFs and four non-active records. Each active PDF exists and passes the registered SHA-256 guard. The extracted JSONL contains 2,211 valid records, each traceable by the exact manifest path in `source_pdf`, `source_sha256`, and `edition`. All pages meeting the existing `len(page.get_text().strip()) >= 50` rule appear exactly once; every other physical page is accounted for by that filter.

Text quality not assessed.

This sign-off validates source selection, integrity, provenance, and page coverage. It does not certify semantic correctness of extracted textbook text, formulas, figures, or tables. A later heuristic triage is recorded separately in [`text_health_v1.csv`](text_health_v1.csv); it does not validate text correctness. The 50-character filter can exclude short but meaningful pages.

## B. Source manifest audit

| Manifest status | Records |
|---|---:|
| `active` | 11 |
| `frozen_evidence` | 1 |
| `archive_only` | 1 |
| `out_of_scope` | 2 |
| **Total** | **15** |

All 11 active source paths exist, passed `verify_source_pdf()` against the manifest SHA-256, and belong to the six intended class/subject combinations: Class 11 and 12 Physics, Chemistry, and Mathematics. No duplicate active paths were found. The manifest records edition, path, and hash but does not have class, subject, or part columns; the existing output identity fields are derived from the corresponding NCERT filenames.

The active Class 11 Physics Part 1 is `new_143p`, with 143 physical pages and SHA-256 `224e6b4e21c5701c84fdccab885b0e15d212509b73e3720c7fd64d6716928be8`. The 234-page `old_234p` source is `frozen_evidence`; its archived copy is `archive_only`. Neither is active as the old edition, and no old Physics Part 1 records appear in the output. Both Biology records remain `out_of_scope`.

## C. Per-PDF extraction report

“Missing” counts pages meeting the 50-character rule that have no JSONL record. “Duplicates” counts repeated records for a source PDF and physical page. All pages are physical PDF pages numbered from 1.

| Class | Subject | Part | Edition | Source filename | Source SHA-256 | Physical pages | Extracted | Skipped (<50 chars) | Missing | Duplicates | Status |
|---:|---|---:|---|---|---|---:|---:|---:|---:|---:|---|
| 11 | Chemistry | 1 | `reprint_2026-27` | `NCERT-Class-11-Chemistry-Part-1.pdf` | `2be61c95e3c4726f9345418f2783415b26c799296c84d79614728e4273bf92e0` | 252 | 246 | 6 | 0 | 0 | PASS |
| 11 | Chemistry | 2 | `reprint_2026-27` | `NCERT-Class-11-Chemistry-Part-2.pdf` | `537e2957f36eba5a198f40d9e656c5b4abb9d636c20eff71bb5e938c084031bb` | 108 | 105 | 3 | 0 | 0 | PASS |
| 11 | Mathematics | 1 | `reprint_2026-27` | `NCERT-Class-11-Math.pdf` | `c4e8d9160bafc4e55029483e2110e1cd3463600298ab748fc0aa434890c01cdc` | 376 | 373 | 3 | 0 | 0 | PASS |
| 11 | Physics | 2 | `reprint_2026-27` | `NCERT-Class-11-Physics-Part-2.pdf` | `2bc5f2f38c6755164a14e899358a20d219331cf1587be8b17227f5e944b24f65` | 164 | 160 | 4 | 0 | 0 | PASS |
| 12 | Chemistry | 1 | `reprint_2026-27` | `NCERT-Class-12-Chemistry-Part-1.pdf` | `5834a598500406f45b4087c33e9b7769138885646061a68c3e9a90869ed8e5a7` | 172 | 167 | 5 | 0 | 0 | PASS |
| 12 | Chemistry | 2 | `reprint_2026-27` | `NCERT-Class-12-Chemistry-Part-2.pdf` | `52a83f64c338396574f31f043aa98623faa901651463b1c144f42dd25dc8749b` | 164 | 160 | 4 | 0 | 0 | PASS |
| 12 | Mathematics | 1 | `reprint_2026-27` | `NCERT-Class-12-Math-Part-1.pdf` | `55ada3f6f46e75b89c7f8813ba50ed17607c2b0f9e916e54057ce201da913d50` | 236 | 233 | 3 | 0 | 0 | PASS |
| 12 | Mathematics | 2 | `reprint_2026-27` | `NCERT-Class-12-Math-Part-2.pdf` | `613107f5aadbf86dc906048c4de46c478db2f3461f5c620ddcf060a77a223b17` | 248 | 245 | 3 | 0 | 0 | PASS |
| 12 | Physics | 1 | `reprint_2026-27` | `NCERT-Class-12-Physics-Part-1.pdf` | `b526a034493d3babd9d618426bd28533bd883c9ee56af7ff4a2c44cfc6235e64` | 236 | 234 | 2 | 0 | 0 | PASS |
| 12 | Physics | 2 | `reprint_2026-27` | `NCERT-Class-12-Physics-Part-2.pdf` | `1773fd08fa0d72b92078e06353b2d568725f61396d780ba52dd19d2d9f2d5a4f` | 152 | 145 | 7 | 0 | 0 | PASS |
| 11 | Physics | 1 | `new_143p` | `NCERT-Class-11-Physics-Part-1_143p.pdf` | `224e6b4e21c5701c84fdccab885b0e15d212509b73e3720c7fd64d6716928be8` | 143 | 143 | 0 | 0 | 0 | PASS |
| **Total** |  |  |  | **11 active PDFs** |  | **2,251** | **2,211** | **40** | **0** | **0** | **PASS** |

The physical page counts agree with the active manifest `page_count` values. For every source, the JSONL page set exactly equals the independently recomputed set of pages passing the 50-character filter. No eligible page is missing, no duplicate page is present, and there are no unexpected or out-of-range page numbers.

## D. JSONL integrity

| Check | Result |
|---|---:|
| Non-empty records | 2,211 |
| Invalid JSON records | 0 |
| Missing required fields (`class`, `subject`, `part`, `page`, `text`, `edition`, `source_pdf`, `source_sha256`) | 0 |
| Missing source provenance | 0 |
| Invalid page values | 0 |
| Unknown source records | 0 |
| Inactive source records | 0 |
| Duplicate source/page pairs | 0 |

The actual provenance keys are **`source_pdf`** and **`source_sha256`**; the audit did not expect `source_path` or `sha256`. The exact manifest-relative path, source hash, and edition together map each record to exactly one active manifest source. This is sufficient to identify the source PDF and edition unambiguously. Every record also has non-empty extracted text and the expected class, subject, and part identity.

## E. Edition separation

All 143 extracted Class 11 Physics Part 1 records map to `data/raw_pdfs_new/NCERT-Class-11-Physics-Part-1_143p.pdf`, edition `new_143p`, and the registered hash above. Their physical page numbers are within 1–143. There are zero records with edition `old_234p` and zero records tied to the frozen old path or archived path. The editions remain separated.

## F. Preservation and reproducibility

| Output | SHA-256 |
|---|---|
| `data/extracted/pages_manifest_v1.jsonl` | `92138f4b8c877746c75cffe2e4fda67cc2514b2f7c20edd79494d7b8d609884f` |
| Existing `data/extracted/pages.jsonl` | `82c4a0830f75c81e5496436335dea811b41fd2a6f1e60c16ce5dc890e134d5ea` |

The existing output hash matches the value recorded before this audit. Neither output was overwritten. All active raw PDF hashes still match the manifest. This audit did not modify raw PDFs, gold annotations, or benchmark outputs.

The extraction is deterministic for unchanged manifest order, source hashes, PyMuPDF version, and extraction code: rows follow manifest order and physical page order, and text is serialized as UTF-8 JSONL without random sampling. No production extraction rerun was performed; the existing output was checked against independently recomputed per-page filter eligibility and source provenance.

## G. Tests and commands

Executed with the requested project interpreter, `D:\tutor\venv\Scripts\python.exe`:

- `& 'D:\tutor\venv\Scripts\python.exe' -m pytest -p no:cacheprovider tests/test_extract_text_manifest.py -q` — **6 passed**.
- `& 'D:\tutor\venv\Scripts\python.exe' -m py_compile src/extraction/extract_text.py src/extraction/pdf_source_guard.py tests/test_extract_text_manifest.py` — **passed**.
- Read-only manifest/source audit using `verify_source_pdf()` and PyMuPDF — **11/11 active sources verified**; all source page counts and eligible-page counts computed.
- JSONL integrity and coverage audit — **2,211 records valid; 0 invalid, missing, inactive, unknown, duplicate, or out-of-range records; 0 eligible pages missing**.

The six focused tests cover manifest source selection, active-only filtering (including new Physics and inactive old Physics/Biology), missing sources, duplicate paths, hash mismatch failure, output overwrite protection, provenance, physical page numbering, Unicode preservation, and the 50-character filter.

## H. Outstanding issues and limitations

- Native-text coverage is complete under the filter, but this audit does not establish semantic correctness of extracted text or formulas.
- The 50-character rule skips 40 physical pages. This is fully accounted for and unchanged; some short pages may still contain useful content.
- The manifest has no explicit class, subject, or part columns. Those identity fields are derived from the established NCERT filename convention, while edition/path/hash come directly from the manifest.
- Reproducibility was assessed from implementation order, hashes, and page-level coverage; no second full extraction was run.
- Downstream formula, figure, table, and knowledge representation extraction has not been started by this audit.

## I. Sign-off decision

**PASS: Phase 1 coverage and provenance are accepted.** This decision applies to active-source selection, source integrity, record schema/provenance, edition separation, and page coverage. Text-quality triage and content-specific human review remain separate gates before model use.

## Recommended next phase (not started)

### Phase 2: Multimodal document intelligence

1. Evaluate formula and equation extraction.
2. Evaluate figure and diagram extraction.
3. Evaluate table extraction.
4. Preserve bounding boxes and physical page provenance.
5. Define versioned structured extraction records.
6. Use human review and gold annotation on approved development data.
7. Run development-only evaluation while the pipeline is changing.
8. Evaluate held-out test data only after the pipeline and evaluation protocol are frozen.

Use the existing Docling, MinerU, PyMuPDF, and annotation infrastructure where appropriate. Select no parser based on unverified claims or incomplete samples. No Phase 2 work was performed as part of this sign-off.
