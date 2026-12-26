# Final gold annotation review ? 2026-11-20

**Scope:** Gold JSON files only. No test PDFs or images were accessed; no OCR, readers, extraction, retrieval, or evaluation was run.

## Checks

| Check | Status | Finding |
|---|---|---|
| One file per current test ID | PASS | 15 JSON files; 15 expected IDs; no missing, extra, or duplicate filenames: True. |
| JSON parsing | PASS | Parsed 15/15; errors: 0. |
| Equation schema and fields | PASS | 163 entries; issues: 0. |
| Bounding boxes | FAIL | Missing bounding-box field on 163/163 equation entries. |
| Empty-equation page | PASS | 12_Chemistry_2_p20 equations empty: True. |
| Gold files unchanged during this audit | PASS | Before/after SHA-256 maps match: True. |
| Semantic completeness | NEEDS HUMAN REVIEW | Not verifiable from JSON alone; no page content was inspected. |

`12_Chemistry_2_p20` empty equation list: **PASS**.
All equation entries: **163** (`display`: 106; `inline`: 57; readable true: 163; readable false: 0).

## Entries on the four requested pages

Bounding boxes are shown as stored in the equation record. `MISSING` means no bbox/bounding_box/box key exists; it is not inferred from page images.

### `12_Chemistry_1_p82`

| # | LaTeX | Type | Readable | Bounding box |
|---:|---|---|---:|---|
| 1 | `\alpha=\frac{\Lambda_{m}}{\Lambda_{m}^{0}}` | display | True | `MISSING` |
| 2 | `K_{a}=\frac{c\alpha^{2}}{1-\alpha}` | display | True | `MISSING` |
| 3 | `\Lambda_{m(\mathrm{CaCl}_{2})}^{0}` | display | True | `MISSING` |
| 4 | `=(119.0+152.6)\,\mathrm{S\,cm^{2}\,mol^{-1}}` | display | True | `MISSING` |
| 5 | `=271.6\,\mathrm{S\,cm^{2}\,mol^{-1}}` | display | True | `MISSING` |
| 6 | `\Lambda_{m(\mathrm{MgSO}_{4})}^{0}` | display | True | `MISSING` |
| 7 | `=266\,\mathrm{S\,cm^{2}\,mol^{-1}}` | display | True | `MISSING` |
| 8 | `\Lambda_{m(\mathrm{HAc})}^{0}` | display | True | `MISSING` |
| 9 | `=\Lambda_{m(\mathrm{HCl})}^{0}` | display | True | `MISSING` |
| 10 | `=(425.9+91.0-126.4)\,\mathrm{S\,cm^{2}\,mol^{-1}}` | display | True | `MISSING` |
| 11 | `=390.5\,\mathrm{S\,cm^{2}\,mol^{-1}}` | display | True | `MISSING` |
| 12 | `\Lambda_{m}` | display | True | `MISSING` |
| 13 | `\alpha=\frac{\Lambda_{m}}{\Lambda_{m}^{0}}` | display | True | `MISSING` |
| 14 | `K_{a}=\frac{c\alpha^{2}}{1-\alpha}` | display | True | `MISSING` |

### `12_Math_2_p58`

| # | LaTeX | Type | Readable | Bounding box |
|---:|---|---|---:|---|
| 1 | `3x^{2}+13x-10=3\left(x^{2}+\frac{13x}{3}-\frac{10}{3}\right)` | display | True | `MISSING` |
| 2 | `=3\left[\left(x+\frac{13}{6}\right)^{2}-\left(\frac{17}{6}\right)^{2}\right]` | display | True | `MISSING` |
| 3 | `\int\frac{dx}{3x^{2}+13x-10}` | display | True | `MISSING` |
| 4 | `x+\frac{13}{6}=t,\quad dx=dt` | inline | True | `MISSING` |
| 5 | `\int\frac{dx}{3x^{2}+13x-10}` | display | True | `MISSING` |
| 6 | `=\frac{1}{3\times 2\times\frac{17}{6}}\log\left\|\frac{t-\frac{17}{6}}{t+\frac{17}{6}}\right\|+C_{1}` | display | True | `MISSING` |
| 7 | `=\frac{1}{17}\log\left\|\frac{6x-4}{6x+30}\right\|+C_{1}` | display | True | `MISSING` |
| 8 | `=\frac{1}{17}\log\left\|\frac{3x-2}{x+5}\right\|+C_{1}+\frac{1}{17}\log\frac{1}{3}` | display | True | `MISSING` |
| 9 | `=\frac{1}{17}\log\left\|\frac{3x-2}{x+5}\right\|+C,\quad \text{where }C=C_{1}+\frac{1}{17}\log\frac{1}{3}` | display | True | `MISSING` |

### `11_Physics_1n_p14`

| # | LaTeX | Type | Readable | Bounding box |
|---:|---|---|---:|---|
| 1 | `v=\lim_{\Delta t\to 0}\frac{\Delta x}{\Delta t}` | display | True | `MISSING` |
| 2 | `=\frac{dx}{dt}` | display | True | `MISSING` |
| 3 | `\frac{dx}{dt}` | inline | True | `MISSING` |
| 4 | `t=4\,s` | inline | True | `MISSING` |
| 5 | `t=4\,s` | inline | True | `MISSING` |
| 6 | `\Delta t=2\,s` | inline | True | `MISSING` |
| 7 | `t=4\,s` | inline | True | `MISSING` |
| 8 | `\Delta t\to 0` | inline | True | `MISSING` |
| 9 | `t=4\,s` | inline | True | `MISSING` |
| 10 | `x=0.08\,t^{3}` | inline | True | `MISSING` |
| 11 | `\frac{\Delta x}{\Delta t}` | inline | True | `MISSING` |
| 12 | `t=4.0\,s` | inline | True | `MISSING` |
| 13 | `t_{1}=\left(t-\frac{\Delta t}{2}\right)` | inline | True | `MISSING` |
| 14 | `t_{2}=\left(t+\frac{\Delta t}{2}\right)` | inline | True | `MISSING` |

### `11_Physics_1n_p40`

| # | LaTeX | Type | Readable | Bounding box |
|---:|---|---|---:|---|
| 1 | `R=(v_{0}\cos\theta_{0})(T_{f})` | display | True | `MISSING` |
| 2 | `=(v_{0}\cos\theta_{0})\frac{2v_{0}\sin\theta_{0}}{g}` | display | True | `MISSING` |
| 3 | `R=\frac{v_{0}^{2}\sin 2\theta_{0}}{g}` | display | True | `MISSING` |
| 4 | `R_{m}=\frac{v_{0}^{2}}{g}` | display | True | `MISSING` |
| 5 | `R=\frac{v_{0}^{2}\sin 2\theta_{0}}{g}` | display | True | `MISSING` |
| 6 | `x(t)=x_{0}+v_{0x}t` | display | True | `MISSING` |
| 7 | `y(t)=y_{0}+v_{0y}t+\frac{1}{2}a_{y}t^{2}` | display | True | `MISSING` |
| 8 | `x_{0}=y_{0}=0,\quad v_{0y}=0,\quad a_{y}=-g=-9.8\,\mathrm{m\,s^{-2}}` | display | True | `MISSING` |
| 9 | `v_{0x}=15\,\mathrm{m\,s^{-1}}` | display | True | `MISSING` |
| 10 | `-490\,\mathrm{m}=-\frac{1}{2}(9.8)t^{2}` | display | True | `MISSING` |
| 11 | `v_{x}=v_{0x}` | display | True | `MISSING` |
| 12 | `v_{y}=v_{0y}-gt` | display | True | `MISSING` |
| 13 | `v_{0x}=15\,\mathrm{m\,s^{-1}}` | display | True | `MISSING` |
| 14 | `v_{0y}=0-9.8\times10=-98\,\mathrm{m\,s^{-1}}` | display | True | `MISSING` |
| 15 | `\sqrt{v_{x}^{2}+v_{y}^{2}}=\sqrt{15^{2}+98^{2}}=99\,\mathrm{m\,s^{-1}}` | display | True | `MISSING` |
| 16 | `h_{m}=\frac{(v_{0}\sin\theta_{0})^{2}}{2g}` | display | True | `MISSING` |
| 17 | `=\frac{14\times14}{2\times9.8}=10.0\,\mathrm{m}` | display | True | `MISSING` |
| 18 | `T_{f}=\frac{2v_{0}\sin\theta_{0}}{g}` | display | True | `MISSING` |
| 19 | `=\frac{28}{9.8}\,\mathrm{s}=2.9\,\mathrm{s}` | display | True | `MISSING` |
| 20 | `R=\frac{v_{0}^{2}\sin2\theta_{0}}{g}` | display | True | `MISSING` |
| 21 | `\theta_{0}=45^\circ` | inline | True | `MISSING` |
| 22 | `(45+\alpha)` | inline | True | `MISSING` |
| 23 | `(45-\alpha)` | inline | True | `MISSING` |
| 24 | `(90+2\alpha)` | inline | True | `MISSING` |
| 25 | `(90-2\alpha)` | inline | True | `MISSING` |
| 26 | `\sin(90+2\alpha)` | inline | True | `MISSING` |
| 27 | `\sin(90-2\alpha)` | inline | True | `MISSING` |
| 28 | `\cos2\alpha` | inline | True | `MISSING` |
| 29 | `t=0\,\mathrm{s}` | inline | True | `MISSING` |
| 30 | `y(t)=-490\,\mathrm{m}` | inline | True | `MISSING` |
| 31 | `t=10\,\mathrm{s}` | inline | True | `MISSING` |
| 32 | `t=10\,\mathrm{s}` | inline | True | `MISSING` |

## Repeated normalized LaTeX expressions

Normalization removes whitespace only; entries are not deleted or merged. Separate annotation status is judged only from stored boxes.

- `12_Chemistry_1_p82` entries 1, 13: `\alpha=\frac{\Lambda_{m}}{\Lambda_{m}^{0}}`. Bounding boxes: MISSING, MISSING. **cannot determine separate annotations: bounding boxes are missing or not distinct.**
- `12_Chemistry_1_p82` entries 2, 14: `K_{a}=\frac{c\alpha^{2}}{1-\alpha}`. Bounding boxes: MISSING, MISSING. **cannot determine separate annotations: bounding boxes are missing or not distinct.**
- `12_Math_2_p58` entries 3, 5: `\int\frac{dx}{3x^{2}+13x-10}`. Bounding boxes: MISSING, MISSING. **cannot determine separate annotations: bounding boxes are missing or not distinct.**
- `11_Physics_1n_p14` entries 4, 5, 7, 9: `t=4\,s`. Bounding boxes: MISSING, MISSING, MISSING, MISSING. **cannot determine separate annotations: bounding boxes are missing or not distinct.**
- `11_Physics_1n_p40` entries 3, 5, 20: `R=\frac{v_{0}^{2}\sin 2\theta_{0}}{g}`. Bounding boxes: MISSING, MISSING, MISSING. **cannot determine separate annotations: bounding boxes are missing or not distinct.**
- `11_Physics_1n_p40` entries 9, 13: `v_{0x}=15\,\mathrm{m\,s^{-1}}`. Bounding boxes: MISSING, MISSING. **cannot determine separate annotations: bounding boxes are missing or not distinct.**
- `11_Physics_1n_p40` entries 31, 32: `t=10\,\mathrm{s}`. Bounding boxes: MISSING, MISSING. **cannot determine separate annotations: bounding boxes are missing or not distinct.**

## Validation details

- Gold ID/split identity mismatches: 0.
- LaTeX/type/readability validation issues: 0.
- Missing bounding-box fields: 163/163.
- Possible duplicate groups: 7.
- Empty-equation page without content inspection: `12_Chemistry_2_p20`.

