# SmartEd development formula diagnosis

The display-only filter in the frozen extraction runner drops MinerU's `equation_inline` spans. The new development audit reads both formula types, retains repeated occurrences, and keeps formula-level geometry where MinerU supplies it. It uses the existing notation-sensitive scorer for one-to-one transcription matching and a separate one-to-one box match at IoU ≥ 0.50 for localization. All processing used local files. The published 15-page benchmark and its 163 transcriptions retain their original protocol and results.

## Saved MinerU output audit

The three saved JSON files report MinerU 4.2.1, standard tier, and OCR mode. For each file, the audit rendered Markdown from that same JSON and compared normalized formula multisets by type and occurrence count. Every occurrence agreed between representations. The historical collector's display-only rule would retain 11 of the 74 candidates.

| Development page | Gold display / inline | JSON display / inline | Display boxes matched | Normalized exact hits |
| --- | ---: | ---: | ---: | ---: |
| Class 11 Chemistry Part 1, PDF p. 161 | 3 / 0 | 6 / 27 | 1 / 3 | 0 / 3 |
| Class 11 Chemistry Part 1, PDF p. 227 | 5 / 1 | 2 / 18 | 2 / 5 | 0 / 6 |
| Class 11 Chemistry Part 2, PDF p. 69 | 1 / 0 | 3 / 18 | 0 / 1 | 0 / 1 |
| **Total** | **9 / 1** | **11 / 63** | **3 / 9** | **0 / 10** |

The 63 inline spans have no independent bounding boxes in the saved JSON, so inline localization is unmeasured. Candidate precision is also unmeasured because the development gold labels cover selected formulas. Normalized exact matching allows specific LaTeX layout variations and can still penalize different encodings of equivalent notation. The counts establish the candidate loss at the extraction step. They do not establish a gain in hand-adjudicated recall.

A fresh local basic-tier run on Chemistry p. 227, using the original PDF page with automatic OCR selection, produced two display candidates and 19 inline spans. The display-only filter would discard all 19. One display candidate matched exactly and both display boxes matched gold regions. The one annotated inline expression missed exact match. Markdown agreed on 20 of the 21 occurrences. The remaining formula used LaTeX alignment ampersands, which the table renderer emitted as `&amp;`. The middle JSON retained the original LaTeX. This run selected native text mode. Its artifacts are under `data/extracted/scientific-formulas-dev-basic-v2/`.

On p. 161, saved Docling output had five formula candidates and localized all three annotated display regions at the same IoU threshold. All three missed normalized exact match. MinerU localized one of the three, and two of its display candidates split the wrapped orbital-order expression. On p. 227, PP-FormulaNet recognized two annotated display expressions from the human boxes at every tested DPI. One had no matching MinerU display box and the other had a matching box but a different transcription. These cases identify different points to inspect in the full-page pipeline.

## PP-FormulaNet gold-crop benchmark

The source guard admitted seven active PCM development pages with 26 existing human-confirmed boxes. The sample contains three Chemistry pages, three Mathematics pages, and one Physics page. Two human-boxed pages from the retired Physics edition were ineligible. All 26 boxes were rendered at each DPI, yielding 78 recognizer inputs. PP-FormulaNet-Plus-M ONNX ran directly on those crops, with no model-supplied localization step. The run retains the model hashes and per-crop strings, exact outcomes, and token similarity.

| Render DPI | Display exact | Inline exact | Overall exact |
| ---: | ---: | ---: | ---: |
| 200 | 5 / 20 | 2 / 6 | 7 / 26 (26.9%) |
| 300 | 4 / 20 | 2 / 6 | 6 / 26 (23.1%) |
| 400 | 4 / 20 | 2 / 6 | 6 / 26 (23.1%) |

Higher DPI did not improve strict transcription on this sample. The results are sensitive to the small, selected set and the strict scorer. Human symbol-level adjudication, a same-crop UniMERNet comparison, and separate chemistry and diagram benchmarks remain open. The existing PCM retrieval comparison already records BM25, MiniLM, and RRF on the same 24 development queries with silver labels. [Hybrid retrieval results](../../reports/hybrid_rrf_v1.md)

## Local artifacts and reproduction

`data/extracted/scientific-formulas-dev-v1/` contains `audit.json`, `recognition.json`, and the offline `review.html`. Each page directory contains a 300-DPI source render, a native glyph and vector record with source hashes, embedded image locations, and the three resolutions of each gold crop. Crop records include the normalized gold rectangle, rendered pixel rectangle, and page image size.

```powershell
$env:MINERU_MODEL_SOURCE = 'local'
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$formulaModel = Join-Path $env:USERPROFILE '.mineru/models/MinerU-4_models_onnx/MFR/pp_formulanet_plus_m'
& .\venv\Scripts\python.exe -B src/extraction/audit_scientific_formulas.py scientific-formulas-dev-next --pp-formulanet-dir $formulaModel
```

Omit `--pp-formulanet-dir` for the saved-output and PDF preservation audit. Use `--mineru-basic 11_Chemistry_1_p227` to also run the local basic tier on that development page. Use a fresh run directory name for each invocation. [Audit runner](../../src/extraction/audit_scientific_formulas.py)
