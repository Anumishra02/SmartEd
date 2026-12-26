# Held-Out Formula Evaluation Readiness

**Status: implementation ready; held-out evaluation not run.** This work adds a guarded evaluation path without changing the frozen protocol, scorer, test gold, development gold, or historical benchmark results.

## Inspected

- `docs/final_protocol_v2.0.md` and its recorded current hash.
- `src/extraction/formula_scoring_v2.py`, `src/extraction/score_formulas_v2.py`, and `src/extraction/type_gold_final.py`.
- Final gold JSON metadata/schema only: 15 complete test files, 163 entries, entry fields `latex`, `type`, `readable`; one empty-equation page. Equation text was not used for development validation.
- Development predictions under `data/sample/tool_out/docling/` and `data/sample/tool_out/mineru/`.
- `docs/formula_scoring.md`, `reports/phase2_benchmark.md`, and the existing hash-suffixed formula summary CSVs.
- The test-draw record and sample/source manifests as metadata only, to implement ID and source-provenance guards.

## Verified prediction and scoring contract

The existing reader output is a JSON array of strings at `{predictions_root}/{reader}/{page_id}.formulas.json`; this format was verified on development outputs. The frozen scorer is `formula_scoring_v2.score_formula_page(gold_formulas, candidates)`. It normalizes formulas and performs one-to-one exact multiset matching; duplicate gold entries remain separate and require separate candidate instances. `score_formulas_v2.py` remains development-only and was not changed.

The prior development report remains intact: Docling scored 9/9 pages, 33 gold equations, 42 candidates, and 4 exact matches; MinerU scored 7/9 pages, 26 gold equations, 141 candidates, and 8 exact matches. These historical results were not regenerated or overwritten.

## Implementation added

- `src/extraction/final_formula_evaluation_v2.py`
  - `freeze` hashes all final gold JSON files and the protocol after an explicit gold-typed confirmation. It reads no predictions.
  - `prepare` requires the matching freeze record before it opens test predictions. It checks the 15 IDs against the frozen draw, checks `test`/`not_inspected_test` and active-source metadata, checks gold hashes, requires both Docling and MinerU, and refuses the old dev prediction folder.
  - It creates separate human and precision CSVs, local HTML sheets with KaTeX rendering and CSV export, and run metadata containing timestamp, code/scorer/protocol hashes, gold and source hashes, prediction hashes, and seeds. The CSV has one row per `(reader, gold equation)`; generated IDs use the stable gold-list position because final gold entries have no stored equation ID. Empty-equation pages remain in per-page output with a zero denominator.
  - `score` accepts the completed `*_filled.csv` exports, validates the allowed labels and `error_type` for `wrong`, checks immutable gold/candidate columns against run hashes, and writes separate aggregate JSON and per-page CSV. It calculates the protocol's human recall and Wilson intervals, display/inline split, error counts, normalized-match recall, agreement and kappa, and sampled precision with Wilson intervals. Zero-denominator metrics and undefined kappa remain null.
- `tests/test_final_formula_evaluation_v2.py`
  - Focused synthetic coverage for exact, wrong, missing candidates, duplicate gold, empty equation pages, invalid/empty LaTeX, schema validation, deterministic sampling, and separate results output.

The runner does not render images or read PDFs. The HTML references local images at `data/sample/images/{page_id}.png`; ensure hash-guarded local page renders are available there before human review. The only network references in the HTML are pinned KaTeX assets.

## Development-only validation

The new runner prepared a temporary run from the seven dev pages with both readers present. Temporary artifacts were removed at process exit.

| Reader | Pages | Gold equations | Candidates | Exact matches | Automatic normalized recall |
|---|---:|---:|---:|---:|---:|
| Docling | 7 | 26 | 31 | 2 | 0.076923 |
| MinerU | 7 | 26 | 141 | 8 | 0.307692 |

This is a common-coverage development subset, not a human correctness result. The synthetic tests separately exercised the no-candidate `not_found` case and a zero-equation page. Validation command:

```powershell
.\venv\Scripts\python.exe -m pytest -p no:cacheprovider tests\test_final_formula_evaluation_v2.py tests\test_formula_scoring_v2.py -q
```

Result: **15 passed, 3 subtests passed**. `py_compile` passed. No package was installed.

## Protocol and integrity

- Current protocol SHA-256: `9004031bc8dc21c59246733bfe452007451c8dd956501ba298c0b5e6c02bdfd0`, matching `reports/final_protocol_v2.0_retrieval.sha256`.
- Frozen scorer SHA-256 remains `a0b6e7759bd87b0f5db1d332b3df5a91d8b2ca1d81c483477450615df1e6b182`.
- The code enforces the current protocol hash and scorer hash at preparation/scoring time. It does not change scorer behavior or add boxes.
- Current aggregate SHA-256 over the 15 final gold files (filename and file hash pairs, sorted): `b47f5145fd2a349aea52d776662448e886fff9ab403a97cdeabe1cf6f115f149`.
- No test PDF or image was opened, rendered, decoded, or inspected. No OCR, extraction reader, retrieval, or held-out scoring was run. Final gold was inspected only for structural metadata and was not used in tuning or validation.

## Files created

- `src/extraction/final_formula_evaluation_v2.py`
- `tests/test_final_formula_evaluation_v2.py`
- This report.

No existing reports were overwritten. The frozen protocol, scorer, gold annotations, dev gold, and historical results were not modified.

## Remaining manual steps and exact commands

1. Confirm the gold transcription is final, then freeze it before producing/opening test reader outputs:

   ```powershell
   .\venv\Scripts\python.exe .\src\extraction\final_formula_evaluation_v2.py freeze --confirm-gold-typed --output-file .\reports\gold_final_freeze_2026-11-20.json
   ```

2. Run the already-approved local Docling and MinerU pipeline on the frozen test pages only after that hash file exists. Save outputs in a new root, with `{reader}\{page_id}.formulas.json` arrays. Complete the PDF source hash guard in that reader pipeline. Make the corresponding local page images available under `data\sample\images\` for the HTML review.

3. Prepare review sheets; this command refuses to overwrite an existing run:

   ```powershell
   .\venv\Scripts\python.exe .\src\extraction\final_formula_evaluation_v2.py prepare --split test --gold-freeze .\reports\gold_final_freeze_2026-11-20.json --predictions-root .\data\sample\tool_out_final --output-dir .\reports\heldout_formula_eval_2026-11-20
   ```

4. Open both local HTML sheets, label every equation and sampled candidate, and save their CSV exports into the run directory as `human_adjudication_filled.csv` and `precision_adjudication_filled.csv`. The scorer rejects incomplete labels, unsupported outcomes, changed gold/candidate fields, and missing `error_type` values for `wrong`.

5. Only after adjudication is complete, calculate and save results:

   ```powershell
   .\venv\Scripts\python.exe .\src\extraction\final_formula_evaluation_v2.py score --run-dir .\reports\heldout_formula_eval_2026-11-20
   ```

The remaining blocker is the human confirmation and adjudication, plus availability of local page renders and provenance-guarded test reader outputs. No held-out metric exists yet.
