# Phase 1 — New Physics Class 11 Part 1 Source Quality Gate

**Dataset version:** `phase1-2026-11-14`  
**Scope:** The user-selected `D:\tutor` PDF only. Phase 2 was not started.

## Objective

Measure page-level native-text health for the selected 234-page Physics PDF, compare native extraction with local raster OCR on paired development pages, map development gold page IDs using printed page numbers, and save four mapped pages locally for human inspection.

## Inputs and provenance

- Source: `data/raw_pdfs/NCERT-Class-11-Physics-Part-1.pdf`
- Source document ID: `ncert-class-11-physics-part-1`
- Source edition: **unverified**. The user selected this copy; the different same-named PDF in `D:\rea\tutor` remains a provenance risk.
- Source SHA-256: `8f572fb02e5865b18d219639e548a17a222817c0f35834b833828393666c46b1` (matches Phase 0 inventory).
- Full document inventory: [`data/inventory/phase0-2026-11-14/document_inventory.csv`](../data/inventory/phase0-2026-11-14/document_inventory.csv)
- Development page IDs/split metadata came from `data/sample/manifest.csv`. No gold JSON or annotation content was opened. Four Physics Part 1 test-split rows were excluded.
- Existing `data/extracted/pages.jsonl` samples, `data/sample/flat/`, prior Tesseract output, and extraction scripts were inspected but not reused as measured outputs: the stored outputs lack sufficient input-hash provenance for a fair comparison with this selected PDF.

## Method and configuration

- Native text: PyMuPDF `get_text("text")` on all PDF pages.
- Common-word rate: existing ten-word method (`the`, `and`, `of`, `is`, `to`, `in`, `that`, `are`, `for`, `with`), denominator = `[A-Za-z]+` tokens.
- Known-word method: existing `page_quality_v2.py` tokenizer `[A-Za-z]{3,}`, vocabulary words seen at least three times. To keep Biology out of scope, vocabulary was built from the current Class 12 Physics Parts 1 and 2 and Class 12 Chemistry Part 1 PDFs (560 pages total; vocabulary size 3,771). Their hashes and edition status are recorded in `data/extracted/phase1-2026-11-14/run_metadata.json`.
- Mixed-case rate: existing `\b[a-z]+[A-Z][A-Za-z]*\b` pattern, divided by `[A-Za-z]{3,}` tokens.
- Existing v2 page heuristic retained for reporting: fewer than 25 words -> `formula_or_short`; otherwise known-word rate below 0.60 or mixed-case rate above 0.03 -> `bad`; otherwise `good`. These are automatic triage labels, not truth.
- OCR: local Tesseract CLI `5.4.0.20240606`, English, `--psm 3`; rasterized at 200 DPI. Native and OCR outputs use the same PDF pages. All eight available Class 11 Physics Part 1 development pages were compared.
- No random sampling, network, remote OCR, external upload, or gold-based matching was used.

## Printed-page mapping and saved images

The eight development manifest pages were mapped by the visible printed header. For these pages, PDF page index (1-based) = printed page + 4. All eight mapping previews showed the expected printed number; mapping status is `high_auto_accepted_pending_human_review`, not human-verified.

| Sample ID | Printed page | PDF page | Image saved for inspection |
|---|---:|---:|---|
| `11_Physics_1_p42` | 42 | 46 | [PNG](../data/sample/images/phase1-2026-11-14/ncert11_physics1_printed_p042_pdf_p046.png) |
| `11_Physics_1_p54` | 54 | 58 | [PNG](../data/sample/images/phase1-2026-11-14/ncert11_physics1_printed_p054_pdf_p058.png) |
| `11_Physics_1_p62` | 62 | 66 | [PNG](../data/sample/images/phase1-2026-11-14/ncert11_physics1_printed_p062_pdf_p066.png) |
| `11_Physics_1_p88` | 88 | 92 | Not selected for image retention |
| `11_Physics_1_p138` | 138 | 142 | Not selected for image retention |
| `11_Physics_1_p170` | 170 | 174 | [PNG](../data/sample/images/phase1-2026-11-14/ncert11_physics1_printed_p170_pdf_p174.png) |
| `11_Physics_1_p218` | 218 | 222 | Not selected for image retention |
| `11_Physics_1_p228` | 228 | 232 | Not selected for image retention |

The saved PNGs are 200-DPI local renders. Their SHA-256 values are in [`physics11_p1_dev_page_mapping.csv`](../data/extracted/phase1-2026-11-14/physics11_p1_dev_page_mapping.csv). Human review remains pending. Numeric-only footer OCR was not reliable for mapping; the printed headers were identified from local rendered previews. The page 228 header is on the right in the answers section.

## Measured native-text results

All denominators below are 234 PDF pages.

| Measure | Result |
|---|---:|
| Pages with more than 50 non-space extracted characters | 227/234 |
| Mean / median non-space characters | 3,310 / 3,368 |
| Mean / median ASCII word tokens | 28.65 / 0 |
| Mean / median common-word rate | 0.0189 / 0 |
| Pages with common-word rate below 0.08 | 216/234 (92.3%) |
| Mean / median known-word rate | 0.0955 / 0 |
| Pages with known-word rate below 0.60 | 209/234 (89.3%) |
| Pages with mixed-case rate above 0.03 | 0/234 |

Existing heuristic status counts:

```text
formula_or_short 216/234 (92.3%)  ######################
good              18/234 ( 7.7%)  ##
bad                0/234 ( 0.0%)
```

`good`/`bad` labels are not correctness results. Many pages with long extracted strings produced few or no ASCII word tokens; the mixed-case rate of zero is therefore not evidence of healthy text.

## Paired native versus OCR results

Eight development pages; test pages excluded. Native/OCR word-token totals were **5 / 1,634** across those pages. Rates are lexical diagnostics only, not text or mathematical correctness.

| Printed page (PDF page) | Native/OCR words | Native/OCR common-word rate | Native/OCR known-word rate |
|---|---:|---:|---:|
| 42 (46) | 0 / 390 | 0.000 / 0.261 | 0.000 / 0.969 |
| 54 (58) | 0 / 84 | 0.000 / 0.239 | 0.000 / 0.917 |
| 62 (66) | 5 / 143 | 0.000 / 0.207 | 1.000 / 0.825 |
| 88 (92) | 0 / 233 | 0.000 / 0.236 | 0.000 / 0.871 |
| 138 (142) | 0 / 178 | 0.000 / 0.264 | 0.000 / 0.809 |
| 170 (174) | 0 / 318 | 0.000 / 0.244 | 0.000 / 0.912 |
| 218 (222) | 0 / 44 | 0.000 / 0.057 | 0.000 / 0.682 |
| 228 (232) | 0 / 244 | 0.000 / 0.237 | 0.000 / 0.832 |

The page 62 native known-word rate is based on only five tokens and should not be read as a reliable page-quality result. Across the eight-page sample, mean OCR known-word rate was 0.8521 and mean OCR common-word rate 0.2181. This supports a strong native-text corruption signal and a more word-like OCR output on these pages; it does **not** show OCR correctness or formula fidelity.

## Files created

- `reports/new_physics_gate.md`
- [`docs/plan_status.md`](../docs/plan_status.md)
- Versioned outputs in `data/extracted/phase1-2026-11-14/`:
  - `physics11_p1_native_page_quality.csv` (234 per-page rows)
  - `physics11_p1_dev_page_mapping.csv` (8 dev mappings and saved-image hashes)
  - `physics11_p1_native_vs_ocr_dev.csv` (8 paired dev pages)
  - `run_metadata.json` (input and vocabulary-source hashes, versions, configuration, timestamps)
  - `page_failures.csv` and `page_failures.log` (zero page failures)
  - `physics11_p1_native_vs_ocr_dev_pilot4.csv` and `run_metadata_pilot4.json` preserve the initial four-page OCR pass.
- Four mapped 200-DPI PNGs under `data/sample/images/phase1-2026-11-14/`.

## Commands and actual execution notes

```powershell
& 'C:\Program Files\Tesseract-OCR\tesseract.exe' --version
& 'D:\tutor\venv\Scripts\python.exe' -
```

The Python process was supplied as a PowerShell here-string. It hashed and validated the selected input; scanned pages with PyMuPDF; created the restricted non-Biology vocabulary; wrote per-page and mapping CSVs; rendered four PNGs; and invoked Tesseract with `stdin stdout --psm 3 -l eng` on the same 200-DPI raster for each of the eight dev pages. Exact parameters and timestamps are in `run_metadata.json`. No source code or protected file was changed.

Actual printed results: 234 native pages, 227 pages over 50 non-space characters, zero page-processing failures, 8 dev mappings, 8 paired OCR rows, 4 retained images, Tesseract `5.4.0.20240606`, PyMuPDF `2.1`, Python `3.13.9`.

Execution issues were retained rather than hidden:

- The first top-span diagnostic could not print a Unicode glyph under the Windows `cp1252` console; it was rerun with escaped output.
- Numeric-only OCR on page-number crops was unreliable, so it was not used as mapping evidence.
- The expanded OCR run wrote all eight result rows but its metadata update initially referenced the archived pilot metadata path. The four-page pilot was preserved, the eight-row CSV was checked, and the final run metadata was reconstructed and validated. No original or historical project file was overwritten.
- A summary-print formatting error was corrected; it did not alter generated results.

## Three major risks

1. **Edition risk:** The selected PDF is not formally edition-identified, and its same-named counterpart differs in bytes and hash.
2. **Native text risk:** 216/234 pages fall into the existing `formula_or_short` heuristic category; extraction strings often contain no ASCII words.
3. **OCR correctness risk:** The lexical OCR signals are promising but based on eight dev pages without human labels. OCR may still corrupt symbols, formulas, reading order, tables, or diagrams.

## Limitations and not tested

- No human has reviewed the four saved images or accepted/rejected the mappings; all mapping statuses remain automatic.
- OCR comparison was limited to the eight development pages, not all 234 pages. Test pages and all test-gold content were excluded.
- No OCR text was compared with human-transcribed text or gold excerpts. No character error rate, formula accuracy, semantic correctness, or image/diagram quality was measured.
- Docling and MinerU were not rerun; historical outputs were not treated as paired evidence because their source hashes were unavailable.
- No code changed and no tests were run. Per-page processing failures: 0/234 native pages and 0/8 OCR pages.
- `source_edition` remains `unverified`; this gate does not establish that the PDF is the intended NCERT edition.

## Remaining decisions and recommendation

- Human-review the four saved page images and confirm the printed-page mapping, especially the page 228 answers-page header.
- Confirm formal edition provenance before interpreting downstream comparisons.
- **Recommendation:** after approval, Phase 2 may compare readers on the eight mapped development pages only, all using this exact source PDF hash and the same page mapping. Keep test pages excluded and do not describe OCR/parser success as mathematical correctness.
