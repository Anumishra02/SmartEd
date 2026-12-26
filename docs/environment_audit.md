# Phase 0 — Environment and Data Integrity Audit

**Audit version:** `phase0-2026-11-14`  
**Audit generated:** 2026-11-14, host local time `+05:30` (inventory generated at `11:14:57.419737+05:30`; backup manifest timestamped `11:15:38.7925742+05:30`).  
**Scope:** Environment and input integrity only. No Phase 1 source-quality analysis was performed.

## 1. Objective and canonical project

The active working directory and canonical project for this execution are `D:\tutor`, which is the workspace provided for the task. `D:\rea\tutor` is a separate project copy, not a linked directory or alias. It must not be silently substituted for the active workspace.

The two copies have the same 239-file data inventory and the same 60 gold files by count and total size, but are not interchangeable:

| Observation | `D:\tutor` | `D:\rea\tutor` |
|---|---:|---:|
| Files excluding `venv` and `.pytest_cache` | 299 | 280 |
| `docs` files | 9 | 6 |
| `reports` files | 16 | 10 |
| `tests` files | 5 | 1 |
| Raw PDFs | 11 | 11 |
| Gold files (names/sizes only) | 60 / 15,447 bytes | 60 / 15,447 bytes |

Ten of the eleven same-named PDFs have identical SHA-256 values across the copies. **Class 11 Physics Part 1 differs**:

| Copy | Bytes | SHA-256 |
|---|---:|---|
| `D:\tutor` | 10,368,039 | `8F572FB02E5865B18D219639E548A17A222817C0F35834B833828393666C46B1` |
| `D:\rea\tutor` | 14,813,715 | `224E6B4E21C5701C84FDCCAB885B0E15D212509B73E3720C7FD64D6716928BE8` |

The active workspace is unambiguous for this session; the authoritative edition of that differing PDF is **not** established by this audit. Its edition is marked `unverified` in the inventory. No assumption is made that either file is newer or correct.

## 2. Git state and existing backups

- Neither directory is a Git worktree; neither contains a root `.git` directory.
- `git status` therefore cannot establish clean/dirty state or identify uncommitted changes. **Git state is unavailable, not clean.**
- No pre-existing project backup/archive directory or backup-like file was found outside the virtual environments.
- The immutable scorer and gold data were copied to a new versioned backup. The originals were not modified.

## 3. Input inventory and data integrity

The full source-PDF inventory, including stable document IDs, filename-derived class/subject/part, page count, metadata fields, edition status, SHA-256, tool/version, timestamp, and processing configuration is:

- [`data/inventory/phase0-2026-11-14/document_inventory.csv`](../data/inventory/phase0-2026-11-14/document_inventory.csv)

Results:

- 11 of 11 PDFs in `D:\tutor\data\raw_pdfs` were inventoried and SHA-256 hashed.
- PDF metadata and page counts were read locally; no text or page images were extracted.
- The PDFs' title, author, and subject metadata were blank. Only the Class 11 Physics Part 1 PDF reported a PDF creation date (`2018-02-09`); this does not establish a textbook edition.
- Page counts total 2,342 PDF pages. Printed page mapping was not attempted.
- Edition values are explicitly `unverified`; filenames do not state editions.
- Gold content was not opened, parsed, or scored. Only file names/metadata, byte copies, and SHA-256 checksums were used for preservation.

Protected-file backups:

- All 60 files under `data/sample/gold/` were copied to `data/backups/phase0-2026-11-14/gold/`. Each source/copy SHA-256 matched; aggregate source size was 15,447 bytes.
- `src/extraction/latex_norm_FROZEN.py` was copied to `data/backups/phase0-2026-11-14/latex_norm_FROZEN.py`; source and backup SHA-256: `7A3E25A640E93459BE120C88D54D8B8E98A626F7CED7EB41CC8F5CFECF2FB2E2`.
- [`data/backups/phase0-2026-11-14/backup_manifest.csv`](../data/backups/phase0-2026-11-14/backup_manifest.csv) records paths, sizes, timestamps, and checksums for all 61 backed-up files.
- The source gold directory, frozen scorer, and historical `reports/` files were not edited.

## 4. Project inventory

The active workspace contains 299 files excluding `venv` and `.pytest_cache`: 239 under `data/`, 9 under `docs/`, 16 under `reports/`, and 5 under `tests/`. The project has `src/`, `notebooks/`, and the listed requirements files. The audit inventory does not include virtual-environment or cache files.

## 5. Software and tool versions

| Component | Observed version / result |
|---|---|
| OS | Windows 11, build `10.0.26200` |
| Workspace Python | `3.13.9` (Anaconda build), `D:\tutor\venv\Scripts\python.exe` |
| `pip` | `25.2` |
| Git executable | `2.53.0.windows.2` |
| PyMuPDF distribution/runtime | `2.1` |
| Docling | `2.150.0` |
| MinerU | `4.2.1` |
| `magic-pdf` distribution | Not installed |
| `pytesseract` Python package | `0.3.13` |
| Tesseract executable | Not found |
| `pdftotext`, `pdfinfo`, `mutool` | Not found |
| pandas / NumPy / pytest / Pillow | `3.1.1` / `2.5.4` / `9.2.0` / `12.3.0` |
| torch / transformers | `2.12.1` / `5.22.2` |

PyMuPDF emitted a `FutureWarning` that the imported `fitz` API is deprecated in favor of `pymupdf`; PDF metadata/page-count inspection nevertheless completed. The `py --version` launcher failed because its configured `C:\Python314\python.exe` does not exist; the workspace Python executable worked.

## 6. Commands and operations executed

Core commands (PowerShell unless noted):

```powershell
Get-Location
Get-ChildItem 'D:\tutor' -Force
Get-ChildItem 'D:\rea\tutor' -Force
git -C 'D:\tutor' rev-parse --show-toplevel
git -C 'D:\tutor' status --short --branch
git -C 'D:\rea\tutor' rev-parse --show-toplevel
git -C 'D:\rea\tutor' status --short --branch
git --version
python --version
py --version
& 'D:\tutor\venv\Scripts\python.exe' -m pip --version
Get-ChildItem 'D:\tutor\data\raw_pdfs' -File -Filter '*.pdf'
Get-ChildItem 'D:\tutor\data\raw_pdfs' -File -Filter '*.pdf' | Sort-Object Name | ForEach-Object { Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256 }
```

The workspace venv was queried using `importlib.metadata` for package versions. A local Python/PyMuPDF pass opened each source PDF for `page_count` and metadata only, then generated the versioned CSV inventory and PDF hashes. PowerShell copied each gold file and the frozen scorer into the versioned backup and compared source/copy SHA-256 values before writing the CSV manifest. No network or remote service was used.

## 7. Actual results and metrics

| Check | Result | Denominator / interpretation |
|---|---:|---|
| Workspace PDFs inventoried and hashed | 11 | 11 raw PDFs |
| Gold backup checksum matches | 60 | 60 gold files; no semantic inspection |
| Frozen scorer backup checksum matches | 1 | 1 scorer file |
| Same-named PDF hash mismatch between copies | 1 | 11 PDFs; Physics Class 11 Part 1 |
| Extraction/quality metrics | Not measured | Phase 0 does not evaluate extraction |

Failed or unavailable checks: both Git repository/status commands failed because the paths are not worktrees; `py --version` failed because its configured interpreter path is missing; the first inline metadata command had a syntax error and was rerun successfully. The follow-up package query confirmed MinerU `4.2.1`. These failures did not change project files.

The runtime clock reported `11:15` local time during audit generation, while the task prompt supplied `10:45:25+05:30`. Timestamps above use the host runtime clock; this discrepancy is retained for reproducibility.

## 8. Three major risks

1. **Edition provenance:** The Class 11 Physics Part 1 source differs between the two project copies, and available PDF metadata does not identify the edition.
2. **No version-control evidence:** With no Git metadata, clean/dirty state, prior commits, and a source-controlled baseline cannot be established.
3. **Gold split and evaluation safety:** Gold files were not classified by split or examined. No test-gold content was read or scored; later evaluation must keep the approved test-phase gate.

## 9. Known limitations and not tested

- Text health, OCR/native extraction quality, common-word rate, mixed-case rate, edition identity, and printed-page mapping were not evaluated.
- No formulas, tables, figures, page images, or gold annotations were extracted or scored.
- No code was changed; no unit/integration tests or benchmark commands were run.
- No PDF CLI utilities were available on `PATH`; package availability does not establish that Docling or MinerU pipelines run correctly.
- Copy identity and source checksums do not establish that any PDF or annotation is correct or rights-cleared.

## 10. Remaining decisions and recommendation

- Confirm which Class 11 Physics Part 1 PDF is the intended target edition before comparing it with old gold pages.
- Confirm/restore Git repository metadata if version-control status is required.
- **Recommendation:** proceed to Phase 1 only after approval, using the active workspace and explicitly approved Physics edition. Keep all Phase 1 analysis separate from this Phase 0 inventory and do not inspect or score test gold.
