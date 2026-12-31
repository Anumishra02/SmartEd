<div align="center">

# SmartEd

**A study workspace for Class 11 & 12 Physics, Chemistry and Mathematics.**

Explore the library, practise by chapter, get help grounded in study evidence, and return to the topics you need to revise.

[Run the demo](#run-smarted) · [Tour the app](#the-student-experience) · [See the results](#what-the-retrieval-experiments-showed) · [Explore the architecture](#how-it-works)

[![SmartEd CI](https://github.com/Anumishra02/SmartEd/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Anumishra02/SmartEd/actions/workflows/ci.yml)

<img src="docs/media/smarted-overview.webp" alt="SmartEd's study workspace with its night landscape, class selector and library entry point" width="1200">

**74 original chapter notes and knowledge checks** &nbsp;·&nbsp; **6 subject shelves** &nbsp;·&nbsp; **Offline demo**

</div>

## The student experience

| Workflow | What you can do |
| --- | --- |
| **Find a chapter** | Browse Physics, Chemistry and Mathematics shelves for each class. Search by chapter and save chapters to revisit. |
| **Study and practise** | Read original notes, take chapter checks or curriculum quizzes, and see feedback after submitting. |
| **Track and revise** | Mark lessons complete, see activity and practice progress, and review topics missed in chapter checks. |
| **Ask the tutor** | Find relevant notes offline. An explicitly configured provider enables answers with source references, photo questions and AI-generated practice. |
| **Read a textbook** | Open a registered local volume as a book, turn pages by click or drag, jump to a chapter, zoom, select text, bookmark pages and resume reading. |

<div align="center">
<img src="docs/media/smarted-library.webp" alt="The SmartEd library with class and subject filters, chapter search, and three subject shelves" width="1200">
</div>

The public demo uses original study material and works in guest mode without an API key. Textbook page rendering uses separately registered local PDFs. Email and Google sign-in have their own configuration. See the [demo walkthrough](docs/PUBLIC_DEMO.md), [provider setup](docs/milestone8.md#provider-setup-and-tutor-evaluation), and [authentication setup](docs/AUTH_SETUP.md).

## Run SmartEd

Clone the repository and enter it.

```bash
git clone https://github.com/Anumishra02/SmartEd.git
cd SmartEd
```

**Docker**

```bash
docker compose up --build
```

Open [localhost:8000](http://127.0.0.1:8000). Compose binds to loopback and keeps progress in a named SQLite volume.

<details>
<summary><strong>Run with Python 3.13</strong></summary>

**Windows PowerShell**

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-demo.txt
.\.venv\Scripts\python.exe -m uvicorn api.main:app --app-dir src --host 127.0.0.1 --port 8765
```

**macOS / Linux**

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-demo.txt
.venv/bin/python -m uvicorn api.main:app --app-dir src --host 127.0.0.1 --port 8765
```

Open [localhost:8765](http://127.0.0.1:8765). Use `/api/health` to check the active mode and `/docs` to inspect the API.

</details>

See the [fresh-clone and Docker guide](docs/PUBLIC_DEMO.md) for deployment settings and [the hosting guide](docs/FREE_DEPLOYMENT.md) for persistence requirements.

## How it works

```mermaid
flowchart LR
    UI["Student workspace"] --> API["FastAPI"]
    API --> Study["Library, practice and revision"]
    Study --> SQL[("SQLite progress and sessions")]
    API --> Reader["Textbook reader"]
    Reader --> PDF["Registered local PDFs"]
    API --> Retrieval["Grade- and subject-scoped retrieval"]
    Notes["Original notes"] --> Retrieval
    Pages["Optional local textbook index"] --> Retrieval
    Retrieval --> Context["Bounded source excerpts"]
    Context --> Offline["Offline study references"]
    Context --> Model["Configured text or vision provider"]
    Model --> Checks["Citation membership checks"]
```

| Area | Stack and scope |
| --- | --- |
| **Product** | FastAPI, Pydantic, SQLite, native browser modules, CSS custom properties, Lenis and GSAP. |
| **Retrieval** | BM25 for the default textbook retrieval path. Optional MiniLM dense retrieval with page-level reciprocal rank fusion. BGE-small is evaluated in research experiments. |
| **Tutor and assessment** | Bounded evidence, an optional OpenAI-compatible provider, citation membership checks, and SQLite-backed practice sessions. |
| **Document intelligence** | PyMuPDF rendering and word geometry in the reader. Separate extraction, formula scoring and corpus audit workflows. |
| **Evaluation and delivery** | Saved-ranking and application replay, blinded relevance pooling, pytest, GitHub Actions and a CPU-oriented Docker image. |

Browse the [student application](src/api), [RAG pipeline](src/rag), [assessment engine](src/quiz), [evaluation tools](src/evaluation), or [document extraction](src/extraction).

## What the retrieval experiments showed

The latest comparison ran five configurations on CPU against the same eligible pages. The table reports quality on **11 answerable questions** from a blinded, AI-assisted development subset. Latency includes all 12 questions in that subset.

| Retrieval configuration | Recall@5 | Recall@10 | MRR@10 | nDCG@5 | P50 / P95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| **BM25 · application default** | 0.682 | 0.875 | 0.871 | 0.741 | **4.9 / 8.2 ms** |
| Frozen MiniLM · equation windows | 0.697 | 0.901 | 0.894 | 0.771 | 21.9 / 58.4 ms |
| Frozen BGE-small · sentence windows | 0.726 | 0.873 | 0.955 | 0.815 | 48.7 / 59.8 ms |
| BM25 + MiniLM | 0.703 | **0.944** | 0.886 | 0.755 | 33.7 / 80.5 ms |
| BM25 + BGE-small | **0.764** | 0.914 | 0.894 | **0.823** | 60.9 / 99.3 ms |

BM25 had the lowest measured latency and remains the default. The BGE hybrid’s gain is worth retesting on a larger reviewed sample. The weakly supervised MiniLM experiments produced mixed results after repairing false negatives and preserving more answer evidence, so the application keeps the frozen encoder. The evaluation has incomplete relevance judgments, and live tutor quality, independent test performance and student learning gains remain unmeasured. [Read the full comparison and reproduction commands.](docs/milestone8.md)

## Project guides

| Guide | What to look for |
| --- | --- |
| [PCM-Bench](docs/pcm_bench.md) and [Evaluation Lab](docs/retrieval_evaluation_lab.md) | Dataset provenance, review and adjudication, ranking replay, and the application retrieval adapter. |
| [Training diagnosis](docs/milestone7.md) | Evidence truncation, false negatives, chunking choices and the fine-tuning controls. |
| [Tutor evaluation](docs/RAG_EVALUATION.md) | Answer relevance, evidence support, citations and abstention. |
| [Formula extraction study](docs/research/formula_recognizer_comparison.md) | Formula-recognition comparisons and documented failure modes. |

The public repository ships the app, original learning content, evaluation code and published summaries. NCERT books, extracted textbook content, credentials, model weights and private benchmark inputs belong in the separately provisioned local workspace. The offline demo and synthetic tests reproduce without those assets.
