# Native text repair protocol v1

**Recorded:** 2026-11-15 (Asia/Calcutta), before the Tesseract/MinerU comparison outputs are generated.

## Page selection

- A repair candidate must trigger the mixed-case rule: `mixed > 0.03`, whether or not `known < 0.6` also applies.
- A `low_known_only` page is not sent to OCR automatically. It remains on native text unless the user labels it corrupted after visual review.
- Only pages the user labels `corrupted` are eligible for the reader comparison. Do not inspect or process held-out test pages.
- Before rendering, resolve the page through its active source-manifest entry and run `verify_source_pdf()` against the registered SHA-256.

## Reader comparison

- Compare local Tesseract and local MinerU on 10 pages that the user has labeled corrupted. Flatten the selected physical PDF pages locally. Do not upload source pages or textbook text.
- First verify MinerU's multi-page behavior on a three-page input. For the 10-page run, group pages by source PDF and make one multi-page input per source, rather than starting a model process for every page.
- For each page, choose one sentence containing a chemical formula. A reader's sentence is **usable** only when its words and the formula's element symbols, stoichiometric subscripts, charges, signs, and operators agree with the rendered source. Otherwise mark it **not usable**. Record the chosen sentence and page reference for review.
- Count usable sentences across the same 10 pages. The reader with the higher count is selected for repair. A tie goes to Tesseract because it is faster.
- Freeze this rule before opening either reader's comparison output. Do not change the criterion after seeing the outputs.

## Downstream use

- Until repaired, text from a user-labeled corrupted page must not enter a retrieval index, classifier, or other model.
- Repaired text may be used for retrieval. Repaired text must not be used for formula extraction; formulas require the formula-reader workflow.
- Store the chosen text source per page as `native`, `repaired_tesseract`, `repaired_mineru`, or `needs_review`, with repair provenance recorded separately. `repaired_mineru` is required if MinerU wins so the source remains traceable.

No OCR comparison or repair has been run under this protocol. The prior text-health sample labels remain blank for the user to complete.
