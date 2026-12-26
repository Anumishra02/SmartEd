# NCERT PCM RAG Pipeline v1

## Architecture and data flow

`RAGPipeline.ask(question)` calls the local hybrid retriever, passes ranked page records to the compact context builder, and then invokes an interchangeable generator interface. The retriever uses existing BM25 400-token chunks and the existing MiniLM dense vectors, aggregates scores at page level, and fuses the two unique-page rankings with RRF `k=60`. Ties are resolved by page ID.

The retriever uses only the 1,615 page IDs emitted by the chapter-page map. It filters chunk records by page ID before decoding their text, and loads canonical page text only for eligible IDs. It does not rebuild artifacts or use external knowledge. The context builder chooses a query-overlapping excerpt, limits the number of pages and excerpt size, and returns evidence separately from citation metadata.

## Files created

- `src/rag/__init__.py`
- `src/rag/retriever.py`
- `src/rag/context_builder.py`
- `src/rag/generator.py`
- `src/rag/pipeline.py`
- `tests/test_rag_pipeline.py`
- `reports/rag_pipeline_v1.md`

## Retrieval and citations

- BM25: existing 400-token chunks, existing lowercase Unicode word tokenizer, page score is maximum chunk score per page.
- Dense: existing normalized MiniLM index and aligned chunk mapping; cosine similarity is computed with dot product.
- Fusion: page-level RRF, `k=60`; raw BM25/cosine scores are not fused.
- Context defaults: at most four pages, 1,200 characters per page, and 3,600 excerpt characters total; limits are configurable.
- Citations preserve page ID, class, subject, chapter title when mapped, source PDF, physical PDF page, and mapped textbook-printed page when available. The `page_number_label` explicitly identifies the physical PDF page; printed folio is a separate field and is never substituted for it.

## Generation limitation

No generation model or API is configured. `UnavailableGenerator` returns `generation_unavailable`, no answer, and no generated citations; retrieved evidence and traceable citations remain available as separate fields. If retrieval returns no evidence, the pipeline returns `insufficient_evidence`. No answer-level abstention threshold has been calibrated, and retrieval relevance alone is not a factual-support guarantee.

## Smoke tests and demonstrations

Run with `D:\tutor\venv\Scripts\python.exe -m pytest tests/test_rag_pipeline.py -q`.

- **7 passed** (Physics, Chemistry, Mathematics, insufficient evidence, citation/page ID validation, restricted-page exclusion, and no-fabrication generator behavior).
- Test fixtures are synthetic or use existing development query text. Restricted-page exclusion is tested with a synthetic invalid-UTF8-JSON payload that must be filtered before JSON decoding; no restricted page text is used.
- Real retrieval/context demonstrations completed for `PCM11-PHY-001`, `PCM11-CHE-005`, and `PCM11-MAT-005`. Each returned four evidence items and status `generation_unavailable`; compact citation metadata was emitted without printing source excerpts.
- The test run emitted one pytest cache permission warning because `.pytest_cache` is not writable; all tests passed.

## Limitations

- This implementation retrieves evidence and builds context but cannot generate answers until a generation model is configured.
- Evidence snippets use lexical overlap for compact selection; formula-heavy OCR text may need better snippet selection.
- The eligible map omits unmapped pages in addition to restricted pages.
- The silver query set and retrieval metrics are development-only. No answer-level evaluation has been performed, so factual reliability is not established.
- Original source data, corpus, chunks, embeddings, labels, baseline outputs, and chapter map were left unchanged.
