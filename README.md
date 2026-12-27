# SmartEd — Multimodal AI Learning Platform

SmartEd is a working Class 11–12 Physics, Chemistry and Mathematics learning application and an applied-AI engineering research project. The public checkout runs in **offline demo mode** without NCERT source files, local embeddings or an API key. It includes 74 authored chapter notes and knowledge checks, quiz sessions, feedback, progress tracking and revision.

**Quick start (Windows PowerShell):**

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-app.txt
$env:PYTHONPATH = 'src'
python -m uvicorn api.main:app --app-dir src --host 127.0.0.1 --port 8765
```

Open [SmartEd](http://127.0.0.1:8765). See [the fresh-clone and Docker demo guide](docs/PUBLIC_DEMO.md), [account authentication setup](docs/AUTH_SETUP.md), [platform and engineering assessment](docs/learning_platform.md), and [portfolio release plan](docs/PORTFOLIO_RELEASE_PLAN.md).

**Capability boundaries:** Original notes, curriculum practice, feedback, revision and progress work offline. Textbook page images and dense retrieval require separately provisioned, hash-verified local NCERT assets. Live text/image generation and AI quiz creation require a configured provider.

## Contents

- [Problem and goal](#problem-and-goal)
- [Current capabilities](#current-capabilities)
- [Architecture](#architecture)
- [Retrieval approach](#retrieval-approach)
- [Development retrieval results](#development-retrieval-results)
- [Quiz engine](#quiz-engine)
- [Repository structure](#repository-structure)
- [Setup](#setup)\n- [Public offline demo](docs/PUBLIC_DEMO.md)
- [RAG answer-quality evaluation](docs/RAG_EVALUATION.md)
- [Provider configuration](#provider-configuration)
- [Local data and index requirements](#local-data-and-index-requirements)
- [Testing and evaluation status](#testing-and-evaluation-status)
- [Limitations](#limitations)
- [Roadmap](#roadmap)

## Problem and goal

Students often need more than a generic answer. They need explanations grounded in their prescribed textbook, practice questions that match the topic and difficulty, feedback on their answers, and a way to identify topics that need revision.

SmartEd is being developed around this learning loop:

1. A student submits a doubt.
2. The retrieval layer finds relevant textbook evidence.
3. The RAG layer builds a context from the retrieved evidence.
4. A configured generation provider can use that context to produce an answer with references.
5. The quiz engine can create an assessment from retrieved evidence.
6. Submitted answers are evaluated and stored in a quiz session.
7. Missed chapter checks populate a revision queue. Activity and original question-bank results inform the progress dashboard.

The intended input modalities include text and images. Voice input/output is a future extension, not a current working feature.

## Current capabilities

### Implemented

- **PCM corpus preparation:** A local NCERT corpus was prepared with 2,211 page records across Class 11 and Class 12 Physics, Chemistry, and Mathematics. The source material and derived corpus are not included in this repository.
- **Hybrid retrieval:** BM25 lexical retrieval and MiniLM dense retrieval are combined with page-level Reciprocal Rank Fusion (RRF).
- **Evidence construction:** Retrieved pages are assembled into context with available class, subject, chapter, page-number, and page-ID metadata.
- **Retrieval filtering:** Retrieval is restricted to the eligible, mapped page set. Restricted records are excluded.
- **Citation validation:** The RAG pipeline checks that cited evidence corresponds to the supplied retrieval context.
- **Generation interface:** A provider interface and environment-based OpenAI-compatible provider configuration are present.
- **Image input validation:** Image input handling and validation interfaces are present.
- **Quiz generation interface:** The quiz engine supports MCQ and short-answer question workflows using retrieved evidence.
- **Answer evaluation:** Deterministic MCQ option matching, normalized exact-match short-answer evaluation, and rubric-based partial credit are supported. A semantic evaluator can be supplied through the evaluator interface; semantic grading is not claimed as active by default.
- **Quiz sessions:** SQLite-backed session management stores quiz state and separates answer keys from the pre-submission question view. Duplicate submissions are prevented, and feedback is made available after submission.
- **Unavailable-provider handling:** When a generation provider is not configured, the system reports generation as unavailable instead of inventing a generated answer or quiz.

### Public deployment and evaluation

- A public school deployment still needs managed sign-in, account recovery, privacy controls, and operations support.
- Live text and photo tutoring require provider configuration and separate model-quality evaluation.
- Subject practice estimates need longitudinal calibration before they can support mastery claims.

## Architecture

The current code is organized as a modular Python backend:

```text
Student request
      |
      v
RAG pipeline
      |
      +--> Hybrid retriever
      |       |
      |       +--> BM25 lexical retrieval
      |       |
      |       +--> MiniLM dense retrieval
      |       |
      |       +--> Page-level Reciprocal Rank Fusion
      |
      v
Eligible evidence and context builder
      |
      v
Generation provider interface
      |
      v
Answer / unavailable status with evidence references


Quiz request
      |
      v
Quiz engine
      |
      +--> Retrieve eligible evidence
      +--> Request question generation from provider
      +--> Validate question structure and evidence references
      |
      v
Quiz session manager (SQLite)
      |
      +--> Keep answer key separate before submission
      +--> Evaluate submitted answers
      +--> Return feedback after submission
```

This is a **modular monolith**. The current repository does not implement a microservices deployment.

## Retrieval approach

SmartEd uses three retrieval components:

1. **BM25:** Sparse lexical retrieval for matching terms and textbook wording.
2. **MiniLM embeddings:** Dense semantic retrieval using `sentence-transformers/all-MiniLM-L6-v2`.
3. **Reciprocal Rank Fusion:** Combines the rankings from BM25 and dense retrieval. The selected development configuration uses page-level RRF with `k = 60`.

The selected hybrid configuration is BM25 with 400-token chunks, MiniLM dense retrieval, and page-level RRF (`k=60`). Results are deduplicated at page level and filtered to the eligible mapped page set.

## Development retrieval results

The following are the recorded results on the project's **24 usable development queries**. One uncertain query was excluded. The labels were AI-assisted silver labels; they were not human-verified held-out test labels.

| Retrieval system                          |   Recall@5 |  Recall@10 |     MRR@10 |    nDCG@10 |
| ----------------------------------------- | ---------: | ---------: | ---------: | ---------: |
| BM25, 400-token chunks                    |     0.6875 |     0.7917 |     0.5307 |     0.5792 |
| BM25, 600-token chunks                    |     0.7083 |     0.7708 |     0.4973 |     0.5521 |
| BM25, 800-token chunks                    |     0.6667 |     0.7708 |     0.5016 |     0.5572 |
| MiniLM dense baseline                     |     0.6458 |     0.8333 |     0.4546 |     0.5504 |
| **Hybrid BM25-400 + MiniLM + RRF (k=60)** | **0.7500** | **0.8542** | **0.6076** | **0.6597** |

The selected hybrid configuration improved all four reported metrics over the corresponding BM25-400 baseline and the dense baseline.

**How to interpret these results:**

- These are development results, not a final independent benchmark.
- The query labels were AI-assisted and have not been fully human-verified.
- There is no human-verified held-out retrieval test set represented by this table.
- The results should not be interpreted as a guarantee of answer correctness or learning improvement.

## Quiz engine

The quiz package provides the backend workflow for evidence-grounded assessments.

Current supported behavior includes:

- MCQ and short-answer question types.
- Configurable question count, class, subject, topic/chapter, and difficulty.
- Retrieval of eligible evidence before generation.
- Validation of generated question structure and evidence references.
- Deterministic MCQ option matching.
- Normalized exact-match short-answer evaluation.
- Rubric-based partial credit.
- Handling of missing or invalid answers.
- SQLite-backed quiz sessions.
- Separation of answer keys from the question view before submission.
- Prevention of duplicate submissions.
- Feedback returned after submission.

The default practice route draws from the original question bank. The optional generation route uses the evidence-grounded quiz engine and requires a configured provider.

## Repository structure

```text
SmartEd/
├── .gitignore
├── README.md
├── requirements.txt
└── src/
    ├── api/              # Student API, browser UI, curriculum and progress
    ├── rag/
    │   ├── __init__.py
    │   ├── context_builder.py
    │   ├── generator.py
    │   ├── image_input.py
    │   ├── pipeline.py
    │   └── retriever.py
    └── quiz/
        ├── __init__.py
        ├── engine.py
        ├── evaluator.py
        └── session.py
```

## Setup

Use the lightweight application profile for the offline student product:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-app.txt
$env:PYTHONPATH = 'src'
python -m uvicorn api.main:app --app-dir src --host 127.0.0.1 --port 8765
```

The larger `requirements.txt` profile includes PyTorch and Sentence Transformers for local dense-retrieval experiments. OCR tooling has a separate `requirements-mineru.lock.txt` environment. These research stacks are not required for the public offline demo. `requirements-ci.txt` is the lightweight test profile used by GitHub Actions.

For Docker, see [Public offline demo](docs/PUBLIC_DEMO.md). To enable live text or image generation, configure the provider variables below. [Provider and server setup](docs/learning_platform.md#run-and-use).

## Provider configuration

The provider reads the following environment variables.

| Variable                 | Purpose                                                                |
| ------------------------ | ---------------------------------------------------------------------- |
| `OPENAI_API_KEY`         | API key for the configured OpenAI-compatible provider                  |
| `OPENAI_TEXT_MODEL`      | Text-generation model identifier                                       |
| `OPENAI_VISION_MODEL`    | Vision model identifier, if a compatible vision workflow is configured |
| `OPENAI_BASE_URL`        | Optional provider-compatible API base URL                              |
| `OPENAI_TIMEOUT_SECONDS` | Optional request timeout                                               |

A valid provider account, model access, and configuration are required for live generation. No API key is included in this repository.

The presence of a provider interface does not by itself demonstrate that live text or vision generation works. Verify provider configuration and run an end-to-end check before describing those features as operational.

## Local data and index requirements

The NCERT source PDFs, extracted page text, page images, retrieval chunks, embeddings, and local indexes are intentionally excluded from this public repository.

The development corpus contains 2,211 page records:

| Dimension   |     Count |
| ----------- | --------: |
| Class 11    |     1,027 |
| Class 12    |     1,184 |
| Physics     |       682 |
| Chemistry   |       678 |
| Mathematics |       851 |
| **Total**   | **2,211** |

The local runtime uses the approved corpus and retrieval assets at the paths expected by the retriever. The build scripts under `src/` operate on local source material. The original chapter notes, offline practice, and progress tracking are available without these assets.

## Testing and evaluation status

Before the platform release, the repository recorded the following backend test results.

| Test scope                      |    Result |
| ------------------------------- | --------: |
| RAG and image-input phase suite | 12 passed |
| Quiz phase suite                | 14 passed |
| Full project test suite         | 75 passed |

The full-suite run used a project-local pytest temporary directory. These results demonstrate software behavior covered by the tests; they are **not model accuracy scores**, and they do not prove that a live provider is configured.

The platform integration suite covers a browser-scoped profile, private quiz ownership, feedback, revision, and concurrent submission protection. The local browser verification exercised navigation, practice, and original page rendering on desktop and mobile.

## Limitations

- Textbook coverage depends on the approved local edition and page map. Nine Class 12 Chemistry chapters currently have original study material and no mapped textbook pages.
- The question bank provides one introductory check per chapter. Difficulty is configurable for provider-generated practice.
- Browser profiles are local to the SmartEd server and browser session.
- Development retrieval metrics come from a small AI-assisted query set. A public release needs independent content and model evaluation.

## Roadmap

1. Expand the original practice bank by topic and difficulty and review the NCERT coverage gaps.
2. Evaluate generated text and image answers with human-verified evidence and notation checks.
3. Calibrate practice estimates and measure revision effectiveness with delayed recall.
4. Add managed identity and deployment controls for a school release.
- **Student workspace:** FastAPI and a browser interface for 74 chapters, saved lessons, offline practice, evidence search, progress, and scheduled revision.
- **Student sessions:** Browser-scoped profiles and persistent SQLite history, including owner-scoped assessment access.
