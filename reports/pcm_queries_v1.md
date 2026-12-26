# PCM Retrieval Evaluation Questions v1

**DRAFT CANDIDATE DATASET**

This pilot contains original student-style retrieval queries. Candidate relevant page IDs are proposed retrieval targets, not verified gold labels. No questions are marked human-reviewed.

## Dataset counts

- Total candidate questions: **25**.
- No confirmed, eligible chapter evidence was available for Class 12 Chemistry, so that combination has **0** questions. Five questions were drafted for each of the other five class-subject combinations. This is a coverage constraint, not a quota shortfall filled by guessing.

| Class | Subject | Count |
|---:|---|---:|
| 11 | Chemistry | 5 |
| 11 | Mathematics | 5 |
| 11 | Physics | 5 |
| 12 | Chemistry | 0 |
| 12 | Mathematics | 5 |
| 12 | Physics | 5 |

### Question type counts

| Type | Count |
|---|---:|
| application_problem_solving | 5 |
| common_conceptual_confusion | 3 |
| comparison | 3 |
| conceptual_explanation | 7 |
| formula_or_principle_understanding | 4 |
| interpretation_of_mathematical_relationships | 1 |
| interpretation_of_scientific_relationships | 1 |
| principle_understanding | 1 |

### Difficulty counts

| Difficulty | Count |
|---|---:|
| challenging | 3 |
| easy | 5 |
| medium | 17 |

## Chapter coverage

| Class | Subject | Chapter ID | Chapter title | Questions |
|---:|---|---|---|---:|
| 11 | Chemistry | 11-CHE-02 | Structure of Atom | 1 |
| 11 | Chemistry | 11-CHE-03 | Classification of Elements and Periodicity in Properties | 1 |
| 11 | Chemistry | 11-CHE-04 | Chemical Bonding and Molecular Structure | 1 |
| 11 | Chemistry | 11-CHE-05 | Thermodynamics | 1 |
| 11 | Chemistry | 11-CHE-07 | Redox Reactions | 1 |
| 11 | Mathematics | 11-MAT-03 | Trigonometric Functions | 1 |
| 11 | Mathematics | 11-MAT-04 | Complex Numbers and Quadratic Equations | 1 |
| 11 | Mathematics | 11-MAT-05 | Linear Inequalities | 1 |
| 11 | Mathematics | 11-MAT-06 | Permutations and Combinations | 1 |
| 11 | Mathematics | 11-MAT-08 | Sequences and Series | 1 |
| 11 | Physics | 11-PHY-02 | Motion in a Straight Line | 1 |
| 11 | Physics | 11-PHY-03 | Motion in a Plane | 1 |
| 11 | Physics | 11-PHY-04 | Laws of Motion | 1 |
| 11 | Physics | 11-PHY-05 | Work, Energy and Power | 1 |
| 11 | Physics | 11-PHY-06 | System of Particles and Rotational Motion | 1 |
| 12 | Mathematics | 12-MAT-02 | Inverse Trigonometric Functions | 1 |
| 12 | Mathematics | 12-MAT-04 | Determinants | 1 |
| 12 | Mathematics | 12-MAT-05 | Continuity and Differentiability | 1 |
| 12 | Mathematics | 12-MAT-06 | Application of Derivatives | 1 |
| 12 | Mathematics | 12-MAT-08 | Application of Integrals | 1 |
| 12 | Physics | 12-PHY-02 | Electrostatic Potential and Capacitance | 1 |
| 12 | Physics | 12-PHY-03 | Current Electricity | 1 |
| 12 | Physics | 12-PHY-04 | Moving Charges and Magnetism | 1 |
| 12 | Physics | 12-PHY-05 | Magnetism and Matter | 1 |
| 12 | Physics | 12-PHY-06 | Electromagnetic Induction | 1 |

## Candidate page coverage

- Unique candidate relevant page IDs: **25**.
- Each question uses one source page as its candidate target; the smallest page set supported by this pilot evidence.
- Every source and candidate page ID exists in the canonical corpus and in a v2 chapter with `confirmed` mapping status.

## Duplicate checks

- Exact duplicate queries: **0**.
- Near-duplicate pairs at token Jaccard >= 0.55: **0**.
- Duplicate query IDs: **0**.
- Manual review remains advisable because a lexical threshold cannot identify every semantic overlap.

## Provenance and restriction validation

- Confirmed chapter mappings only; partial, ambiguous, and unresolved chapters were not used.
- Protected page records excluded: **15 unique**. Incident-affected records excluded: **2**, both within the protected set. No excluded IDs are reproduced.
- The frozen Chemistry 11 query set was not opened or used. Its protected test pages were excluded from eligible page selection.
- For every record, source and candidate page IDs are identical and trace to the exact corpus record via its v2 chapter entry.
- Corpus source PDF, SHA-256, physical page index, class, subject, part, and edition were checked.
- Provenance validations passed for all **25** questions.

## Limitations and review

- Class 12 Chemistry has no chapter entries marked `confirmed` in map v2, so no questions were drafted for it.
- This is a small convenience pilot, not a stratified or frozen evaluation set. Chapter-level splitting and protocol freezing remain future work.
- `candidate_relevant_page_ids` are hypotheses only. A human reviewer must inspect each query and its candidate pages, correct relevance judgments, and assign gold labels before evaluation.
- Page text extraction includes OCR noise in places. Pages with unreadable evidence were not selected for this pilot.
- No retrieval runs, metrics, or train/dev/test split were produced.

**DRAFT CANDIDATE DATASET ? no gold relevance labels established until human review.**
