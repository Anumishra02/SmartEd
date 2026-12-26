# Smarted Multimodal Core — Milestone 1

A minimal source-preserving foundation for a multimodal NCERT document pipeline.

**Status:** PDF preservation + shared schema + basic metric utilities. This does not yet run MinerU, UniMERNet, chemical OCR, or diagram understanding. Those are the next adapter milestones.

## Quick start (Python 3.10+)

```bash
python -m venv .venv
# Windows PowerShell
.venv\\Scripts\\Activate.ps1
python -m pip install -e ".[dev]"
python -m pytest -q
smarted-inspect "D:\\tutor\\data\\books\\example.pdf" --out "D:\\tutor\\data\\processed" --dpi 200
```

Replace the example PDF with an actual local book path. Native source PDFs are not distributed here.

## Data contract
- All bounding boxes are in original **PDF points**, independent of render DPI.
- Source PDF SHA-256 is the stable document identifier.
- OCR/transcription predictions are retained **alongside** the source, not overwritten.
- Models may disagree; `canonical_value` remains unset until validated.
- Region types distinguish math, chemistry, molecular drawings, reactions, ray diagrams, circuits, plots, tables, and text.
- Extracted paths and page images are saved locally; no cloud upload.

## Next adapters
1. MinerU parser adapter (all equation blocks + inline spans; coordinate mapping).
2. Same-crop PP-FormulaNet / UniMERNet interface and strict/visual/semantic grading.
3. Chemistry classifier, MolScribe or DECIMER structure adapter, RDKit validation.
4. Vector/raster ray-diagram arrow and geometry extractor.
5. Region-to-text anchoring and hybrid BM25/semantic retrieval.
6. Visual audit UI with verified labels and review workflow.

## Frozen benchmark protection
Keep test splits and gold labels in immutable directories, with input hashes and versioned run manifests. Use the seven dev pages for debugging, never the 15 frozen held-out pages for iterative tuning.

## Limitations
These tests validate the schema and metric logic, **not** actual recognition performance. PDF extraction has not been validated against your specific NCERT files. External model APIs, licenses, and hardware requirements must be evaluated before integration.
