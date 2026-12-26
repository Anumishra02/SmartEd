# Final Evaluation Protocol v2.0

**Registered:** 2026-11-15 (Asia/Calcutta)  
**Status:** Frozen. This protocol supersedes prior metric decisions for the final evaluation. It must not be edited or versioned again without the user's written reason.

## 1. Source and test-page selection

- Use only source rows with status `active` in `data/manifest_books.csv`. Join sample rows by normalized PDF path and require the sample manifest row to have `split=test` and `status=not_inspected_test`.
- The Physics stratum is restricted to Class 11 Physics Part 1, edition `new_143p`, with its active source hash. Exclude and retire all old-edition Physics test rows without reading or rendering them.
- Chemistry and Mathematics strata contain active PCM test rows for those subjects across Class 11/12 and parts. Biology is excluded.
- Before any test page or test reader output is opened or rendered, sort each eligible stratum's page IDs, then draw without replacement using NumPy `Generator(PCG64(seed=20261115))`. Draw five pages when the pool has at least five; otherwise draw three when it has at least three; otherwise draw the entire available pool. Save the selected IDs and input-manifest hashes as a separate draw record.
- Do not read, render, score, or use any selected test page or its reader output until the user confirms that its gold transcription is complete. Do not inspect unselected test pages.

## 2. Gold annotations

- Create one `gold_final` template per selected page using source metadata only. Each template has an empty `equations` list. Each equation record is typed by the user with `latex` and `type`, where `type` is `display` or `inline`.
- Do not create gold boxes. Do not use reader output or reader boxes while gold is being typed. Do not alter `gold`, `gold_v2`, `gold_v3`, or other prior gold.
- After the user confirms that all selected gold is typed, freeze and hash the `gold_final` files before opening test reader outputs.

## 3. Reader outputs

- After gold confirmation, run MinerU through mineru-kit locally without a remote option and run Docling locally. Process the selected test pages and the approved dev pages only.
- Verify each source PDF against the active manifest and SHA-256 guard before reading it. Use new, versioned output folders and refuse to overwrite existing files. Keep editions and splits separate.
- No book page, extracted book text, image, or equation may leave the local project. The adjudication UI may load KaTeX; it must otherwise work offline.

## 4. Primary human adjudication

- The primary unit is one gold equation on one page for one reader. The adjudicator assigns exactly one outcome: `correct`, `wrong`, or `not_found`.
- `correct` means a reader candidate expresses the gold equation with the same mathematical meaning. `wrong` means a candidate is present but does not match the gold meaning. `not_found` means no candidate for that gold equation is present on the page.
- Record a free-text `error_type` for `wrong` outcomes. Keep reader outputs hidden until gold typing is confirmed.
- Recall is `correct / all gold equations`; `wrong` and `not_found` count as misses. Report per reader, overall, and separately for `display` and `inline` equations. Use 95% Wilson intervals.

## 5. Secondary notation-normalized match

- Use the existing frozen `src/extraction/formula_scoring_v2.py` unchanged. Its SHA-256 at registration is `a0b6e7759bd87b0f5db1d332b3df5a91d8b2ca1d81c483477450615df1e6b182`; scorer version `2.0.0`, normalizer `formula-token-v1`.
- On each page, preserve the scorer's one-to-one exact normalized matching. For equation-level agreement, map an exact match to `correct`; if the page has no candidates map to `not_found`; otherwise map to `wrong`.
- Report normalized-match recall and its 95% Wilson interval as secondary. Against human outcomes, report three-class agreement rate and Cohen's kappa per reader and overall. A kappa with a zero denominator is `undefined`, not zero.
- The notation-normalized metric never overrides human adjudication. CDM is optional and is not required for this protocol.

## 6. Candidate precision sample

- For each reader, form the candidate pool from outputs on the selected test pages. Sort by `(page_id, candidate_index)` and draw up to 40 candidates without replacement using NumPy `Generator(PCG64(seed=20261116))`. If fewer than 40 exist, adjudicate the full pool and report its size.
- Label each candidate `correct`, `wrong`, `fragment`, or `duplicate`. Only `correct` counts as a precision success. Report the sample denominator, category counts, precision, and 95% Wilson interval per reader.

## 7. Downstream Class 11 Chemistry chapter classification

- This is a separate experiment and must not alter the formula evaluation or its frozen test split. Use active Class 11 Chemistry source pages with chapter labels from the textbook chapter boundaries. Exclude front matter, answer sections, and pages without a chapter label; report exclusions.
- Within each chapter, sort eligible pages by physical PDF page number. The last `ceil(20%)` of pages are the holdout; all earlier pages are training. Keep the same page split for native and repaired-text conditions.
- Native condition uses extracted native text. Repaired condition runs local Tesseract only on pages with the mixed-case trigger (`mixed > 0.03`); other pages retain native text. Do not use repaired text for formula extraction.
- Freeze chapter labels, page membership, text normalization, vectorizer, classifier, and hyperparameters before holdout scoring. Use a fixed TF-IDF word `(1,2)` and character `(3,5)` n-gram feature union with `LinearSVC(C=1.0)` for both conditions; fit all learned vocabulary and model parameters on training pages only.
- Report chapter macro-F1 for native and repaired text, plus repaired-minus-native difference. Compute 95% percentile intervals with 10,000 page-level bootstrap resamples within each held-out chapter, using `Generator(PCG64(seed=20261117))`. Do not tune using holdout results.

## 8. Adjudication software and reporting

- Build a local HTML sheet showing the page image, gold equation, and each reader's closest candidates rendered with KaTeX. Provide `correct`, `wrong`, and `not_found` controls, a free-text error-type field, and CSV export.
- Build a separate precision sheet with `correct`, `wrong`, `fragment`, and `duplicate` controls and CSV export.
- Script recall, precision, Wilson intervals, error-type counts, automatic-versus-human agreement rate and kappa, display/inline splits, and chapter macro-F1/bootstrap intervals. Preserve raw adjudication CSVs and report denominators.

## 9. Repository and reproducibility

- The final README states the project goal, pipeline, result tables, limitations, and reproduction steps. State explicitly that source books are local and are not stored in the repository.
- Keep source PDFs, page images, extracted textbook text, and generated textbook derivatives out of version control. Preserve the existing lock files and add focused tests for the new final protocol workflow without changing scorer files.
- Record hashes for this protocol, the test draw inputs and IDs, `gold_final` after user completion, reader outputs, adjudication exports, and scripts used for each result. No final metric is valid without its inputs and denominator recorded.

## 10. Freeze

This file is frozen as v2.0. The test-page draw uses seed `20261115`; candidate precision uses seed `20261116`; the chapter-classification bootstrap uses seed `20261117`. Any requested change requires the user's written reason and a separately recorded change log; do not silently edit this protocol.


## 11. Authorized retrieval experiment addendum (2026-11-16)

This append-only addendum is authorized by the user for the retrieval experiment. It does not create a new protocol version. Sections 1?10 and the previously frozen test draw remain unchanged. The pre-addendum SHA-256 remains recorded as `1a441b5b4ec69625f2f2347fa4ae7d7903f5977f14bd45ee51739671d230bd84`; the complete amended file must be hashed separately before retrieval scoring, and the retrieval run must record that complete-file hash.

### Corpus, chapter labels, and exclusions

- Use only active Class 11 Chemistry Part 1 and Part 2 PDFs after verifying their registered SHA-256 values. The experiment corpus is the 305 physical pages in `reports/chem11_chapter_classification_v1/split_manifest.csv`; it includes chapter pages from Units 1?9 only.
- Read the contents-page headings from Part 1 physical PDF pages 29?31 and Part 2 physical page 9. Parse numbered subsection rows (`unit.section`), preserve wrapped heading text, and take each row's printed start page from its following contents-page page-number entry. The fixed 72-row query set is `reports/chem11_retrieval_query_set_v1.csv`, SHA-256 `ab6a5a64036e2f21e4eaa555e121677978ec941b05bc5168181d636e7855036a`. Each query is `Find pages explaining {contents heading}.` No query may be added or edited after registration.
- Derive printed-to-PDF offsets from the chapter-opening headings and their printed contents-page starts: Part 1 physical page = printed page + 32; Part 2 physical page = printed page ? 219. Validate the offsets against all nine unit openings and the active source hashes before indexing.
- A subsection's relevant pages start at its printed start and end immediately before the next strictly greater subsection start in the same unit. If none remains, use the next unit's contents-page start; for the final unit of a part, use the next non-chapter contents entry (Part 1 printed page 215; Part 2 printed page 328). Subsections sharing a printed start share the resulting relevant-page interval. Convert interval endpoints with the part offset, clamp them to that unit's PDF physical-page range, then intersect with the 305-page corpus.
- Exclude all 15 IDs in `reports/final_protocol_v2.0_test_draw.json` from page-text extraction, indexing, OCR, and relevant sets. Exclude front matter, appendices, answer pages, and pages outside Units 1?9. Fail before scoring if any test ID is in the corpus or a relevant set. Do not read, render, decode, inspect, or run a reader on any test page.

### Text conditions and retrieval systems

- Native text is page text from the hash-guarded local PDFs via PyMuPDF. For the repaired condition, recompute the approved health-audit ratio from this same native text: `mixed = count(re.findall(r"\b[a-z]+[A-Z][A-Za-z]*\b", text)) / count(re.findall(r"[A-Za-z]{3,}", text))`, using zero when the denominator is zero. Run local Tesseract at 300 dpi only when the unrounded ratio is strictly greater than `0.03`; all other pages keep native text. Do not substitute an any-match trigger or change the threshold.
- BM25 uses case-folded tokens from `(?u)\b\w\w+\b`, no stop-word removal, `k1=1.5`, `b=0.75`, and Robertson IDF `ln(1 + (N-df+0.5)/(df+0.5))`. Rank pages by score descending, breaking ties by page ID ascending.
- MiniLM uses the locally cached `sentence-transformers/all-MiniLM-L6-v2` model only, with network access disabled. Mean-pool final hidden states using the attention mask, L2-normalize query and page vectors, and rank by cosine similarity descending, breaking ties by page ID ascending.
- Run BM25 and MiniLM for native and repaired page text. Index one physical PDF page per document. The query string is used unchanged for both systems and conditions.

### Metrics, uncertainty, and outputs

- Per query, Recall@5 is the number of relevant page IDs in the top five divided by the number of eligible relevant page IDs. Reciprocal rank is `1/rank` of the first relevant result, or zero if none is retrieved. Report the arithmetic mean across queries for both metrics.
- A query belongs to the triggered-relevant subset if at least one of its eligible relevant pages has the approved unrounded `mixed > 0.03` trigger. Report the number of such queries and both metrics separately for this subset.
- Compute 95% percentile intervals by bootstrapping query rows with replacement, separately for the full set and triggered-relevant subset, using 10,000 replicates and `numpy.random.Generator(PCG64(seed=20261118))`. Keep all query-level metric values and ranked page IDs for audit.
- Save results only under `reports/chem11_retrieval_v1/`. Record source hashes, current protocol-file hash, query-set hash, model identifier, trigger count, excluded-ID audit, seed, and denominators. Run retrieval only after the complete amended protocol hash is saved and verified.

This retrieval design is frozen once the complete amended-file hash is recorded. No further edits are authorized by this addendum.
