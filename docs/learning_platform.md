# SmartEd learning platform and engineering assessment

SmartEd is a local Class 11–12 Physics, Chemistry, and Mathematics web application. The library contains 74 original chapter study notes and one original knowledge check per chapter. Mixed practice uses up to ten checks from the selected subject and prioritises due revision topics, then unattempted chapters. Across the verified local workspace, the reader and tutor have access to 1,615 mapped textbook pages. Nine Chemistry chapters in Class 12 have no mapped source pages and still have original study notes and practice.

## Run and use

Run from the repository root with the existing Windows virtual environment.

```powershell
& .\venv\Scripts\python.exe -m uvicorn api.main:app --app-dir src --host 127.0.0.1 --port 8765
```

Open `http://127.0.0.1:8765`. On a fresh environment, install `requirements.txt` first. The browser UI and API share the same origin. Student activity persists in `data/smarted/students.sqlite3`, or the SQLite file specified by `SMARTED_DB`. The student session uses an opaque, HTTP-only, same-site cookie backed by that database. Copying a user-visible quiz URL to another browser does not grant that browser access to the quiz.

1. Choose a class and open a chapter in the study library.
2. Read the study note and, where available, open original textbook pages. Save the chapter or mark it complete.
3. Complete the chapter’s knowledge check or choose mixed practice by subject. Feedback shows the correct response after submission.
4. Open Revision to revisit a missed chapter. Reveal the study note and record whether you recalled it.
5. Open Progress for study activity, recent submissions, and subject practice estimates.

The Ask Tutor screen returns relevant local excerpts and original chapter notes without a model key. To enable AI tutoring and AI-generated practice, set `OPENAI_API_KEY` and `OPENAI_TEXT_MODEL` in the server process, then restart it. Set `OPENAI_VISION_MODEL` to enable photo questions. `OPENAI_BASE_URL` and `OPENAI_TIMEOUT_SECONDS` are optional. When configured, the provider receives the question and eligible evidence excerpts. Photo requests also send an image to the provider. Local practice, chapter notes, revision, and progress work with no provider.

API documentation is available at `/docs`. The main entry point is [the application module](../src/api/main.py).

## Algorithm and technology decisions

| Area | Implementation | Evidence and decision |
| --- | --- | --- |
| Retrieval | Existing MiniLM cosine rankings and BM25 fused by page with RRF (`k=60`). The local catalog falls back to BM25 when dense assets are unavailable. | On 24 AI-assisted development queries, the hybrid run reached Recall@5 of **0.75**, compared with **0.6875** for the matching BM25-400 run and **0.6458** for MiniLM. Evaluate human-labelled queries before making production quality claims. [Local benchmark](../reports/hybrid_rrf_v1.md) · [RRF paper](https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf) |
| Scientific notation | Verified original-page PNGs retain equations, diagrams, and page numbering. Extraction experiments stay in their separate development runner. | The saved PP-FormulaNet baseline returned **7/26** normalized exact matches. Several crops also clipped notation. Student-visible content therefore uses authored notes and the original page when a formula matters. [Crop diagnosis](research/formula_recognizer_comparison.md) |
| Tutoring | Reused the existing structured generation interface and page-ID validation. Excerpts and original study notes remain available offline. | Evidence IDs establish provenance. Correctness and support for each generated claim require human evaluation. The local runtime has no live provider configured, so generated text and photo interpretation still need live-model verification. |
| Assessment | Original, deterministic multiple-choice keys with server-side explanations. The optional AI route uses the existing evidence and quiz-schema validation. | Curriculum scores are comparable within this question bank. A single chapter check provides one observation. AI question quality and distractor validity require review before use in consequential assessment. |
| Student modelling | A Beta(2,2) prior yields the subject practice estimate `(correct + 2) / (distinct + 4)` from the latest graded response to each distinct original item. It appears after three distinct items. | The estimate is transparent with sparse data and avoids increasing the denominator on repeat attempts. It measures observed practice rather than calibrated mastery. Consider fitting Bayesian Knowledge Tracing or IRT after collecting enough consented, longitudinal, skill-labelled data and checking calibration on held-out learners. [Knowledge tracing study](https://pmc.ncbi.nlm.nih.gov/articles/PMC10925631/) |
| Revision | Missed checks enter the queue. Self-reported recall advances intervals of 1, 3, 7, 14, and 30 days. A missed recall restarts the schedule. | Distributed practice has empirical support. The chosen schedule is an engineering baseline to evaluate against delayed recall in this population. [Distributed practice review](https://pubmed.ncbi.nlm.nih.gov/16719566/) |
| Application | FastAPI, SQLite, and a progressively responsive browser UI. Quiz storage rejects duplicate submissions at the database update. | A local modular application reuses the current code and data. Public school deployment would require account recovery, stronger identity and authorization, privacy controls for student data, operational monitoring, and ongoing content review. |

## Assets and evaluation scope

The local textbook map, corpus, chunks, cached MiniLM model, and source PDFs are optional assets for offline study notes and practice. Source pages use the existing active-PDF registry and hash verification. When the textbook map is absent, the app still has all original chapter notes and knowledge checks. Existing retrieval and formula benchmarks retain their published protocols and scope.

The question bank provides an introductory check per chapter. A school release needs deeper difficulty-graded practice, accessibility validation with students, and independent evaluation by subject, class, and input modality. Live providers require separate evaluation of citation entailment, answer correctness, and abstention. Compare revision schedules using delayed recall rather than course completion alone.
