# Formula evaluation protocol v2

Frozen before CDM validation; 2026-11-14. No test split data has been opened.

## Reading metric

- **Primary:** Character Detection Matching (CDM) on rendered gold/predicted LaTeX pairs.
- **Strict:** ExpRate@CDM; a pair is exact only when CDM is exactly `1.0`.
- **Secondary:** token exact match under `formula_scoring_v2.py`; v1 and v2 remain diagnostics only.
- A LaTeX render/compile failure counts as **CDM 0.0**, is counted in a separate render-failure total, and is never silently dropped.
- Display and inline equations must have one `equation_type` label per equation (`display` or `inline`) in gold_v2. Report all metrics separately by this label. Do not score rows with missing labels until reviewed and labeled.

## Detection matching

- Match detected boxes to gold boxes on the same page using intersection-over-union (IoU); a detection is a hit at **IoU >= 0.50**.
- Use one-to-one maximum-IoU assignment per page. If several detections overlap one gold box, only the best assigned detection is a true positive; remaining detections count as false positives. Unmatched gold boxes are false negatives.
- Reading CDM is scored only for the assigned gold/detection pair. Detection failures do not become reading failures; report detection recall and labeled-sample precision separately.
- The gold crop is shared identically across readers. Never pair predictions by page-wide string similarity or list order for a score.

## Reporting and uncertainty

- Report display and inline results separately, plus totals, and include render failures and unpaired detections.
- Compute 95% confidence intervals with **10,000 page-cluster bootstrap resamples**, sampling pages with replacement within each subject stratum; all equations on a sampled page travel together. Use seed `20261114`.
- Machine matches are not called verified. Human verification labels remain the reference labels.

## Data and version control

- Development only until the protocol, gold boxes, reader outputs, and pairing code are frozen. `data/sample/gold/` is immutable; annotations live in `data/sample/gold_v2/`.
- A gold error found later requires a new version directory (`gold_v3`, etc.) and a correction log recording file, equation index, old/new value, reason, reviewer, and date. Never edit a scored gold version in place.
- Before viewing any test outputs, draw **30 pages or all available pages if fewer**, stratified by subject and edition from manifest rows labeled `test`, without replacement, using PCG64 seed `20261114`. Save the selected IDs and manifest hash. Do not inspect test images, labels, or reader outputs before selection and freeze. Run the frozen evaluation once.
- SHA-256 inventory of every `src/extraction/*.py` script and every JSON file in `data/sample/gold_v2/` is recorded in `reports/formula_protocol_hashes.json`; regenerate it only when making a new protocol/gold version, then freeze it with that version. The inventory also records the protocol file and correction log.

CDM implementation compatibility is not yet validated. Validate it on the audited pairs and the explicit match/mismatch fixtures before drawing or using any gold boxes. Published benchmark numbers are contextual only and have not been independently reproduced here.
