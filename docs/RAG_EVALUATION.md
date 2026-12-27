# RAG answer-quality evaluation

This evaluator is a human-adjudication contract, not an automatic LLM judge. It deliberately separates answer-level citation membership from claim-level factual support.

## Annotation record

Each answer record includes a stable `query_id`, expected `answerability` (`answerable`, `unanswerable`, or `out_of_scope`), observed `answer_status` (`answered` or `abstained`), and atomic claims.

Each claim is labelled with:
- `is_factual` and `essential` booleans;
- `support_status`: `supported`, `contradicted`, `unsupported`, or `not_checkable`;
- reviewer-adjudicated `gold_evidence_ids`;
- generated `cited_evidence_ids`.

Use stable evidence-span IDs, not just page IDs, in the final annotation dataset. A page-level ID can establish provenance but may be too coarse to verify a claim.

## Metrics

- Supported claim rate = supported factual claims / checkable factual claims.
- Unsupported claim rate = unsupported or contradicted factual claims / checkable factual claims.
- Essential claim coverage = supported essential factual claims / checkable essential factual claims.
- Citation precision/recall = overlap between generated and adjudicated claim-evidence links.
- Answerability decision accuracy = whether the system answered answerable questions and abstained on unanswerable/out-of-scope questions.

Every metric reports its denominator. `not_checkable` claims are counted separately and excluded from support-rate denominators. Empty denominators are undefined, not zero. These metrics do not replace expert correctness and completeness ratings; collect those as separate human labels before claiming answer quality.

## Run synthetic contract tests

```powershell
$env:PYTHONPATH = 'src'
python -m pytest -q tests/test_rag_evaluation.py
```

Do not commit textbook excerpts, private queries, student data or human annotation sheets. Store the annotation dataset in the protected local workspace and publish only sanitized aggregate results.
