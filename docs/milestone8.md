# Milestone 8 — Retrieval selection, tutor evaluation and deployment readiness

## Decision

BM25 is the application default because it provides straightforward lexical evidence without loading a dense model. The public application uses original notes as the evidence source when a provider is configured and the local corpus is absent. Its note lookup and the on-device textbook BM25 path differ from the research chunk index. The measured latency and quality figures describe the research cohort. A separately provisioned local installation can opt into the existing MiniLM hybrid with `SMARTED_RETRIEVAL=hybrid`. The research BGE alternatives remain candidates for a larger reviewed comparison.

No optimizer updates were performed. Milestone 7 improved frozen MiniLM nDCG@5 from .376 to .529 through equation-aware segmentation. Two adapted seeds scored .528 and .548 against that matched baseline. This mixed result, and the earlier failure from false negatives and truncated evidence, support further evidence and evaluation work before another training run.

```mermaid
flowchart LR
    U[Student browser] --> A[FastAPI]
    A --> L[Original lessons and practice]
    A --> DB[(SQLite sessions and progress)]
    A --> R[Scoped lexical retrieval]
    N[Original study notes] --> R
    P[Optional verified local textbook pages] --> R
    R --> C[Bounded source excerpts]
    C --> G[Explicitly configured text or vision provider]
    G --> V[Citation membership checks]
    C --> O[Offline study references]
    V --> U
    O --> U
```

## Retrieval experiment

All five systems ran on CPU over the same 212 eligible pages and 61 development queries. Grade and subject filters, page-level deduplication and scoring rules were shared. Both hybrid arms use their existing 400-token lexical and 200-token dense layouts and equal-weight reciprocal rank fusion, with rank constant 60 and candidate depth 30. The two standalone dense models use a strict 128-token budget and the selected Milestone 7 passage modes. They assign each page its highest passage cosine score. The five-arm comparison is a configuration comparison because it keeps each arm's intended segmentation.

The blinded review used 12 questions spanning all grade–subject strata, with two distinct families per stratum. Eleven questions were answerable. The cohort includes one easy and eleven medium items, the difficulty strata available in this split. Each arm contributes its top five pages. Standalone dense outputs also retain the offsets of their highest-scoring passages. Reviewers see physical source locators and the question. Model names and rank positions stay out of the review packet.

The union contains **99 query–page pairs**, including **14 new AI-assisted source judgments** and 85 carried forward with their Milestone 6 provenance. There are 30 direct, 30 partial, 32 irrelevant, four abstention-supporting and three unresolved pairs. One new unresolved case has corrupt chemical symbols in the extraction. Newly judged pages include an exact Ohm’s law summary and related cosine primitives. The independent test chapters stayed sealed.

| System | Recall@5 | Recall@10 | MRR@10 | nDCG@5 | P50 / P95 ms | Judged@5 | Judged@10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | .682 | .875 | .871 | .741 | 4.9 / 8.2 | 59/60 | 83/120 |
| MiniLM equation | .697 | .901 | .894 | .771 | 21.9 / 58.4 | 59/60 | 85/120 |
| BGE-small sentence | .726 | .873 | .955 | .815 | 48.7 / 59.8 | 58/60 | 84/120 |
| BM25 + MiniLM | .703 | .944 | .886 | .755 | 33.7 / 80.5 | 59/60 | 87/120 |
| BM25 + BGE-small | .764 | .914 | .894 | .823 | 60.9 / 99.3 | 59/60 | 83/120 |

Quality is scored on the 11 answerable cases. Latency and coverage include the missing-information case. Across all 61 queries with the original sparse labels, nDCG@5 in table order was .515, .529, .622, .542 and .551. Full-cohort median timings were 4.0, 20.8, 50.8, 30.2 and 54.6 ms. The BGE hybrid's paired nDCG@5 difference versus BM25 on the reviewed subset was +.081 with a chapter-bootstrap 95% interval of [.028, .133]. The BGE sentence variant gained +.074 [−.001, .136]. The six answerable chapter clusters, uneven top-ten coverage, and single AI-assisted judgments limit these conclusions.

| System | Measured index payload | Process RSS MiB |
| --- | --- | ---: |
| BM25 | .49 MiB compact lexical JSON equivalent | 207 |
| MiniLM equation | 1.89 MiB vectors, 1,293 passages | 566 |
| BGE-small sentence | 1.87 MiB vectors, 1,279 passages | 605 |
| BM25 + MiniLM | .49 MiB lexical equivalent + 1.10 MiB vectors | 726 |
| BM25 + BGE-small | .49 MiB lexical equivalent + 1.10 MiB vectors | 667 |

The lexical equivalent serializes document term frequencies, lengths and IDF values for 398 lexical chunks. Vector payloads use float32 and exclude source text and model weights. RSS figures are process snapshots with runtime allocations. Hybrid stages share a process, so subtraction does not isolate per-arm memory. On this CPU, BM25 gave the fastest median and smallest observed process footprint. The BGE hybrid is the quality follow-up. Its reviewed gain cost about 56 ms at P50 and needs replication.

```mermaid
flowchart LR
    S[Hashed local source pages] --> X[Grade and subject scope]
    X --> B[Lexical index]
    X --> D[Pinned dense passage indexes]
    B --> F[Page rankings and RRF arms]
    D --> F
    F --> P[Blind top-five candidate union]
    S --> J[AI-assisted source review]
    P --> J
    J --> M[Coverage, metrics, latency and paired chapter intervals]
```

## Error analysis

| Stage | Observed finding |
| --- | --- |
| Document extraction | Some scanned or encoded chemistry text corrupts chemical symbols. Rendered pages establish the underlying evidence; the extractor still needs repair for those cases. |
| Corpus mapping | The run verifies the staged map, registered PDFs and evaluation scope. The reviewed pages aligned with their printed and physical page locators. |
| Retrieval | On 11 checked source-span cases, the scoped BM25 adapter missed one checked page in its top ten. Three landed at ranks 5–6, below the tutor's four-page budget. Alternative evidence may exist. |
| Evidence chunking | Milestone 7's non-oracle overlapping indexes retained all 11 checked development spans, compared with 3/11 under 128-token head truncation. Retention means the index contains the span somewhere. |
| Context packing | Seven checked pages reached context, and five of those retained the checked answer span. The other two excerpts missed the target within the page. The old packer also rewrote line breaks, including formula layout. The new packer preserves contiguous source excerpts and skips duplicate pages. All excerpts were literal source substrings on the 11-case recheck; checked span count remained 5/11. |
| LLM reasoning | No provider was configured. An offline run cannot attribute answer errors to reasoning or establish answer quality. |
| Scientific verification | Authored fixtures caught wrong signs, incompatible units, incorrect molecular charge and unsupported citations. These fixtures validate the verifier contract. Application citation membership checks establish whether a cited item was supplied; semantic support still requires review. |

The regression suite exercises source layout, unique evidence limits, original note citations, provider usage telemetry, cross-origin request handling, streaming body limits and tutor rate limits. Candidate rankings, source judgments and context traces remain private.

## Provider setup and tutor evaluation

The extended benchmark has 17 cases. It covers signed physics calculations, multistep proportional reasoning, reaction reagents, molecular structures, a symbolic derivation, a rendered original forces diagram, false premises, missing information and current-information questions. The offline run returned `generation_unavailable` on all 17. After the first request, its P50 and P95 were 7.2 and 11.0 ms across 16 cases. The image probe stopped before extraction because no vision provider was configured. No generation, provider calls or token counts were recorded.

Live evaluation requires a valid key and authorized JSON-capable text model in `OPENAI_API_KEY` and `OPENAI_TEXT_MODEL`. Set `OPENAI_VISION_MODEL` for the image probe. An approved compatible endpoint can use `OPENAI_BASE_URL`. Start the app with the same environment for local tutoring. The benchmark uses an explicit provider flag because its requests can incur costs and send private context.

```powershell
$env:PYTHONPATH = 'src'
$py = '.\venv\Scripts\python.exe'
$bench = 'data/evaluation/pcm-bench'
$dataset = "$bench/m5-silver-v1/silver.jsonl"
$map = 'data/corpus-intelligence/audit-v4/staged-map.json'
$secret = Read-Host -Prompt 'Approved provider API key' -AsSecureString
$env:OPENAI_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
$env:OPENAI_TEXT_MODEL = Read-Host -Prompt 'Approved text model'
# Set OPENAI_VISION_MODEL to an approved model ID for the image probe.
try {
  & $py -B -m evaluation.m6_tutor --extended --allow-provider --dataset $dataset --map $map --output "$bench/m8-live-tutor-v1.json"
} finally {
  Remove-Item Env:OPENAI_API_KEY
  Remove-Variable secret
}
```

The capture logs per-call usage when the provider supplies it. Image extraction and generation have separate usage records. The outcome scorer takes the actual token counts, tracks operational errors, and uses two independent outcome reviewers for scientific and numerical correctness, completeness, citation precision, claim support and abstention. Its unsupported-or-contradicted claim rate uses assessed factual claims as the denominator. None of these live quality results exist for this run. Score a completed capture with `--extended --capture ... --reviews ...`, using the rubric in [Milestone 6](milestone6.md).

## Public deployment

```powershell
docker compose up --build -d
docker compose ps
```

The public runtime uses original content for 74 chapters, curriculum quizzes, progress and revision. The image has an exact Python base tag, pinned direct dependencies and Linux transitive constraints. It copies only API, quiz and RAG source and the optional PDF guard. It excludes benchmark code, local textbooks and their extracted assets, credentials and weights. The container runs as a non-root user, has a health probe and uses a named SQLite volume. Loopback is the default port binding. Deployment behind an HTTPS proxy can enable secure cookies.

JSON API mutation bodies are capped at 64 KiB. Photo upload bodies have the image limit plus 64 KiB of multipart overhead. Text tutor requests are limited to 12/minute per client, image requests to six and AI quiz requests to four. Rate counters are volatile and process-local. The container uses one worker and a concurrency limit of 32. Request-target logging is disabled, payloads and credentials stay out of application logs, and normal retrieval logs use mode, fallback type and result counts. For deployment with multiple workers or replicas, enforce a shared rate policy at the proxy.

The isolated runtime source slice was smoke-tested locally with offline health, 74 chapters, a graded quiz and persisted progress after reopening the application with the same database. All 38 pinned package versions matched the local installation. The Docker CLI was unavailable and WSL access was denied, so the actual image build is unverified in this workspace. The container CI job builds the image and checks health and runtime source isolation.

## Reproduction

Run from the repository root with the verified private corpus and local pinned snapshots. Use new output paths. Run `packet` for a clean review of the five-arm pool, then add its new AI-assisted judgments in `new-judgments.jsonl`. The recorded bundle includes the existing verified decisions and the new source audit.

```powershell
$env:PYTHONPATH = 'src'
$py = '.\venv\Scripts\python.exe'
$bench = 'data/evaluation/pcm-bench'
$dataset = "$bench/m5-silver-v1/silver.jsonl"
$map = 'data/corpus-intelligence/audit-v4/staged-map.json'
$hybrids = 'data/corpus-intelligence/m8-hybrids-next.json'
$minilm = "$bench/m8-minilm-next.json"
$bge = "$bench/m8-bge-next.json"
& $py -B -m evaluation.m5_retrieval --pretrained-hybrids-only --dataset $dataset --map $map --output $hybrids
& $py -B -m evaluation.m7_retrieval --dataset $dataset --map $map --model minilm --mode equation128 --output $minilm
& $py -B -m evaluation.m7_retrieval --dataset $dataset --map $map --model bge-small --mode sentence128 --output $bge
& $py -B -m evaluation.m8_selection score --dataset $dataset --map $map --hybrids $hybrids --minilm $minilm --bge $bge --bundle "$bench/m8-blind-v1" --previous-review "$bench/m6-blind-review-v1" --score-name results-next.json
& $py -B -m evaluation.m6_tutor --extended --dataset $dataset --map $map --output "$bench/m8-offline-tutor-next.json"
```

The measured artifacts are `m8-blind-v1/results-final.json`, `m8-offline-tutor-v2.json` and `m8-context-stage-audit-v1.json`. These inputs and outputs stay local.

## Interview guide

- Why default to BM25 when BGE won nDCG? Explain the sample size, paired interval, model footprint and latency budget. Then state what evidence would justify switching.
- How can Recall@10 decline after review while MRR improves? Consider a new relevant page at rank one plus new positives outside the cutoff. Follow up with how incomplete judgments affect pooled recall.
- How do you distinguish failure to retrieve a page from failure to supply the answer? Trace source locators through raw ranking, indexed windows and final excerpts. Follow up with the two pages whose checked text missed the context window.
- Why did the pilot improve after changing preprocessing more than after updating weights? Explain false negatives, late evidence, training–inference alignment and the variation across two seeds.
- What does citation validation prove? Contrast membership with semantic support, and explain how the tutor benchmark captures inference failures, verifier failures and missing token telemetry separately.
- How would you reproduce the demo without the research corpus? Explain the Docker runtime boundary, guest database persistence and offline behavior.
