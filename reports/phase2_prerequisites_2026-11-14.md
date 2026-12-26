# Phase 2 prerequisite work log — 2026-11-14

## Completed

- Visually rechecked p162 using the saved 500 DPI crop. Both `PQ` marks are arrows; no gold correction was made.
- Classified all 33 dev equations from original source-PDF page renders. The review record and page images are in `data/sample/evidence/`. Totals: 26 display, 7 inline. Only `equation_types` changed in the corresponding `gold_v2` files; equation LaTeX is unchanged.
- `mineru-kit parse --help` exposes local `middle_json` output. Three Chemistry dev pages were parsed without `--remote`, into `data/sample/tool_out/mineru_kit_chemistry/`:
  - `11_Chemistry_1_p161` — `parse_mode=ocr`, local ONNX layout/OCR plus llama.cpp VLM, 197 s reported inference time.
  - `11_Chemistry_1_p227` — `parse_mode=txt`, local ONNX layout/OCR plus llama.cpp VLM, 122.8 s.
  - `11_Chemistry_2_p69` — `parse_mode=ocr`, local ONNX layout/OCR plus llama.cpp VLM, 124.3 s.
- Those middle-JSON outputs include normalized page block boxes. Overlay images were inspected for all three pages and saved under `data/sample/evidence/mineru_kit_chemistry_box_overlays_150dpi/`. These are MinerU-kit boxes, not Docling boxes, and the reader must stay distinct from historical `mineru` scores and any future `mineru_onnx` run.
- Created separate dev-only CDM pair files: 19 positive audit pairs, 19 below-0.60 negative candidates with blank human labels, and 4 metric fixtures. Raw and cleaned sets are separate under `export/` and `export/cdm_cleaned/`.
- Added fixed cleanup code and a versioned CDM protocol v1.1. No CDM score has been run.
- Added a dev-only Docling provenance runner and updated the human box UI to fall back to manifest source PDFs, store normalized top-left coordinates, and avoid displaying reader boxes.

## Incomplete / errors

- CDM was not executed; no Colab runtime is connected. The pair files are ready for that validation, but there are no CDM results or environment-version capture yet.
- Docling provenance extraction did not complete. Two dev-only attempts (first over the dev set, then over three selected pages) loaded models and consumed several minutes of CPU without writing a page output. Both were stopped. `tool_out/docling_v2/` has no formula-coordinate records, and no Docling overlays were drawn. The runner is retained at `src/extraction/run_docling_v2.py` for a later targeted run.
- MinerU's local command required access to the local model lock in `%USERPROFILE%\.mineru`; the sandbox attempt failed with `WinError 5`. The successful retries used no remote flag or URL. The 4.1 GB GPU did not meet the runtime's 6 GB threshold, so all three parses ran on CPU.
- `run_formula_pipeline.py` and the separate PP-FormulaNet prototype are absent from this checkout. The existing local MinerU-kit parses use its hybrid VLM pipeline, not that proposed `mineru_onnx` reader.
- Gold boxes remain empty by design. The user must draw them with reader boxes hidden. No one-to-one detection metrics or reading CDM scores can be reported until gold boxes and Docling coordinates are available.

## Isolation

All label, pair-generation, and parse commands were restricted to dev page IDs. No test predictions or labels were opened, no test set was drawn, and no NCERT files were uploaded. Scorer files were not changed.
