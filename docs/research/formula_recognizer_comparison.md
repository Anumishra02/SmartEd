# SmartEd 200-DPI formula crop audit

This experiment uses the 26 original 200-DPI PNGs from seven development pages. Each comparison row carries the same crop identifier and SHA-256, gold transcription, formula type, saved PP-FormulaNet result, and the saved MinerU page-level diagnostic when available. The experiment accesses only eligible development pages and keeps the historical scoring contract intact. [Initial diagnosis](scientific_formula_diagnosis.md)

## Why 19 PP-FormulaNet outputs missed exact match

Visual inspection of the 19 saved crops found nine differences limited to typesetting or punctuation, seven cases with clipped content or adjacent text in the crop, two visible notation errors on readable crops, and one apparent source–gold case discrepancy. Some input-limited cases also contain model errors. These diagnostic labels do not change the 7/26 frozen-normalizer result. The published gold was used as written for all metrics.

| Development page and gold index | Main finding |
| --- | --- |
| Chemistry 11 Part 1, p. 161 #1 | Font wrappers on subscripts and spacing within the label. |
| Chemistry 11 Part 1, p. 161 #2 | Crop clips the right edge and includes a longer label than the gold. Model also reads the visible half as a percent sign. |
| Chemistry 11 Part 1, p. 161 #3 | Bottom of the second line is clipped. The model also substitutes visible orbital symbols and changes an inequality. |
| Chemistry 11 Part 1, p. 227 #2 | Model produces a nested subscript on the equilibrium constant. The crop shows a single subscript. |
| Chemistry 11 Part 1, p. 227 #3 | Crop clips the top through the arrow and charges. The model returns a left arrow and drops the chloride charge. |
| Chemistry 11 Part 1, p. 227 #4 | Model wraps the reaction in a font command. Direction and charges are preserved. |
| Chemistry 11 Part 1, p. 227 #6 | Spurious underline in the denominator. Font wrappers and a text-mode slash add strict token differences. |
| Chemistry 11 Part 2, p. 69 #1 | Crop grazes the line below. The model adds a second line, an arrow condition and a product charge, and misspells the label. |
| Math 11 Part 1, p. 209 #1 | Printed exponent appears to contain uppercase `P`, as predicted. Gold uses lowercase `p`. Model also includes the printed terminal period. |
| Math 11 Part 1, p. 209 #4 | Model includes the printed terminal period. |
| Math 11 Part 1, p. 209 #5 | Upright font wrappers around variables. |
| Math 12 Part 1, p. 166 #1 | Crop includes the tail of the word before the formula. Model reads it as a logarithm command. |
| Math 12 Part 1, p. 166 #4 | Right edge cuts off the value in the domain restriction. Model supplies a different value. |
| Math 12 Part 2, p. 162 #1 | Font wrappers around the vector name. Arrow and component signs are preserved. |
| Math 12 Part 2, p. 162 #2 | Font wrappers around the vector name and a printed terminal period. |
| Math 12 Part 2, p. 162 #3 | Font wrappers around the vector names. The model preserves the arrows and signs. |
| Math 12 Part 2, p. 162 #4 | Crop loses the numerator above the fraction bar and includes a sliver of the next line. The output invents a numerator and a second equation. |
| Math 12 Part 2, p. 162 #5 | Font wrapper around the vector name. |
| Physics 12 Part 2, p. 103 #1 | Brace grouping around one-symbol subscript and exponent. The denominator is close to the lower edge, but the expected terms are transcribed. |

## Metrics

| Model | Exact normalized | Total token edits / gold tokens | Mean structural similarity | Pairs with critical-feature flags | Median CPU latency |
| --- | ---: | ---: | ---: | ---: | ---: |
| PP-FormulaNet-Plus-M ONNX | 7 / 26 | 250 / 795 | 0.917 on 24 / 26 parseable pairs | 6 / 24 | 1.51 s |

The timed single-crop pass reproduced all 26 saved PP-FormulaNet strings. Exact matches split into 5/20 display and 2/6 inline. The timing run is under `data/extracted/formula-crop-pp-timed-v1/` and the per-crop report is under `data/extracted/formula-crop-comparison-v2/`.

UniMERNet inference is pending the local checkpoint. The Hugging Face weight transfer stalled after the configuration and model-description files arrived. A direct HTTPS range retry received 3.6 MB in 40 seconds, and the official Paddle mirror delivered 1 MB at a lower rate. The paired disagreement and UniMERNet latency fields therefore have no measured values in this report.

The comparison uses the existing normalized exact matcher and reports an edit distance over its notation tokens. Structural similarity compares serialized MathML nodes and argument boundaries, ignoring font wrappers and redundant rows. It is a presentation-structure score, and unparseable pairs are excluded from its denominator. Critical-feature flags compare counts of arrows, signs, scripts and over- or under-marks. They identify review candidates and cannot determine whether a feature moved to the wrong base or whether the crop had already clipped it. Latencies, where collected, are measured on CPU with four requested threads, one warm-up call per model, and batch size one. They include opening the input image and inference, with model initialization excluded.

MinerU text candidates remain attached as page-level context. Their approximate text matches and any spatial matches use the previous audit. The same-crop results come only from models given the saved PNGs.

## Reproduction

The optional UniMERNet adapter expects the local Paddle checkpoint and PaddleOCR runtime. It calls the crop-level `FormulaRecognition` module. The PaddlePaddle model card identifies the inference checkpoint and its required files. [PaddlePaddle UniMERNet model](https://huggingface.co/PaddlePaddle/UniMERNet/tree/7114d62ea75ac9d22875283f32a4e2338db25a3e)

For a separate runtime directory, install `paddleocr==3.3.2` and `paddlepaddle==3.2.2` with `pip install --target data/extracted/unimernet-runtime`. Put the checkpoint's `inference.json`, `inference.yml`, and `inference.pdiparams` in `data/extracted/unimernet-model`. The runtime and model directories are under the repository's ignored `data/` tree.

```powershell
$env:HF_HUB_OFFLINE = '1'
$env:PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK = 'True'
$env:PYTHONPATH = (Resolve-Path data/extracted/unimernet-runtime).Path
& .\venv\Scripts\python.exe -B src/extraction/compare_formula_recognizers.py `
  data/extracted/scientific-formulas-dev-v1/recognition.json `
  data/extracted/formula-crop-paired-next `
  --timed-pp-run data/extracted/formula-crop-pp-timed-v1/comparison.json `
  --unimernet-model-dir data/extracted/unimernet-model
```

Omit `--unimernet-model-dir` for a PP-only report, or replace `--timed-pp-run` with `--pp-model-dir` and a local MinerU model directory to collect fresh PP timings. Each run writes a JSON report and an offline review with the original images and both candidate strings when available. [Comparison runner](../../src/extraction/compare_formula_recognizers.py)
