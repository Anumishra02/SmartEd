# NCERT Document Intelligence — Phase Status

**Updated:** 2026-11-15 (Asia/Calcutta).

Phase 1 coverage and provenance are accepted: all 11 active PCM PDFs passed hash verification, and 2,211 page records have complete provenance and coverage under the 50-character filter. See the [coverage and provenance sign-off](../reports/phase1_coverage_provenance_signoff_2026-11-15.md). Separate heuristic text-health results are in [text_health_v1.csv](../reports/text_health_v1.csv): 2,195 non-held-out pages scored (1,966 good, 171 bad, 58 short); Tesseract repair and short-page review are pending. The active Class 11 Physics Part 1 is `new_143p`; `old_234p` remains frozen/archived and is absent from this extraction.

| Phase | Status | Evidence / output | Gate |
|---|---|---|---|
| 0 — Environment and data integrity | **Complete** | [Environment audit](./environment_audit.md), [PDF inventory](../data/inventory/phase0-2026-11-14/document_inventory.csv), [versioned protected-file backup](../data/backups/phase0-2026-11-14/backup_manifest.csv) | Git state unavailable because neither project path is a Git worktree. The Phase 0 inventory predates source reconciliation; current active edition and its verified hash are recorded in the Phase 1 sign-off. |
| 1 — Source quality gate | **Complete** | [Phase 1 report](../reports/new_physics_gate.md), [per-page native metrics](../data/extracted/phase1-2026-11-14/physics11_p1_native_page_quality.csv), [development page mapping](../data/extracted/phase1-2026-11-14/physics11_p1_dev_page_mapping.csv), [paired native/OCR metrics](../data/extracted/phase1-2026-11-14/physics11_p1_native_vs_ocr_dev.csv), four local page images under `data/sample/images/phase1-2026-11-14/` | The Nov 14 report is historical evidence for the then-selected 234-page source. Current manifest selects the separately identified 143-page `new_143p` source; see the sign-off for current coverage and provenance. |
| 2 — Development benchmark reconciliation | **Run complete; human-review gate pending** | [Phase 2 report](../reports/phase2_benchmark.md), [per-page evaluation](../data/extracted/phase2-2026-11-14/evaluation/), [versioned inputs and outputs](../data/extracted/phase2-2026-11-14/) | Docling and MinerU each produced outputs for all 8 approved development pages, including both formula-gold pages; normalized exact recall was 1/7 and 0/7 respectively. Page mapping, candidate correctness, and gold completeness still need human review. Do not start Phase 3 without separate approval. |
| 3 — Native PDF span prototype | Not started | — | Prior phases/approval required. |
| 4 — Third reader evaluation | Not started | — | Prior phases/approval required. |
| 5 — Verification layer | Not started | — | Prior phases/approval required. |
| 6 — Decision rule | Not started | — | Prior phases/approval required. |

No frozen scorer, gold annotation, or test-gold content was modified. Existing project-level scorer reports were not overwritten. Phase 1 used only dev split metadata and did not compare outputs with gold contents. Phase 2 passed 14 isolated runner/evaluation tests, 9 frozen scorer tests, and 4 LaTeX normalization tests; no production extraction/scoring source was changed.

**Next action:** inspect the eight saved page mappings and the 48-row unlabeled candidate-review sample, including MinerU dropped-text warnings. Keep Phase 3 on hold until review is complete and separately approved. Test-gold content remains untouched.
