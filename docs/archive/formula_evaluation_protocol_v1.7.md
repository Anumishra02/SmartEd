# Formula evaluation protocol v1.7 — predeclared reading-metric fallback

## Decision and cutoff

This addendum applies to reading evaluation in this project. Keep each PDF
edition and its development/test splits separate; do not combine `old_234p`
with `new_143p` or any other edition. It supplements the current reading
protocol without changing detection matching or any scorer file.

CDM remains the primary reading metric only if its development-only validation
passes by **2026-11-22 23:59 Asia/Kolkata**. If validation is not complete by
that cutoff, or fails the pass rule below, **structure match becomes the
primary reading metric and CDM remains secondary**. This decision is fixed
before any new reader score is examined.

## CDM validation pass rule

Use a generated, dev-gold-based mutation set with explicit `pos`/`neg` truth
labels. Each formatting-only mutation is `pos`; each single meaning-changing
mutation is `neg`. Keep the p162 `PQ` arrow-versus-bar pair out of `pos`; it is
meaning-changing and belongs in `neg`. Upload only the LaTeX mutation-pair
file to the Linux CDM environment; keep truth labels local until comparison.

CDM passes only when all of the following hold on the mutation set:

1. Every `pos` pair scores at least **0.95**.
2. Every `neg` pair scores below **0.95**.
3. Every pair renders successfully. A render failure is CDM **0.0**, is
   counted separately, and fails this validation gate.

The explicit synthetic controls are reported separately. Do not pool them
with the mutation set or the audited reader pairs. If the gate fails, retain
raw results and failures, then use structure match as the primary reading
metric without adjusting this rule after seeing scores.

## Structure match (predeclared fallback)

For the same one-to-one detection-to-gold assignments used by the frozen
protocol, apply a single label-agnostic cleanup to both LaTeX strings, parse
each into an ordered expression tree, and count a reading match only when the
canonical trees are exactly equal. Similarity or visual resemblance is not a
match. Report parse failures separately and count them as non-matches.

The fixed canonicalization is:

- Apply `src/extraction/cdm_cleanup.py` unchanged: remove `\\tag{...}` and
  array wrapper commands, remove alignment `&`, retain row breaks as row
  boundaries, and remove a leading single-letter list label.
- Ignore whitespace; normalize Unicode minus to ASCII `-`; remove `\\left`,
  `\\right`, and spacing-only commands (`\\,`, `\\!`, `\\;`, `\\:`,
  `\\quad`, `\\qquad`). Map `\\dfrac` and `\\tfrac` to `\\frac`.
- Treat redundant braces around a single subscript/superscript atom as the
  same parsed child, so `x^2` and `x^{2}` have the same tree.
- Ignore `\\mathrm`, `\\text`, and `\\mathit` wrappers only when they enclose
  one plain alphabetic character. Preserve longer text, all operators,
  grouping that affects scope, and all mathematical commands.
- Preserve semantic distinctions: superscript versus subscript, exponent
  values, fraction numerator/denominator order, signs, and bar versus arrow
  commands. In particular, `\\overline` never canonicalizes to `\\vec` or
  `\\overrightarrow`.

Parser implementation, version, dependencies, and source hash must be recorded
and frozen before any structure-match scores are computed. No test data may be
used to choose or revise the parser, canonicalization, or primary metric.

## Reproducibility

- This addendum was recorded before mutation-pair CDM scores and before any
  structure-match scores.
- The corresponding snapshot is
  `reports/formula_source_hashes_v1.7.json`; earlier protocol and inventories
  remain historical records.
- No reader predictions, test data, old gold, or scorer implementation are
  modified by this addendum.
