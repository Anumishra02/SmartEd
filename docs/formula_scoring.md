# Formula scoring v2

Status: frozen for development evaluation on 2026-11-13. Held-out test scoring remains disabled in this runner and has not been performed.

## Contract

- Scope is formula-gold pages from the PCM development split only.
- Compare original extracted candidates with annotated gold equations. Do not synthesize candidate formulas by splitting a block or concatenating neighbors.
- Normalize both sides with the same conservative tokenizer: ignore whitespace, normalize the Unicode minus sign, remove equation `\tag{...}`, ignore selected layout commands, and map `\dfrac`/`\tfrac` to `\frac`.
- Preserve mathematical commands and grouping. In particular, `\overline` is not normalized to `\vec`, and command boundaries such as `\sin x` versus `\sinx` remain distinct.
- Exact detections use a one-to-one multiset match on normalized token sequences. Duplicate gold equations require duplicate extracted candidates.
- Precision = exact one-to-one matches / nonempty predicted candidates.
- Recall = exact one-to-one matches / nonempty annotated gold equations.
- F1 = `2 * matches / (gold equations + predicted candidates)`.
- Undefined precision or recall is written as empty when its denominator is zero. F1 is empty only when both denominators are zero.
- Similarity is the maximum normalized Levenshtein similarity from each gold equation to any candidate. It is a diagnostic only: a candidate may be the nearest candidate for more than one gold equation, and it never counts as a detection. Use it to prioritize human near-miss review.
- Normalized exact text is not proof of mathematical equivalence or educational correctness. Formula verification remains a separate human status.

## Reproducibility and outputs

Run from the project root using the existing Python 3.13 environment:

```powershell
.\venv\Scripts\python.exe .\src\extraction\score_formulas_v2.py mineru
```

The runner only reads `split == dev`. It writes new, hash-suffixed files:

- `reports\formula_summary_v2_<tool>_<hash>.csv`
- `reports\formula_matches_v2_<tool>_<hash>.csv`
- `reports\formula_candidates_v2_<tool>_<hash>.csv`

The hash covers the CLI and scoring module. Existing reports are not overwritten. Formula text in these outputs is derived textbook content and must stay local.

The historical `score_formulas.py`, normalizer files, and existing CSV reports remain unchanged. Historical scores are not directly comparable with v2 because the matching and normalization contract changed.

## Development-only run

The frozen v2 scorer was run on annotated PCM development pages only. Tesseract is intentionally excluded: its available `.txt` output is full-page OCR, not equation-bounded candidates, so treating each OCR line as a predicted formula would make precision meaningless. Add and validate a formula-candidate extraction step before scoring Tesseract with this contract.

| Tool | Pages scored / expected | Gold equations | Candidates | Exact matches | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Docling | 9 / 9 | 33 | 42 | 4 | 0.095238 | 0.121212 | 0.106667 |
| MinerU | 7 / 9 | 26 | 141 | 8 | 0.056738 | 0.307692 | 0.095808 |

MinerU has no formula JSON output for `11_Chemistry_1_p227` and `11_Chemistry_2_p69`; these pages are recorded as missing and excluded from its score. The tools therefore do not have identical page coverage, and the reported metrics are development diagnostics, not release claims.

## Test split gate

Do not score the test split until its labels, scorer version, and evaluation protocol are reviewed and explicitly approved. This v2 runner has no test-split option. Test-gold annotations remain untouched.

## Validation

The scorer's unit tests are in `tests\test_formula_scoring_v2.py`. Development reports should be generated only after these tests pass.
