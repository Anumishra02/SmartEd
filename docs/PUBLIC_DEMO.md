# SmartEd public portfolio demo

## What works without private assets

A fresh clone can run the original Class 11–12 PCM study library, chapter notes, original knowledge checks, answer feedback, student progress, revision queue and local tutor evidence lookup. The public repository intentionally excludes NCERT PDFs, extracted textbook data, page images, chunks, embeddings and private evaluation artifacts.

When those local assets are absent:

- The 74 authored chapters and practice checks remain available.
- Textbook page preview is unavailable and is clearly shown as such.
- Hybrid retrieval is disabled instead of trying to load missing local model/index files.
- Tutor requests abstain when there is no eligible textbook evidence.
- AI-generated answers and AI-generated quizzes remain unavailable until a provider is configured.

This is a deliberate offline portfolio mode, not a claim that the public checkout includes licensed textbook content.

## Run locally — Windows PowerShell

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-app.txt
$env:PYTHONPATH = 'src'
$env:SMARTED_DB = 'data/smarted-demo.sqlite3'
python -m uvicorn api.main:app --app-dir src --host 127.0.0.1 --port 8765
```

Open `http://127.0.0.1:8765`. Check `http://127.0.0.1:8765/api/health` for the active capability summary and `/docs` for API documentation.

## Run locally — macOS/Linux

```bash
python3.13 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-app.txt
export PYTHONPATH=src
export SMARTED_DB=data/smarted-demo.sqlite3
uvicorn api.main:app --host 127.0.0.1 --port 8765
```

## Run with Docker

```bash
docker build -t smarted:local .
docker run --rm -p 8000:8000 -v smarted-data:/app/data smarted:local
```

Open `http://localhost:8000`. The image runs as a non-root user and stores its SQLite database in the mounted volume. The Docker build context excludes the local `data/` directory, PDFs, page images, secrets and export artifacts.

## Optional AI provider

Set `OPENAI_API_KEY` and `OPENAI_TEXT_MODEL` in the server environment to enable text tutoring and AI-generated practice. Set `OPENAI_VISION_MODEL` to enable photo questions. Provider calls send the question and retrieved evidence; photo questions also send the uploaded image. Do not use real student or sensitive data in a public portfolio demo.

## Tests

```powershell
$env:PYTHONPATH = 'src'
python -m pytest -q tests/test_public_demo.py tests/test_retrieval_evaluation.py tests/test_learning_platform.py tests/test_quiz_phase2.py tests/test_rag_pipeline.py
```

The lightweight public CI profile is `requirements-ci.txt`. The full OCR/research environment is separate and is not required to run the offline student application.

## Demo walkthrough

1. Open the app and create a local browser session.
2. Choose Class 11 or 12 and browse Physics, Chemistry or Mathematics.
3. Open a chapter, read its authored study note and mark it complete.
4. Start the chapter knowledge check, submit an answer and inspect feedback.
5. Open Progress and Revision to show persistent state.
6. Ask the tutor a question and demonstrate its honest evidence-unavailable response when the private corpus is absent.
7. Explain that private textbook retrieval, OCR experiments and model evaluation are reproducible in the protected research workspace, not distributed with the public demo.

## Portfolio honesty

The public demo is a working offline learning product. Live AI generation requires a configured provider. Dense retrieval and textbook page preview require separately provisioned, hash-verified local assets. The 24-query retrieval results are AI-assisted development evidence, not an independent human-labelled test benchmark. No student mastery or learning-gain claim is made.
