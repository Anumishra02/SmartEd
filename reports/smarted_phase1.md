# SmartEd Phase 1 — Text and Image Doubt Solver

## Architecture and request flow

The existing eligible-page retrieval path remains in place: BM25-400 plus the saved normalized MiniLM index, page-level max aggregation, and RRF `k=60`. Retrieval is filtered to the same 1,615 chapter-map page IDs and can scope results to Physics, Chemistry, Mathematics, and Class 11 or 12. Excluded page rows are filtered by ID before page text is decoded.

Text flow: validate subject/class/question/history → retrieve and build compact evidence → call a configured text provider → validate returned page IDs against supplied citations → return a structured response.

Image flow: validate MIME type, byte size, image dimensions and decodeability in memory → ask the configured vision provider to extract the question and visible observations → retrieve NCERT evidence for the extracted question → ask the vision-capable provider to explain using the image and supplied evidence → validate citations. Student images are processed in memory and are not written to the repository or corpus.

Visual observations are returned separately from textbook-supported claims. The model is instructed that conversation history and visual observations are not sources for textbook facts. Citation objects and physical page numbers are copied from retrieved evidence; model-generated metadata is not trusted. Citations that reference pages absent from supplied evidence cause an abstention with `invalid_provider_citations`.

## Files created or modified

- Modified `src/rag/generator.py`: provider protocol, unavailable behavior, optional OpenAI-compatible text/vision implementation, safe provider error handling, and environment configuration.
- Modified `src/rag/pipeline.py`: structured text/image tutoring methods, request validation, evidence/citation checks, and graceful unavailable/insufficient-evidence states.
- Modified `src/rag/retriever.py`: optional class and subject filtering; default retrieval configuration remains BM25-400 + MiniLM + RRF k=60.
- Created `src/rag/image_input.py`: in-memory JPEG/PNG/WebP validation, 10 MB limit, and data-URI conversion.
- Modified `tests/test_rag_pipeline.py`: mock-based text, image, provider, citation, abstention, and restricted-page tests.
- Created `reports/smarted_phase1.md`.

No dependencies were installed. The venv already contains Pillow, OpenAI SDK, and HTTPX. No corpus, chunks, embeddings, chapter map, silver labels, or evaluation outputs were changed.

## Provider configuration

The OpenAI-compatible provider is opt-in. Configuration is read only from environment variables; none are embedded in source code. Required names for text generation are `OPENAI_API_KEY` and `OPENAI_TEXT_MODEL`. Image requests additionally require `OPENAI_VISION_MODEL`. Optional names are `OPENAI_BASE_URL` and `OPENAI_TIMEOUT_SECONDS` (default 30 seconds, accepted range 1–120). The configured vision model must support image input and structured JSON output. Provider SDK errors are sanitized before they reach responses.

At implementation time, no `OPENAI_*` provider variables were present in the process environment and no `.env` configuration file was found. No local generation model is available/configured. Therefore **real text generation and real image understanding/generation are not operational**; only the interfaces and mock-provider paths are active. No API request was made and no model was downloaded.

## Response format

Text and image responses share: `status`, `question`, `subject`, `class`, `answer`, `explanation`, `citations`, `retrieved_evidence_count`, `evidence`, `input_modality`, `provider`, `model`, `error`, `abstention_reason`, and `visual_observations`. Available statuses include `ok`, `generation_unavailable`, `insufficient_evidence`, `image_unreadable`, `provider_error`, and `invalid_provider_citations`.

Image input accepts JPEG, PNG, and WebP. Invalid/mismatched formats, corrupt files, and oversized files are rejected. Upload data is held in memory only.

## Tests and integration check

Run with `D:\tutor\venv\Scripts\python.exe -m pytest tests/test_rag_pipeline.py -q`.

- **12 tests passed**. Coverage includes Physics, Chemistry, Mathematics, image validation, mock image extraction, unreadable images, missing provider configuration, provider timeout/error sanitization, fabricated citations, insufficient evidence, citation metadata, and restricted-page filtering.
- The test run emitted one pytest cache permission warning (`.pytest_cache` is not writable); it did not affect the result.
- An integration check using the existing Physics development query retrieved four evidence pages and four citations, then returned `generation_unavailable` with no answer. A valid in-memory PNG request returned `generation_unavailable` with no vision provider configured. These are retrieval/interface checks, not answer-quality evaluations.

## Local demonstration

From `D:\tutor`, with the project venv:

```python
import sys
sys.path.insert(0, "src")
from rag.pipeline import RAGPipeline

pipeline = RAGPipeline()
result = pipeline.ask_text(
    "How does the derivative sign identify a local minimum?",
    subject="Mathematics",
    grade=12,
)
print(result["status"], result["citations"])
```

Without provider configuration this returns evidence and citations with `generation_unavailable`; it does not invent an answer. To enable generation, set the required environment variable names in the process environment to values from an approved provider/model deployment. Do not paste credentials into source files or logs.

## Limitations

- Real text and vision generation need a configured compatible provider and model. No free-tier availability is assumed.
- Vision extraction and answers were tested with mocks only; no real image understanding was claimed or evaluated.
- Retrieval relevance does not establish factual answer support. Answer-level abstention thresholds and answer quality have not been calibrated or evaluated.
- Image understanding may misread handwriting, equations, or diagrams; the pipeline reports visual observations separately and requires retrieved citations for textbook claims.
- The development query set is not a held-out test set. The retrieval and evidence pipeline is not certified as factually reliable.
