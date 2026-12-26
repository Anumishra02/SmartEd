# Formula evaluation protocol v1.6 — new Physics Part 1 gold annotation

## Scope and frozen inputs

This version applies only to the development pages with IDs beginning
`11_Physics_1n_` from the 143-page `new_143p` Physics Part 1 edition. It does
not alter protocol v1.5's draw, include the `old_234p` edition, or change any
scorer file or old gold.

- Source PDF: `data/raw_pdfs_new/NCERT-Class-11-Physics-Part-1_143p.pdf`
- Source SHA-256: `224e6b4e21c5701c84fdccab885b0e15d212509b73e3720c7fd64d6716928be8`
- Gold directory: `data/sample/gold_v3_new_physics/`
- Review tool: `src/extraction/review_gold_boxes.py` (`--new-physics` mode)
- Review tool SHA-256, frozen before annotation: `88270c61a37c7c0aa9e68dc259d40a7d9a786ecfe609591033ceda42dc0c1c96`
- Source guard: `src/extraction/pdf_source_guard.py`; every page must pass its
  registered-path, active-status, manifest-hash, and on-disk SHA-256 checks.
- v1.6 hash inventory: `reports/formula_source_hashes_v1.6.json`. It is made
  before annotation and records protocol/tool/source/guard/manifest hashes and
  the unchanged empty dev templates. Regenerate only as a new version if any
  frozen input changes.

## Gold annotation unit and inclusion rules

Create one equation record for every in-scope formula on each dev page. Review
the full source page image, including inline text, and mark a page reviewed
only after completing a full-page scan.

- Include every display equation.
- Include inline formulas that contain a relation or operator, a fraction, or
  a subscript/superscript combined with another symbol.
- Exclude single symbols and plain numbers with units.
- Use `type: "inline"` or `type: "display"` for each record.
- If a formula cannot be read reliably from the source image, include its box
  with `readable: false`, leave `latex` empty, and report it separately. Do
  not guess a transcription.

Each equation record has exactly these required fields:
`id`, `page_id`, `latex`, `type`, `bbox_norm_topleft`, `readable`,
`annotator`, `date`.
The page-level object stores records under `equations` and includes its
`page_id`, source path/hash/page provenance, and annotation status. The box is
`[x0, y0, x1, y1]`, normalized independently by rendered page width and height,
with origin at the top-left; all four values must be in `[0,1]`, with
`x0 < x1` and `y0 < y1`. Annotation renders are 150 DPI from the verified
source PDF.

## Detection precision eligibility and reporting

For detection precision only, ignore a reader detection if its LaTeX string
contains fewer than two tokens. Count tokens using this fixed lexical rule,
left-to-right: a LaTeX command (`\\` followed by letters), a run of ASCII
letters, a run of digits, or any other single non-whitespace character is one
token. An ignored detection does not enter the precision denominator; this
filter does not alter recall or recognition scoring. Report the number ignored
per reader separately.

Report `readable: false` gold records separately from readable gold in all
recognition summaries. Do not treat a machine match as human verification.

## Review isolation

The new-physics review mode reads only active dev manifest rows with the
`11_Physics_1n_` prefix. It verifies each row's source PDF through the source
guard and renders the page directly from that PDF. It never loads or displays
reader predictions or reader boxes. It saves normalized fractional boxes and
prints a saved-record progress count for each page. No test page content,
render, gold, prediction, or reader box may be read or shown during annotation.

Do not change the frozen draw or review tool after annotation begins. Any
change requires a new protocol version and inventory before further
annotation. Preserve protocol v1.5, the old gold, and the old-edition stress
test as separate evidence.
