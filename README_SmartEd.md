# Personalized SmartEd — Multimodal AI Learning Assistant

Personalized SmartEd is a modular Python backend foundation for an AI-assisted learning system focused on **NCERT Class 11–12 Physics, Chemistry, and Mathematics (PCM)**.

The project combines hybrid information retrieval, retrieval-augmented generation (RAG), evidence and citation checks, and a quiz engine with persistent assessment sessions. Its longer-term goal is to use student performance to identify knowledge gaps and recommend targeted revision.

> **Project status:** The retrieval and backend foundations, RAG interfaces, and quiz/session engine have been implemented and tested. This repository does not currently include a user interface, a FastAPI application, or the local NCERT corpus and retrieval indexes. Live answer generation and image understanding require a configured provider and have not been established as operational by the current project tests.

## Contents

- [Problem and goal](#problem-and-goal)
- [Current capabilities](#current-capabilities)
- [Architecture](#architecture)
- [Retrieval approach](#retrieval-approach)
- [Development retrieval results](#development-retrieval-results)
- [Quiz engine](#quiz-engine)
- [Repository structure](#repository-structure)
- [Setup](#setup)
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
7. Future student-modelling and recommendation components can use assessment history to guide revision.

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

### Not yet implemented as a complete product

- Student-facing web or mobile interface.
- FastAPI service or public API.
- User authentication and production authorization.
- Operational live text generation and image understanding.
- Voice speech-to-text and text-to-speech.
- Student mastery modelling and personalized recommendations.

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

| Retrieval system | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |
|---|---:|---:|---:|---:|
| BM25, 400-token chunks | 0.6875 | 0.7917 | 0.5307 | 0.5792 |
| BM25, 600-token chunks | 0.7083 | 0.7708 | 0.4973 | 0.5521 |
| BM25, 800-token chunks | 0.6667 | 0.7708 | 0.5016 | 0.5572 |
| MiniLM dense baseline | 0.6458 | 0.8333 | 0.4546 | 0.5504 |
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

Question generation depends on a configured provider. Without one, the engine reports that generation is unavailable; it does not create fabricated questions.

## Repository structure

```text
SmartEd/
├── .env.example
├── .gitignore
├── README.md
├── requirements.txt
└── src/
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

The commands below use Windows PowerShell. Run them from the repository root.

### 1. Create and activate a virtual environment

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 2. Install dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

The dependency versions are pinned to the versions used in the development environment. PyTorch and Sentence Transformers are large dependencies; installation time and disk usage can be significant.

### 3. Configure environment variables

Copy the example file:

```powershell
Copy-Item .env.example .env
```

Set the required values in your local environment or use a local secrets manager. Do not commit `.env` or put a real API key in `.env.example`.

The current provider integration reads environment variables. Creating `.env` alone does not guarantee that the variables are loaded into the process; make sure your chosen environment setup exports them before running the application code.

## Provider configuration

The example configuration lists these variables:

| Variable | Purpose |
|---|---|
| `OPENAI_API_KEY` | API key for the configured OpenAI-compatible provider |
| `OPENAI_TEXT_MODEL` | Text-generation model identifier |
| `OPENAI_VISION_MODEL` | Vision model identifier, if a compatible vision workflow is configured |
| `OPENAI_BASE_URL` | Optional provider-compatible API base URL |
| `OPENAI_TIMEOUT_SECONDS` | Optional request timeout |

A valid provider account, model access, and configuration are required for live generation. No API key is included in this repository.

The presence of a provider interface does not by itself demonstrate that live text or vision generation works. Verify provider configuration and run an end-to-end check before describing those features as operational.

## Local data and index requirements

The NCERT source PDFs, extracted page text, page images, retrieval chunks, embeddings, and local indexes are intentionally excluded from this public repository.

The development corpus contains 2,211 page records:

| Dimension | Count |
|---|---:|
| Class 11 | 1,027 |
| Class 12 | 1,184 |
| Physics | 682 |
| Chemistry | 678 |
| Mathematics | 851 |
| **Total** | **2,211** |

The local runtime needs the corresponding approved corpus and retrieval assets at the paths expected by the retriever configuration. Those assets are not created by `pip install`, and this repository does not currently include a public corpus-download or index-build command. Do not use copyrighted textbook files or derived content unless you have the necessary rights to do so.

## Testing and evaluation status

The recorded software test results are:

| Test scope | Result |
|---|---:|
| RAG and image-input phase suite | 12 passed |
| Quiz phase suite | 14 passed |
| Full project test suite | 75 passed |

The full-suite run used a project-local pytest temporary directory. These results demonstrate software behavior covered by the tests; they are **not model accuracy scores**, and they do not prove that a live provider is configured.

Test files and local evaluation artifacts are not included in this initial public source snapshot.

## Limitations

- There is no user-facing UI or API entry point in this repository.
- The local NCERT corpus and retrieval indexes are not included.
- Live text generation depends on external provider configuration.
- Image validation/input handling exists, but live image understanding has not been demonstrated as operational.
- Voice input and output are not implemented.
- The retrieval metrics are based on a small AI-assisted development query set, not a human-verified held-out benchmark.
- No student mastery model or recommendation model has been implemented yet.
- SQLite session persistence is a backend foundation, not a complete multi-user production data service.

## Roadmap

Planned work, subject to implementation and evaluation:

1. **Student modelling:** Implement Bayesian Knowledge Tracing (BKT) to estimate topic mastery from sequences of student responses.
2. **Mistake analysis:** Add transparent, rule-based error categories such as concept misunderstanding, formula selection, calculation, question interpretation, unanswered, and uncertain.
3. **Progress tracking:** Track student performance by topic and require sufficient evidence before flagging a weak topic.
4. **Personalized recommendations:** Recommend topics and revision activities based on observed performance.
5. **Adaptive practice:** Adjust question difficulty based on measured performance.
6. **Spaced revision:** Add an SM-2-inspired review schedule and evaluate whether it improves retention.
7. **Multimodal experience:** Integrate and test real text, image, and voice providers.
8. **Application layer:** Add a FastAPI service, authentication, privacy controls, and a student-facing interface.
9. **Evaluation and release:** Build a human-verified held-out evaluation set, measure end-to-end behavior, and document deployment.

IRT or supervised models such as Random Forest or XGBoost should only be considered when enough suitable student-response data is available for meaningful calibration and validation.

---

**SmartEd is an evolving learning-assistant project.** Its current release focuses on the retrieval, evidence, and assessment backend foundations; personalization and a complete multimodal student experience remain planned work.
