# PCM Queries Silver v1

## Methodology

This is an AI-assisted development-label preparation pass. The five previously uncertain cases were judged against the question and the full candidate/neighbor page text already included in `reports/pcm_uncertain_page_review_v1.md`. Page identity and printed/physical page metadata were taken from that packet, which records exact corpus/source/hash joins and excludes protected or incident-affected pages. No page outside that packet was inspected. A page is included only where its text directly supports the answer; topic overlap alone is insufficient. Multiple direct-support pages are retained. Incomplete evidence remains `uncertain`. The other 20 records preserve the proposal CSV's decisions and rationales unchanged and are marked `inherited_ai_proposal`; they are not independently verified.

Confidence is high for clear direct evidence in the five reviewed cases and low for the unresolved case. Inherited proposals are assigned low confidence because they have not been independently reviewed. `relevant_page_ids` in the unresolved case list the pages that support the established portion of the answer; they do not resolve the missing maximum case.

## Counts

- Total records: **25**
- Decisions: relevant **24**, not_relevant **0**, uncertain **1**
- Review methods: inherited_ai_proposal **20**, codex_ai_page_review **5**

## Five uncertain-case findings

All page numbers below are physical PDF pages; printed folio numbers are included in parentheses. Page IDs were taken from the review packet metadata.

### PCM11-CHE-004 - Relevant

- Physical 183 (printed 151; `a759b13d7876d44fb9a18332b868b5664485794b789a357e59cdf80a210cf733`) states that enthalpy is a state function, making the change independent of path, and states Hess's law.
- Physical 184 (printed 152; `0d46c52ca97a1bc5edae0bb711646c052a769e2fb0b3834570eddbf55c777f15`) gives the sum formula and combines reaction equations.
- Physical 185 (printed 153) continues a worked example; it adds no direct evidence needed for the answer.

### PCM11-MAT-004 - Relevant

- Physical 175 (printed 112; `c7dc341c32fd3bc2323ffe0c5c4700120b35adeb9759d181293e7c1fc6777ffd`) treats vowels as one object among the remaining letters, then multiplies by internal vowel arrangements.
- Physical 176 (printed 113; `c8c66d25fcc21f57cc2a7981636a43b1e1f69339da8449d065e9e1e5b7aef6f7`) repeats the block method for vowels in INDEPENDENCE, including internal arrangements.
- Physical 174 (printed 111) covers permutations but not the requested block method.

### PCM11-MAT-005 - Relevant

- Physical 206 (printed 143; `58a0660fadcd21727983e421e567dcc202037cd5b976a359be6d7ada87067751`) defines the geometric mean of positive numbers and relates it to consecutive G.P. terms, then generalises inserting intermediate terms.
- Physical 207 (printed 144; `be6ed9d57d1af46afab8484df5f4c43c0134c3c7010dac2ddaed914cb42b0de0`) gives an insertion example and its common-ratio construction.
- Physical 205 (printed 142) contains G.P. examples but not the requested geometric-mean construction.

### PCM12-MAT-004 - Uncertain

- Physical 216 (printed 166; `9d0d7e5d7e9b05797b4550b2c6c75baaec0c55c30f6ca0689888f08fd39960c6`) invokes the first-derivative test and includes a stationary-point example.
- Physical 217 (printed 167; `dcc317e12359ec129d4d09ece2fdc7f4570c5488f5f5bc24cbb3c314d634a81b`) shows a negative derivative to the left and positive derivative to the right, establishing a local minimum.
- Physical 218 (printed 168; `7897ffc0e756656e280e76da2d8ad7f70ddc37cd965173fc422be1c006781095`) also shows a negative-to-positive sign change for a minimum.
- The included pages do not show the positive-to-negative local-maximum case. The available evidence therefore does not fully answer the query's distinction; uncertainty is retained.

### PCM12-PHY-004 - Relevant

- Physical 166 (printed 144; `a853170018822fcd364e036f831d431c803eb10aae772e1e7eccda5196f93d87`) explains that zero net flux corresponds to field lines entering and leaving a closed surface in equal number, showing why zero net flux does not imply a pointwise zero field.
- Physical 167 (printed 145; `7fd44f13b63cf04f79b2d3cab7fa54ea2c00abaa14b2233de5fed3900c480551`) states Gauss's law for magnetism and how an enclosed monopole would appear in the law.
- Physical 168 (printed 146) moves to magnetisation and adds no direct evidence for this query.

## Unresolved cases

- **PCM12-MAT-004** remains uncertain: the included text supports the negative-to-positive local-minimum case but does not establish the positive-to-negative local-maximum case.

## Limitations and use

- These are AI-assisted labels, not human-verified labels.
- The inherited 20 proposals retain their original AI-proposed decisions/rationales and have not received independent verification.
- This is a small 25-query development dataset.
- There is no held-out evaluation set or unbiased final benchmark here.
- **Warning:** use these labels for development experiments only, not final unbiased evaluation.

## SHA-256 provenance

Hashes are SHA-256 over the exact input/output file bytes. The output hash below covers the JSONL dataset.

- `data/evaluation/pcm_queries_v1.1.jsonl`: `48683d2052705e9e361dbbca7e7de8d9ec8a7c12f9298ec6839b135446be8abd`
- `data/evaluation/pcm_queries_review_proposals_v1_actual.csv`: `688d79f93cf23170b35cf508295da6bcf6b9da8e510e220ffdbd32cd5f41525b`
- `reports/pcm_queries_human_review_v1.1.md`: `0290d69e6fcbd88040651c4b11525ec50df691a3955ddcc56be388ae581a350e`
- `reports/pcm_uncertain_page_review_v1.md`: `6967b23fbbd325bcca598757e1734cad31f0854f0bab3788e0d00f7f2153d290`
- `reports/pcm_chapter_page_map_v2.json`: `14361be735ad549c89388918e444444ff2de118b0da920386ae084d630bdf433`
- `data/processed/pcm_pages_v1.jsonl`: `40e58c3a485e89556cfbb3318d4a83ede4592fc73619da3aefe4d7e2f22c8b17`
- `data/evaluation/pcm_queries_silver_v1.jsonl`: `d5e44bee17f6a76ea10535a309e9d8997644935026c7d37e1a29c9132cc2bca7`
