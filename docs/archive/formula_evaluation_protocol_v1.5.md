# Formula evaluation protocol v1.5 â€” new Physics Part 1 sample draw

This protocol applies only to the isolated 143-page Class 11 Physics Part 1
edition (`edition=new_143p`, ID prefix `11_Physics_1n_`). It does not merge
with `old_234p` and does not change scorer files or scoring rules.

## Frozen source and script, recorded before the draw

- Source: `data/raw_pdfs_new/NCERT-Class-11-Physics-Part-1_143p.pdf`
- Source SHA-256: `224e6b4e21c5701c84fdccab885b0e15d212509b73e3720c7fd64d6716928be8`
- Source page count: 143
- Draw script: `src/extraction/draw_new_physics_sample.py`
- Draw script SHA-256: `e6677cb2ce7488625fd6a90046494254d72401d321e6f83be67342a75b908748`
- Script environment when frozen: Python 3.13.9, pandas 3.1.1, PyMuPDF 2.1.
- The draw script verifies its own SHA-256 against this protocol before it
  reads the source PDF or writes outputs.

## Pool and strata

1. Use 1-based physical PDF pages 13 through 143, inclusive.
2. A page is eligible when `len(page.get_text().strip()) >= 50` characters.
3. Symbol ratio is the number of non-whitespace characters for which
   `str.isalnum()` is false, divided by the number of non-whitespace text
   characters. The ratio is computed in memory and is not written out.
4. `formula_heavy` is the top 20% of eligible pages by symbol ratio. The
   count is `ceil(0.20 * pool_size)`; ties go to the lower PDF page number.
5. From the remaining pages, `diagram_heavy` is the top 20% by the number of
   PyMuPDF vector drawing objects (`len(page.get_drawings())`). Its count is
   `ceil(0.20 * remaining_size)`; ties go to the lower PDF page number.
6. All remaining eligible pages form the `random` stratum.
7. Sample 5 pages independently from each stratum using
   `DataFrame.sample(n=5, random_state=42)`. Concatenate sampled rows in the
   order formula-heavy, diagram-heavy, random. Shuffle that 15-page list with
   `random.Random(42).shuffle`; first 10 are dev and last 5 are test.

The pre-split pass computes only the text length, symbol ratio, drawing count,
and physical page number needed to apply this rule. It stores no page text or
feature values. Once the split is assigned, the script does not access test
page objects again: test images, gold, and reader outputs are not created or
opened, and test page IDs are not printed in logs or reports.

## Outputs

- Append the 15 page IDs and standard source/split provenance fields to
  `data/sample/manifest.csv`; write no text, features, formulas, or predictions.
- Render 150 DPI images for dev pages only into the existing
  `data/sample/images/` directory.
- Create empty `gold_v3_new_physics` templates for the 10 dev IDs. Their
  `equations_latex`, `equation_types`, and `equation_boxes` arrays are empty
  for later human entry.
- Do not run a second draw under this protocol. Do not draw additional pages
  until a new protocol version is approved.

The current draw and dev-only outputs will be recorded in
`reports/formula_source_hashes_v1.5.json`; the v1.4 source inventory remains
preserved as history.

