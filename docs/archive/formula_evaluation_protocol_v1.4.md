# Formula evaluation protocol v1.4 addendum

This addendum freezes the source-edition boundary after the Class 11 Physics
Part 1 PDF was replaced in place. It does not approve a new sample draw and
does not change the scoring rules.

- The recovered old 234-page PDF has SHA-256 prefix `8F572FB0` and is archived
  at `data/raw_pdfs_old/NCERT-Class-11-Physics-Part-1_234p.pdf`.
- The user reports moving the 143-page PDF from `D:\rea\tutor` into `D:\tutor`;
  it has SHA-256 prefix `224E6B4E`
  and is isolated at `data/raw_pdfs_new/NCERT-Class-11-Physics-Part-1_143p.pdf`.
- `data/raw_pdfs/NCERT-Class-11-Physics-Part-1.pdf` is restored to the old
  234-page file so existing page IDs keep their original source. It and the
  two edition copies are read-only.
- The eight old Physics Part 1 development rows are marked
  `edition=old_234p`, `status=frozen_evidence`, and carry the old source hash.
  Their gold, boxes, page renders, single-page PDFs, and reader outputs are
  not regenerated. No test page content, gold, or predictions were read; test
  manifest rows received only book-level source metadata and status
  `not_inspected_test`.
- The new 143-page edition has no sample rows. New samples are prohibited
  until the draw rule is approved.
- `data/manifest_books.csv` is the book-level source inventory.
  `src/extraction/pdf_source_guard.py` checks source SHA-256 against that
  inventory. Source-reading scripts require active rows and stop on missing,
  frozen, unregistered, or hash-mismatched source files.
- The dev-only phrase search found the p54 old excerpt on new PDF page 20 and
  the p62 excerpt on page 26; page-image review confirms those content hits.
  The p42 and p170 phrases did not match. These are search findings only, not
  new sample rows or new gold annotations.
- Current source hashes are in `data/manifest_books.csv`; the source and
  infrastructure snapshot is `reports/formula_source_hashes_v1.4.json`.
  Historical artifact inventory v1.3 remains preserved unchanged and is not
  the current hash inventory after the source/scripts changed. This update
  does not inspect test artifacts.

## Known source gaps

The Class 11 Biology PDF is missing at its expected project path. A same-name
345-page candidate exists outside the project but is not adopted because its
edition could not be confirmed. The Class 12 Biology PDF was not found. Their
manifest source hashes therefore remain unavailable and those dev rows are
marked `source_missing`.
