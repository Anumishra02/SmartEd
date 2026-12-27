# SmartEd Portfolio Release v1 — finish scope

**Goal:** Ship one reproducible, polished, locally runnable AI learning platform that demonstrates applied AI engineering and data-science capability. This is a portfolio release, not a school-wide production deployment.

## Definition of done

A reviewer must be able to clone the repository, install the documented app profile, run the application with no paid API key, use the learning workflow, run synthetic tests, inspect reproducible AI experiments, and understand the limitations without needing private NCERT files.

The public demo must never contain NCERT PDFs, extracted textbook text, page images, chunks, embeddings, private query text, human annotations, secrets, student data, or protected evaluation artifacts.

## Locked product scope

### Student experience — must work offline
- Class 11/12 PCM chapter library and authored study notes.
- Original chapter checks, answer feedback, revision queue and progress dashboard.
- Textbook page preview only when the user's separately provisioned, hash-verified local corpus is present.
- Clear capability states when optional textbook assets or AI providers are absent.

### AI experience — provider optional, quality claims evidence-based
- Hybrid retrieval and explicit lexical fallback.
- Evidence provenance and citations.
- Text and image tutoring interfaces with honest unavailable/abstention/error states.
- No claim that citation-ID membership proves factual support.
- Provider latency, model identity and token/cost telemetry where the provider returns it.

### AI/data-science evidence
- Shared retrieval metrics and saved-ranking replay.
- Actual application retrieval evaluation, including scope policy, lexical gate, empty results and fallback reason.
- Human-reviewed retrieval pilot with group-disjoint development/test splits.
- Reproducible run manifests: dataset, corpus, index, model, code and metric versions.
- Formula extraction evaluation separated into localization, crop quality, recognition and verification.
- RAG claim-to-evidence evaluation on a small expert-reviewed set.
- Baseline student model documented as practice estimate, not mastery. Do not train BKT/IRT without longitudinal, consented learner data.

### Engineering/release
- One clean setup path and one local start command.
- App/test/OCR dependency profiles documented separately.
- CI for synthetic tests and lint/type checks where practical.
- Docker deployment for the portfolio app, excluding private NCERT assets.
- Security/privacy notes, limitations, architecture diagram and short demo script.
- Public README with exact dated test command and results only after rerunning them.

## Priority order

### P0 — make the existing app reliably reproducible
1. Reconcile the local milestone implementation with the public Git branch.
2. Run the complete reported 83-test suite in the pinned local environment.
3. Fix any failures and add CI for the public-safe synthetic suite.
4. Add a small redistributable demo corpus/fixture or a graceful asset-free demo mode. Do not use textbook-derived material in the public fixture.
5. Verify fresh-clone install and offline student journey.

### P0 — close retrieval Evaluation Lab
1. Complete and test the legacy silver importer with digest checks against the saved report and page map.
2. Reproduce all four historical metrics per query from saved rankings.
3. Run the application adapter and record ranking deltas, result counts, modes, timings and fallback reasons.
4. Freeze the 60-query human-reviewed pilot protocol and provide a reviewer workflow.
5. Do not tune against the held-out fold; keep all private data local.

### P1 — make AI quality demonstrable
1. Add a claim/evidence annotation schema and evaluator for RAG answers.
2. Capture model ID, prompt version, latency and available usage metadata.
3. Build a formula evaluation report that separates localization, crop usability, transcription and verification.
4. Keep the 7/26 recognizer result and other historical OCR metrics accurately scoped.
5. Add an experiment report comparing only systems run on the same data and protocol.

### P1 — package for hiring managers
1. Add architecture and data-flow diagrams.
2. Add a 2–3 minute demo script showing offline learning, retrieval evidence, evaluation report and known failure.
3. Add a reproducible benchmark command and sample aggregate report.
4. Update resume bullets only to match verified implementation and measured results.

## Explicitly out of scope for this release

- New embedding model selection before the independent pilot.
- Training a custom foundation model.
- School-wide multi-tenant identity, account recovery and operational support.
- BKT/IRT mastery claims without consented longitudinal data.
- Publishing NCERT-derived content or private evaluation artifacts.
- Microservices or infrastructure added only for appearance.

## Release gates

| Gate | Required evidence |
|---|---|
| Clean install | Fresh clone starts with documented commands |
| Offline product | Student can study, practice, review and see progress without API key |
| Tests | Exact test command, environment and passing count recorded |
| Retrieval | Saved replay and app replay artifacts with matching dataset/corpus/index digests |
| Human evaluation | Pilot protocol, reviewer agreement and frozen split; test untouched during tuning |
| RAG | Claim-level evidence evaluation; no unsupported quality claims |
| Privacy | Repository scan confirms no PDFs, derived textbook assets, secrets or private annotations |
| Portfolio | README, architecture, demo and limitations match actual release |

## Working rule

Prefer a complete, measurable, reproducible vertical slice over many unfinished advanced features. Every result must be reproducible from a documented command. If a local-only artifact or external human review is required, record it as a release dependency rather than inventing a result.
