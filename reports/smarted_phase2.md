# SmartEd Phase 2: Quiz Generation and Evaluation

## Files created or modified

- `src/quiz/engine.py` - continued evidence-grounded quiz request validation and provider-output handling; added an internal quiz-with-key result for session persistence.
- `src/quiz/evaluator.py` - deterministic MCQ and normalized exact short-answer evaluation, explicit rubric partial credit, invalid submission handling, and optional injected semantic evaluator support.
- `src/quiz/session.py` - new SQLite-backed session, answer-key separation, submission, duplicate-submission prevention, scoring, and feedback retrieval.
- `src/quiz/__init__.py` - exported quiz engine, evaluator, and session manager APIs.
- `tests/test_quiz_phase2.py` - mock-only Phase 2 test coverage.

## Quiz features

- MCQ and short-answer quiz requests.
- Configurable count, class, subject, optional topic, and easy/medium/hard difficulty.
- Eligible NCERT evidence retrieval through the existing `HybridRetriever` and `ContextBuilder`.
- Strict provider schema validation, question-count validation, unique IDs, valid option IDs, supported evidence citations, and evidence page-ID checks.
- Clear `insufficient_evidence`, `generation_unavailable`, `provider_error`, and `invalid_provider_output` outcomes.

## Persistence and privacy

The implementation uses the Python standard-library SQLite module; no database server or extra package is required. The default database is `data/smarted_quiz.db`.

`quiz_sessions` stores public quiz JSON and private answer keys in separate database fields. Public retrieval removes correct answers, explanations, and rubrics. Feedback and explanations are only returned after a submitted result is stored. Duplicate submissions are rejected.

## Citation validation

Generated citations must:

- Be page IDs supplied by the existing RAG context builder.
- Be included in the evidence citation map.
- Match the retrieved eligible, class-mapped, chapter-mapped corpus pages.

The provider is never allowed to return fabricated citation IDs.

## Test results

### Focused Phase 2 suite

Command:

```text
D:\tutor\venv\Scripts\python.exe -m pytest tests/test_quiz_phase2.py -q
```

Actual result: `14 passed in 24.70s`.

Coverage includes MCQ and short-answer schemas, correct and incorrect MCQs, exact short-answer matching, rubric partial credit, invalid answers, key privacy, citation rejection, missing provider, insufficient evidence, session scoring, duplicate submissions, and feedback timing.

### Full project suite

Command:

```text
D:\tutor\venv\Scripts\python.exe -m pytest
```

Actual result: `69 passed, 6 errors in 38.70s`. The six errors are existing tests that use `tmp_path` and could not access `C:\Users\anumi\AppData\Local\Temp\pytest-of-anumi` (`WinError 5: Access is denied`). No actual assertions failed in the reported full-suite run.

## Features that work without a provider

- Evidence retrieval and context construction.
- Insufficient-evidence abstention.
- MCQ and short-answer exact/rubric evaluation.
- SQLite session creation when a quiz is supplied directly or by a mock provider.
- Answer-key privacy and feedback gating.
- Duplicate-submission protection.
- Deterministic scoring and invalid-answer handling.

## Provider-dependent features

- Automatic generation of new quiz questions requires `OPENAI_API_KEY` and `OPENAI_TEXT_MODEL`, as configured in `src/rag/generator.py`.
- Without provider configuration, quiz generation returns `generation_unavailable` and creates no invented questions.

## Known limitations

- Semantic short-answer grading requires an injected `SemanticEvaluator`; it is not claimed without one.
- The configured OpenAI-compatible provider is external and paid-service dependent; no paid call is made in tests.
- Session security is local persistence protection, not authentication or authorization.
- `QuizSessionManager` is intentionally small and does not provide an HTTP/API layer.
