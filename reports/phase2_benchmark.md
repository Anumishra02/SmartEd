# Phase 2 — Development Benchmark Reconciliation

**Status: development run complete; human-review gate pending.** Docling and MinerU both produced outputs for all eight approved development pages. Do not start Phase 3 until page mapping and candidate review are completed and separately approved.

## Objective

Reconcile Docling and MinerU on the same correctly mapped Physics Class 11 Part 1 development pages, preserving the frozen v2 matching contract and excluding the test split.

## Scope and provenance

- Source document ID: `ncert-class-11-physics-part-1`.
- Selected PDF SHA-256: `8f572fb02e5865b18d219639e548a17a222817c0f35834b833828393666c46b1`.
- Source edition: **unverified**.
- Development pages: printed pages 42, 54, 62, 88, 138, 170, 218, 228; mapped PDF pages 46, 58, 66, 92, 142, 174, 222, 232.
- Mapping status remains `high_auto_accepted_pending_human_review`; none of the mappings has been human-reviewed.
- Eight one-page, 200-DPI, textless PDFs were generated from that source hash. Their individual hashes and mapping provenance are in [phase2_inputs.csv](../data/extracted/phase2-2026-11-14/phase2_inputs.csv).
- Only the eight approved development gold files were copied into the isolated scoring workspace. No test-gold content was copied, read, hashed, or scored.

## Files inspected

- Existing Docling runner, MinerU collector, v2 scorer, and normalizer under `src/extraction/`.
- Phase 1 mapping and manifest metadata.
- The eight mapped development gold files only.
- Local MinerU model readiness and cached Docling runtime.

## Files created

- This report and [updated plan status](../docs/plan_status.md).
- Isolated inputs, dev-only gold copies, and provenance: [Phase 2 output directory](../data/extracted/phase2-2026-11-14/).
- [Per-page metrics and coverage summary](../data/extracted/phase2-2026-11-14/evaluation/), the [unlabeled candidate-review sample](../data/extracted/phase2-2026-11-14/evaluation/human_precision_review.csv), and the [Docling event log](../data/extracted/phase2-2026-11-14/docling_events.csv).
- Updated [Docling page status](../data/extracted/phase2-2026-11-14/docling_page_status.csv), [candidate profile](../data/extracted/phase2-2026-11-14/docling_candidate_profile.csv), and [formula-page evaluation status](../data/extracted/phase2-2026-11-14/formula_page_evaluation_status.csv).
- Frozen-scorer outputs are in the isolated workspace's [reports directory](../data/extracted/phase2-2026-11-14/score_workspace/reports/); they were not copied over existing project reports.
- [MinerU page status](../data/extracted/phase2-2026-11-14/mineru_page_status.csv), [model readiness](../data/extracted/phase2-2026-11-14/mineru_model_readiness.csv), and [legacy MinerU exclusions](../data/extracted/phase2-2026-11-14/legacy_mineru_exclusions.csv).
- An isolated runner and its tests under `data/extracted/phase2-2026-11-14/score_workspace/`; original extraction and scoring sources were not edited.

## Commands executed

Commands ran locally from PowerShell; document inputs remained offline.

```powershell
$py='D:\tutor\venv\Scripts\python.exe'
& $py -m py_compile 'D:\tutor\data\extracted\phase2-2026-11-14\score_workspace\src\extraction\run_docling_phase2.py'
Set-Location 'D:\tutor'
& $py -m unittest discover -s tests -p 'test_formula_scoring_v2.py' -v
```

Scoring and evaluation ran from the isolated development-only workspace:

```powershell
Set-Location 'D:\tutor\data\extracted\phase2-2026-11-14\score_workspace'
& $py src\extraction\score_formulas_v2.py docling
& $py src\extraction\score_formulas_v2.py mineru
& $py src\extraction\phase2_evaluate.py
```

The isolated workspace tests (14), frozen scorer tests (9), and tagged LaTeX normalization tests (4) passed.

Docling was launched with both model-hub offline flags:

```powershell
$env:HF_HUB_OFFLINE='1'
$env:TRANSFORMERS_OFFLINE='1'
& 'D:\tutor\venv\Scripts\python.exe' 'D:\tutor\data\extracted\phase2-2026-11-14\score_workspace\src\extraction\run_docling_phase2.py'
```

The initial Docling attempt was stopped after one page when runtime was unusually long and available physical memory fell to 0.58 GB. After the runner was hardened for resumability and input validation, offline execution resumed: three previously completed pages were verified from cache and the remaining five completed without failures. The final event log records all eight pages and 30 formula items. Extraction settings were unchanged.

The runner and its tests were validated with:

```powershell
$py='D:\tutor\venv\Scripts\python.exe'
& $py -m py_compile 'D:\tutor\data\extracted\phase2-2026-11-14\score_workspace\src\extraction\run_docling_phase2.py' 'D:\tutor\data\extracted\phase2-2026-11-14\score_workspace\tests\test_run_docling_phase2.py'
Set-Location 'D:\tutor\data\extracted\phase2-2026-11-14\score_workspace'
& $py -m unittest discover -s tests -p 'test_run_docling_phase2.py' -v
```

MinerU model readiness was checked before the authorized targeted download; afterward the local basic-tier ONNX bundle verified successfully. Parsing used the approved eight development PDFs only, with remote mode omitted and both offline flags set:

```powershell
D:\tutor\venv\Scripts\mineru-kit.exe models verify --tier basic
D:\tutor\venv\Scripts\mineru-kit.exe models verify --tier standard
mineru-kit parse <p42-flat.pdf> --output <mineru_raw> --tier basic --ocr-mode ocr --format markdown
mineru-kit parse <remaining-seven-flat-pdfs> --output <mineru_raw> --tier basic --ocr-mode ocr --format markdown
```

Input preparation used a PowerShell Python here-string piped to `D:\tutor\venv\Scripts\python.exe -`. It verified the selected source hash, rendered the eight mapped pages, checked each output was a single-page textless PDF, and copied only the eight dev annotations. Per-page inputs, hashes, configuration, and results are preserved in the versioned output directory.

## Software versions

| Component | Version / state |
|---|---|
| Python | 3.13.9 |
| PyMuPDF | 2.1 |
| Docling | 2.150.0 |
| MinerU | 4.2.1 |
| RapidFuzz | 3.14.6 |
| Tesseract | 5.4.0.20240606 |
| MinerU backend | ONNX bundle verified; standard-tier GGUF bundle present |
| Execution | Local CPU, offline; Docling and MinerU each completed all eight development pages |

## Actual results

### Edition-specific result rows

| Edition / role | Source SHA-256 | Development result | Interpretation |
|---|---|---|---|
| `old_234p` — **corrupted-text-layer stress test** | `8f572fb02e5865b18d219639e548a17a222817c0f35834b833828393666c46b1` | Historical paired run: Docling normalized 1/7; MinerU 0/7 | Kept separate from the 143-page edition. This is a stress-test result on the old source, not a merged or edition-comparative estimate; source mapping, gold completeness, and human candidate review remain limitations. |

The new 143-page edition is a separate sample and has no reader results yet. Do not combine its eventual results with this `old_234p` stress-test row.

| Measure | Result | Denominator / interpretation |
|---|---:|---|
| Correctly mapped inputs prepared | 8 | 8 approved development pages; one selected PDF hash |
| Reader outputs completed | 8/8 each | Same eight correctly mapped development inputs; all 8 pages are paired |
| Docling formula items | 30 | 12 on the two formula-gold pages; 18 on the six pages without formula annotations |
| MinerU formula candidates | 126 | 54 on the two formula-gold pages; 72 on the six pages without formula annotations |
| Formula-labeled pages with output | 2/2 each | Printed p.54 has 2 annotated equations; p.170 has 5 |
| Normalized one-to-one matches | Docling 1/7; MinerU 0/7 | 1/7 normalized recall for Docling; 0/7 for MinerU |
| Raw exact matches | 0 each | Docling's one normalized match depends on the frozen normalizer |
| Normalized duplicate candidates | Docling 0/30; MinerU 5/126 | Across all eight pages |
| MinerU display / inline candidates | 25 / 101 | Delimiter extraction heuristic; not proof of mathematical correctness |
| Human-reviewed candidates | 0/48 | 48 candidates sampled (24 per reader); labels remain blank |

Both tools have complete output coverage on the two formula-gold pages, but gold completeness and source edition remain unverified. The scoring CSVs include precision/F1 diagnostics; this report does not treat them as quality claims because no human negative labels or candidate-exhaustive reference are available. The six pages without formula annotations are not evidence of reader precision or gold completeness.

The authorized MinerU model download completed and local basic-tier ONNX verification passed. All eight parses used ONNX/CPU with remote mode disabled and offline flags set. Collection reported dropped text blocks on p.42, p.62, and p.138; review these alongside the candidates. Four old MinerU Physics Markdown outputs (`p42`, `p54`, `p62`, `p170`) remain excluded because their page mapping and selected-source provenance are unsuitable for a fair comparison.

## Metrics and matching

The frozen v2 normalizer and one-to-one matcher remain unchanged and match the Phase 0 backup. The scorer was run only on the two formula-gold development pages for each reader; it matched 1/7 annotated equations for Docling and 0/7 for MinerU. The wider page-level summary preserves all eight pages and reports normalized exact recall only on covered formula-gold pages. No test-gold content was read or scored.

## Three major risks

1. The source edition is unverified, and the automatic page mappings still need human inspection.
2. The Docling run required a long, resource-intensive CPU execution; the eight-page result does not establish practical throughput at corpus scale.
3. Gold annotations may be incomplete, and extraction candidates still require human review; legacy outputs cannot substitute for provenance-matched paired results.

## Known limitations

- Only eight development pages from one unverified source edition were evaluated.
- No human-reviewed correctness labels or candidate-exhaustive reference is available; precision and F1 are not interpreted as quality claims.
- Gold annotation completeness and page mapping remain unverified.
- Git status remains unavailable because the project directory is not a Git worktree.

## Not tested

- Human precision review, semantic correctness, visual comparison, formula-family recall, and cross-page duplication.
- Any test-gold content or test-split evaluation.

## Integrity and recommendation

The selected source hash and all eight flattened-page hashes were verified. The eight copied development gold files match their source checksums. The frozen scorer matches its Phase 0 backup. No test gold was copied, content-hashed, or scored, and existing project-level historical reports were not overwritten; see [integrity checks](../data/extracted/phase2-2026-11-14/integrity_checks.json).

**Recommendation:** keep the project at the Phase 2 human-review gate. Inspect the eight saved page mappings and the 48-row unlabeled candidate sample, resolve MinerU dropped-text warnings, and separately approve any Phase 3 work. Do not score the test split or use remote parsing/document uploads.
