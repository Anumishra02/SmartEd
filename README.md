# SmartEd — Evidence-Grounded AI Learning Platform

> **A portfolio project in applied AI engineering, information retrieval, NLP, scientific-document processing, backend engineering and data-science evaluation.**

SmartEd is a Class 11–12 Physics, Chemistry and Mathematics (PCM) learning platform. It combines a student-facing learning application with a research workspace for textbook retrieval, retrieval evaluation, evidence-grounded tutoring and scientific formula/document understanding.

The project is designed around a practical question: **how do we build an AI learning system whose answers, retrieval behavior and limitations can be inspected and evaluated—not merely demonstrated?**

---

## Product at a glance

- **74 authored chapter experiences** across Class 11 and 12 Physics, Chemistry and Mathematics.
- Chapter notes, original knowledge checks, answer feedback, progress tracking and spaced revision.
- A FastAPI backend and responsive browser application.
- A modular RAG pipeline with lexical and dense retrieval components.
- A shared retrieval evaluation framework with saved-ranking replay and an adapter for the application's actual retrieval path.
- A separate scientific-document research track for formula recognition and document extraction.
- An offline public-demo mode that does not require private NCERT source assets or an AI API key.

> **Honest capability boundary:** the public repository does not contain NCERT PDFs, extracted textbook content, page images, embeddings, private annotations or held-out evaluation data. Textbook page previews and the full local hybrid index require separately provisioned, hash-verified assets. Live AI generation requires a configured provider.

## Measured milestones

**Research status.** PCM-Bench now has 110 private AI-assisted development questions across Class 11 and 12 Physics, Chemistry and Mathematics. The CPU comparison used 61 chapter-disjoint development queries, including 53 answerable queries for ranking metrics. BM25 scored 0.515 nDCG@5 at 3.6 ms median query latency, and BM25 + BGE-small RRF scored 0.551 at 48.2 ms. The chapter-bootstrap interval for that difference includes zero. A CPU weak-supervision pilot sampled from 49 verified triplets and scored 0.437 nDCG@5 versus a matched pretrained MiniLM score of 0.461. See the [Milestone 5 report](docs/milestone5.md) for the comparison, tutor checks and reproduction commands, and the [gold evaluation protocol](docs/milestone4.md) for independent review.

**Evaluation reliability.** Milestone 6 re-ran BM25 and both pretrained hybrids and reproduced all 61 top-ten rankings for each. A blinded, AI-assisted textbook review raised per-system top-five judgment coverage from 25% to 98% on 12 selected questions. The BGE-small hybrid scored .802 nDCG@5 versus BM25's .723 on the 11 answerable cases in that subset. The training audit found mislabeled negatives and broad passage truncation. Live tutor answer quality remains unmeasured. See the [Milestone 6 report](docs/milestone6.md).

**Evidence-aware retrieval.** Milestone 7 audited all 49 weak-training triplets and replaced 14 unsuitable negatives. The 128-token head retained 17 of 49 checked training spans. Evidence-centered training retained all 49. On the same 61-query development release, frozen BGE-small sentence windows scored .622 nDCG@5 versus .405 with head truncation. MiniLM equation windows scored .529 versus .376. Corrected MiniLM fine-tuning gave mixed results across two CPU seeds, so the evaluation retains the frozen encoder. See the [Milestone 7 report](docs/milestone7.md) for the controlled runs and provider instructions.

**Deployment and retrieval selection.** BM25 is the lightweight application default. On the 11 answerable questions in Milestone 8’s reviewed development subset, the BGE-small hybrid scored .823 nDCG@5 at 60.9 ms median query latency. BM25 scored .741 at 4.9 ms. The public demo serves 74 original chapter notes and practice checks, with SQLite progress. A configured tutor can cite those notes. Live answer quality remains unmeasured. See the [Milestone 8 report](docs/milestone8.md) and the [public demo guide](docs/PUBLIC_DEMO.md).

## Screens and learning workflow

1. Select Class 11 or 12 and a PCM subject.
2. Open a chapter and study the authored notes.
3. Complete the chapter knowledge check and inspect feedback.
4. Track activity and revisit missed topics through the revision queue.
5. Where approved local textbook assets are provisioned, retrieve page-level evidence for tutor workflows.

The public offline demo deliberately abstains when the evidence or generation provider required for an answer is unavailable.

---

## Engineering highlights

### 1. Applied AI and RAG engineering

- Modular retrieval, context-building and generation-provider boundaries.
- BM25 is the application default. Set `SMARTED_RETRIEVAL=hybrid` with verified local assets and dense dependencies to use the existing MiniLM hybrid.
- MiniLM dense embeddings for semantic similarity experiments.
- Reciprocal Rank Fusion (RRF) to combine lexical and dense rankings.
- Page-level evidence assembly with class, subject, chapter and page provenance.
- Citation membership validation against the supplied retrieval context.
- Explicit unavailable/abstain behavior when evidence or a provider is missing.
- Image-input validation interfaces for multimodal tutoring workflows.

### 2. Information retrieval and evaluation

The Retrieval Evaluation Lab provides:

- Versioned JSONL query/judgment contracts.
- Split-leakage validation at chapter/topic-group level.
- Reviewer provenance and adjudication-state tracking.
- Precision@K, Recall@K, MRR and nDCG with explicit denominators.
- Duplicate-page handling and judged-coverage reporting.
- Saved-ranking replay for historical experiments.
- An application adapter that calls the same retrieval service used by the tutor.
- Retrieval-mode, fallback, scope-diagnostic and latency reporting.
- Input and code fingerprints in local experiment manifests.

**Why this matters:** an aggregate Recall@5 score can hide meaningful ranking changes. The evaluation lab compares the actual top-ranked pages produced by the application and retains per-query diagnostics.

### 3. Backend and product engineering

- Python 3.13 and FastAPI application/API structure.
- Modular monolith architecture with clear API, RAG, quiz, curriculum and evaluation boundaries.
- SQLite-backed local learner, quiz and revision persistence.
- Owner-scoped quiz access and separation of answer keys from pre-submission question payloads.
- Deterministic MCQ and short-answer evaluation, plus rubric-based partial credit.
- Docker packaging with a non-root runtime and health check.
- GitHub Actions CI for public-safe tests and offline container smoke testing.

### 4. Authentication implementation (in progress)

The authentication work is isolated in [PR #2](https://github.com/Anumishra02/SmartEd/pull/2), not yet merged into `main`.

The branch includes an initial implementation of:
- Argon2id password hashing.
- Email/password registration and login.
- Google Identity Services ID-token verification.
- Opaque, hashed server-side session tokens.
- Email-verification and password-reset token workflows.
- Guest-mode preservation and linking of existing guest learner progress.
- Responsive sign-in, registration, verification and recovery screens.

**Deployment status:** this is an implementation under review, not a production security certification. Live Google OAuth requires a configured client ID. Email verification and password recovery require a configured delivery provider. Before public account-based deployment, complete the production database migration, security review and end-to-end tests.

---

## Architecture

SmartEd is a **modular monolith**, not a microservices system.

```text
Browser application
       |
       v
FastAPI routes and request validation
       |
       +--------------------+----------------------+
       |                    |                      |
       v                    v                      v
Curriculum / student   Quiz engine             RAG pipeline
activity / revision    and sessions                 |
       |                    |                       v
       +--------------------+              Retrieval service
                            |               /             \
                            v              v               v
                      Local SQLite      BM25          MiniLM dense
                       persistence       lexical       retrieval
                            |               \             /
                            |                v           v
                            |           Reciprocal Rank Fusion
                            |                     |
                            |                     v
                            |             Eligible page evidence
                            |                     |
                            |                     v
                            |             Context construction
                            |                     |
                            |                     v
                            |            Generation provider
                            |
                            v
                   Progress and revision queue

Research workspace (local/protected)
       |
       +--> NCERT source processing and page mapping
       +--> Retrieval corpus/chunk/index generation
       +--> Retrieval experiment replay and diagnostics
       +--> Human adjudication and RAG evaluation
       +--> Formula/OCR/diagram benchmark experiments
```

### Repository layout

```text
SmartEd/
├── src/
│   ├── api/                 # FastAPI app, curriculum, browser assets, student store
│   ├── rag/                 # Retrieval, context building, generation and image validation
│   ├── quiz/                # Quiz engine, evaluation and session persistence
│   ├── evaluation/          # Dataset contracts, metrics, adapters and experiment runners
│   └── extraction/          # Scientific-document extraction and evaluation tools
├── tests/                   # Unit, integration and public-demo tests
├── docs/                    # Architecture, evaluation, setup and engineering decisions
├── reports/                 # Public-safe research reports and aggregate results
├── Dockerfile
├── requirements-app.txt     # Lightweight application environment
├── requirements-ci.txt     # Public-safe CI environment
└── README.md
```

---

## Retrieval experiments

The following results are from **24 usable development queries** with AI-assisted silver labels. One uncertain query was excluded. These are not human-adjudicated held-out test results.

| Retrieval system | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |
|---|---:|---:|---:|---:|
| BM25, 400-token chunks | 0.6875 | 0.7917 | 0.5307 | 0.5792 |
| BM25, 600-token chunks | 0.7083 | 0.7708 | 0.4973 | 0.5521 |
| BM25, 800-token chunks | 0.6667 | 0.7708 | 0.5016 | 0.5572 |
| MiniLM dense baseline | 0.6458 | 0.8333 | 0.4546 | 0.5504 |
| **Hybrid BM25-400 + MiniLM + RRF (k=60)** | **0.7500** | **0.8542** | **0.6076** | **0.6597** |

A later application-path replay on the same 24-query silver development sample reported:

| Actual application mode | Recall@5 | MRR@5 | nDCG@5 |
|---|---:|---:|---:|
| Hybrid | 0.7500 | 0.5965 | 0.6229 |
| Page-level BM25 fallback | 0.8542 | 0.5542 | 0.6131 |

The application replay also showed that top-five ranking order changed for 14 of 24 queries compared with the saved report, even though Recall@5 did not change. Scope diagnostics explained the changed rankings. This is why SmartEd records per-query ranking traces rather than reporting only one aggregate metric.

**Interpretation:** the sample is small and silver-labelled. It is useful for debugging and experiment design, not for selecting a final model or claiming tutoring accuracy. The human-reviewed retrieval pilot and frozen independent test split remain future validation work.

---

## Skills demonstrated

This project provides concrete evidence of work across several engineering disciplines.

| Area | Skills and techniques |
|---|---|
| **AI engineering** | RAG architecture, retrieval-augmented generation, evidence/context construction, provider abstraction, abstention behavior, multimodal input validation |
| **NLP and information retrieval** | BM25, sentence embeddings, semantic search, chunking experiments, RRF, ranking diagnostics |
| **Data science** | Dataset contracts, annotation provenance, train/dev/test separation, metric design, aggregation, experiment comparison, error analysis |
| **Evaluation engineering** | Precision@K, Recall@K, MRR, nDCG, judged coverage, replayable benchmarks, human-adjudication workflows |
| **Scientific document AI** | PDF processing, page mapping, formula extraction experiments, OCR benchmarking, bounding-box/crop evaluation, failure analysis |
| **Backend engineering** | Python, FastAPI, REST APIs, SQLite, data ownership, session handling, validation, modular architecture |
| **Security engineering** | Password hashing, opaque sessions, token hashing/expiry, account isolation, origin checks, rate limiting (initial implementation; further production review required) |
| **Frontend engineering** | Responsive HTML/CSS/JavaScript application, accessible forms, loading/error states, authentication UX and reduced-motion support |
| **DevOps and tooling** | Docker, non-root containers, health checks, GitHub Actions, dependency profiles, repository privacy checks |
| **Product engineering** | Student journeys, quiz lifecycle, feedback, progress tracking, spaced revision, offline-first demo behavior |

---

## Technology stack

**Backend:** Python 3.13, FastAPI, Pydantic, Uvicorn

**AI / NLP:** BM25, Sentence Transformers (MiniLM), embeddings, RAG, Reciprocal Rank Fusion, OpenAI-compatible provider interface

**Data / persistence:** SQLite for the current local application and quiz stores; JSONL evaluation datasets; JSON experiment manifests

**Scientific document processing:** PDF extraction, page provenance, formula/OCR experiments and benchmark tooling

**Frontend:** HTML, CSS, JavaScript, responsive UI, Google Identity Services integration on the authentication branch

**Infrastructure:** Docker, GitHub Actions, Git

---

## Run locally

### Windows PowerShell

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-app.txt
$env:PYTHONPATH = "src"
$env:SMARTED_DB = "data/smarted-demo.sqlite3"
python -m uvicorn api.main:app --app-dir src --host 127.0.0.1 --port 8765
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765).

### Docker

```bash
docker compose up --build -d
docker compose ps
```

Open [http://localhost:8000](http://localhost:8000).

### Useful endpoints

- `/api/health` — runtime capability summary.
- `/docs` — interactive API documentation.
- `/auth` — account authentication interface on the authentication branch.

---

## Evaluation and tests

Install the lightweight CI profile:

```bash
python -m pip install -r requirements-ci.txt
```

Run the public-safe test suite:

```bash
PYTHONPATH=src python -m pytest -q \
  tests/test_auth_store.py \
  tests/test_auth_api.py \
  tests/test_public_demo.py \
  tests/test_retrieval_evaluation.py \
  tests/test_rag_evaluation.py \
  tests/test_learning_platform.py \
  tests/test_quiz_phase2.py \
  tests/test_rag_pipeline.py
```

The repository's GitHub Actions workflow also builds and smoke-tests the offline Docker image.

See:
- [Public offline demo guide](docs/PUBLIC_DEMO.md)
- [Free deployment plan and prerequisites](docs/FREE_DEPLOYMENT.md)
- [Retrieval Evaluation Lab](docs/retrieval_evaluation_lab.md)
- [RAG answer-quality evaluation](docs/RAG_EVALUATION.md)
- [Scientific formula diagnosis](docs/research/scientific_formula_diagnosis.md)
- [Authentication setup](docs/AUTH_SETUP.md)
- [Platform and engineering assessment](docs/learning_platform.md)

---

## Data privacy and reproducibility

The following assets must remain outside the public repository:

- NCERT source PDFs and licensed textbook content.
- Extracted page text, page images, chunks and embeddings.
- Private query datasets, reviewer annotations and answer adjudications.
- Student accounts, credentials, session tokens and real student records.
- API keys, OAuth client secrets, SMTP/email API credentials and deployment secrets.

Only code, synthetic fixtures, documentation and sanitized aggregate metrics belong in the public repository. Evaluation datasets used for tuning must remain separate from independently frozen test data.

---

## Known limitations and next milestones

- The current application database layer is SQLite-oriented. **Do not deploy account-based use on an ephemeral filesystem.** A production-style hosted deployment needs a managed persistent database and a tested migration from SQLite.
- Free web hosts may sleep and may discard local filesystem changes. A free-tier deployment is suitable for a portfolio/demo, not a school production service.
- Google OAuth remains in testing until its authorized origins and test-user/publishing configuration are completed.
- Email verification and password recovery need a production email delivery provider.
- Authentication has not yet had a full independent security review.
- The retrieval pilot needs human-reviewed labels and an independently frozen test set.
- RAG answer quality needs human claim-to-evidence adjudication.
- Formula, chemical-structure and ray-diagram evaluation needs final benchmark results.
- Mastery and learning-gain claims require longitudinal, consented student data and calibration.

### Roadmap

1. Complete authentication security review and end-to-end OAuth/email tests.
2. Migrate learner, quiz and auth persistence to a managed PostgreSQL database with tested migrations.
3. Deploy a free public portfolio demo with persistent storage and honest capability boundaries.
4. Complete the human-reviewed retrieval pilot and independent test evaluation.
5. Publish human-adjudicated RAG and scientific-document evaluation reports.
6. Complete performance, accessibility, security and browser-level release checks.

---

## Project status

SmartEd is a working offline learning MVP with a substantial applied-AI evaluation/research foundation. Account authentication and premium auth UX are under review in [PR #2](https://github.com/Anumishra02/SmartEd/pull/2). A public demo deployment and production account service are not yet complete.

**Built to demonstrate engineering judgment: measurable behavior, traceable evidence, reproducible experiments and explicit limitations.**
