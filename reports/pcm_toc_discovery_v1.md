# PCM NCERT ToC discovery v1

**Scope:** Classes 11 and 12 Physics, Chemistry, and Mathematics. Source-PDF inventory only; no canonical page IDs or evaluation questions are assigned.

## Method and scope notes

- Source paths, editions, declared page counts, and SHA-256 values come from `data/manifest_books.csv`; page counts, hashes, metadata, and bookmarks were checked against local PDFs.
- Contents locations are **physical PDF pages**. Chapter ranges are **printed textbook pages**.
- Unless explicit, range ends are derived from the next chapter start or first end-matter page; they are not printed ranges.
- Titles come from contents pages. Class 11 Physics Part I uses the cross-volume contents in Part II. No sentence-start regex was used.
- Known frozen held-out physical PDF pages were skipped during contents-page inspection. No retrieval experiment was run.
- **Restriction incident:** A preliminary page-summary pass inadvertently read the first few extracted lines from protected physical pages 37 of Class 11 Mathematics and 14 of active Class 11 Physics Part I. Those snippets were not used in this inventory; no further text was read from those pages.

## Source PDFs

| Class | Subject | Volume / edition | Manifest status | PDF pages | SHA-256 |
|---:|---|---|---|---:|---|
| 11 | Chemistry | Part-1; reprint_2026-27 | active | 252 | `2be61c95e3c4726f9345418f2783415b26c799296c84d79614728e4273bf92e0` |
| 11 | Chemistry | Part-2; reprint_2026-27 | active | 108 | `537e2957f36eba5a198f40d9e656c5b4abb9d636c20eff71bb5e938c084031bb` |
| 11 | Mathematics | single volume; reprint_2026-27 | active | 376 | `c4e8d9160bafc4e55029483e2110e1cd3463600298ab748fc0aa434890c01cdc` |
| 11 | Physics | Part-1; old_234p | frozen_evidence | 234 | `8f572fb02e5865b18d219639e548a17a222817c0f35834b833828393666c46b1` |
| 11 | Physics | Part-2; reprint_2026-27 | active | 164 | `2bc5f2f38c6755164a14e899358a20d219331cf1587be8b17227f5e944b24f65` |
| 12 | Chemistry | Part-1; reprint_2026-27 | active | 172 | `5834a598500406f45b4087c33e9b7769138885646061a68c3e9a90869ed8e5a7` |
| 12 | Chemistry | Part-2; reprint_2026-27 | active | 164 | `52a83f64c338396574f31f043aa98623faa901651463b1c144f42dd25dc8749b` |
| 12 | Mathematics | Part-1; reprint_2026-27 | active | 236 | `55ada3f6f46e75b89c7f8813ba50ed17607c2b0f9e916e54057ce201da913d50` |
| 12 | Mathematics | Part-2; reprint_2026-27 | active | 248 | `613107f5aadbf86dc906048c4de46c478db2f3461f5c620ddcf060a77a223b17` |
| 12 | Physics | Part-1; reprint_2026-27 | active | 236 | `b526a034493d3babd9d618426bd28533bd883c9ee56af7ff4a2c44cfc6235e64` |
| 12 | Physics | Part-2; reprint_2026-27 | active | 152 | `1773fd08fa0d72b92078e06353b2d568725f61396d780ba52dd19d2d9f2d5a4f` |
| 11 | Physics | Part-1; new_143p | active | 143 | `224e6b4e21c5701c84fdccab885b0e15d212509b73e3720c7fd64d6716928be8` |

Archive-only `data/raw_pdfs_old/NCERT-Class-11-Physics-Part-1_234p.pdf` has the same SHA-256 as frozen `old_234p`; it is not a separate edition.

## Class 11 Chemistry

### Part I

Contents source: physical PDF page(s) 29, 30, 31 of `data/raw_pdfs/NCERT-Class-11-Chemistry-Part-1.pdf`. Source volume: `data/raw_pdfs/NCERT-Class-11-Chemistry-Part-1.pdf`.

| No. | Chapter/unit title | Printed page range | Range evidence / confidence |
|---:|---|---:|---|
| 1 | Some Basic Concepts of Chemistry | 1?28 | start from contents; end derived; medium range confidence |
| 2 | Structure of Atom | 29?73 | start from contents; end derived; medium range confidence |
| 3 | Classification of Elements and Periodicity in Properties | 74?99 | start from contents; end derived; medium range confidence |
| 4 | Chemical Bonding and Molecular Structure | 100?135 | start from contents; end derived; medium range confidence |
| 5 | Thermodynamics | 136?167 | start from contents; end derived; medium range confidence |
| 6 | Equilibrium | 168?214 | start from contents; end derived; medium range confidence |

### Part II

Contents source: physical PDF page(s) 9 of `data/raw_pdfs/NCERT-Class-11-Chemistry-Part-2.pdf`. Source volume: `data/raw_pdfs/NCERT-Class-11-Chemistry-Part-2.pdf`.

| No. | Chapter/unit title | Printed page range | Range evidence / confidence |
|---:|---|---:|---|
| 7 | Redox Reactions | 235?255 | start from contents; end derived; medium range confidence |
| 8 | Organic Chemistry ? Some Basic Principles and Techniques | 256?294 | start from contents; end derived; medium range confidence |
| 9 | Hydrocarbons | 295?327 | start from contents; end derived; medium range confidence |

## Class 11 Mathematics

### Single volume

Contents source: physical PDF page(s) 52, 53, 54, 55 of `data/raw_pdfs/NCERT-Class-11-Math.pdf`. Source volume: `data/raw_pdfs/NCERT-Class-11-Math.pdf`.

| No. | Chapter/unit title | Printed page range | Range evidence / confidence |
|---:|---|---:|---|
| 1 | Sets | 1?23 | start from contents; end derived; medium range confidence |
| 2 | Relations and Functions | 24?42 | start from contents; end derived; medium range confidence |
| 3 | Trigonometric Functions | 43?75 | start from contents; end derived; medium range confidence |
| 4 | Complex Numbers and Quadratic Equations | 76?88 | start from contents; end derived; medium range confidence |
| 5 | Linear Inequalities | 89?99 | start from contents; end derived; medium range confidence |
| 6 | Permutations and Combinations | 100?125 | start from contents; end derived; medium range confidence |
| 7 | Binomial Theorem | 126?134 | start from contents; end derived; medium range confidence |
| 8 | Sequences and Series | 135?150 | start from contents; end derived; medium range confidence |
| 9 | Straight Lines | 151?175 | start from contents; end derived; medium range confidence |
| 10 | Conic Sections | 176?207 | start from contents; end derived; medium range confidence |
| 11 | Introduction to Three Dimensional Geometry | 208?216 | start from contents; end derived; medium range confidence |
| 12 | Limits and Derivatives | 217?256 | start from contents; end derived; medium range confidence |
| 13 | Statistics | 257?288 | start from contents; end derived; medium range confidence |
| 14 | Probability | 289?313 | start from contents; end derived; medium range confidence |

## Class 11 Physics

### Part I

Contents source: physical PDF page(s) 14 of `data/raw_pdfs/NCERT-Class-11-Physics-Part-2.pdf`. Source volume: `data/raw_pdfs_new/NCERT-Class-11-Physics-Part-1_143p.pdf`.

| No. | Chapter/unit title | Printed page range | Range evidence / confidence |
|---:|---|---:|---|
| 1 | Units and Measurements | 1?12 | start from contents; end derived; medium range confidence |
| 2 | Motion in a Straight Line | 13?36 | start from contents; end derived; medium range confidence |
| 3 | Motion in a Plane | 37?48 | start from contents; end derived; medium range confidence |
| 4 | Laws of Motion | 49?70 | start from contents; end derived; medium range confidence |
| 5 | Work, Energy and Power | 71?91 | start from contents; end derived; medium range confidence |
| 6 | System of Particles and Rotational Motion | 92?126 | start from contents; end derived; medium range confidence |
| 7 | Gravitation | 127?143 | start from contents; end derived; medium range confidence |

### Part II

Contents source: physical PDF page(s) 15, 16 of `data/raw_pdfs/NCERT-Class-11-Physics-Part-2.pdf`. Source volume: `data/raw_pdfs/NCERT-Class-11-Physics-Part-2.pdf`.

| No. | Chapter/unit title | Printed page range | Range evidence / confidence |
|---:|---|---:|---|
| 8 | Mechanical Properties of Solids | 167?179 | OCR title, start read from contents; medium title confidence, derived end |
| 9 | Mechanical Properties of Fluids | 180?201 | OCR title, start read from contents; medium title confidence, derived end |
| 10 | Thermal Properties of Matter | 202?225 | start from contents; end derived; medium range confidence |
| 11 | Thermodynamics | 226?243 | start from contents; end derived; medium range confidence |
| 12 | Kinetic Theory | 244?258 | start from contents; end derived; medium range confidence |
| 13 | Oscillations | 259?277 | start from contents; end derived; medium range confidence |
| 14 | Waves | 278?299 | start from contents; end derived; medium range confidence |

### Part I, old 234-page edition

Contents source: physical PDF page(s) 2, 3, 4 of `data/raw_pdfs/NCERT-Class-11-Physics-Part-1.pdf`. Source volume: `data/raw_pdfs/NCERT-Class-11-Physics-Part-1.pdf`.

| No. | Chapter/unit title | Printed page range | Range evidence / confidence |
|---:|---|---:|---|
| 1 | Physical World | 1?15 | start from contents; end derived; medium range confidence |
| 2 | Units and Measurements | 16?38 | start from contents; end derived; medium range confidence |
| 3 | Motion in a Straight Line | 39?64 | start from contents; end derived; medium range confidence |
| 4 | Motion in a Plane | 65?88 | start from contents; end derived; medium range confidence |
| 5 | Laws of Motion | 89?113 | start from contents; end derived; medium range confidence |
| 6 | Work, Energy and Power | 114?140 | start from contents; end derived; medium range confidence |
| 7 | System of Particles and Rotational Motion | 141?182 | start from contents; end derived; medium range confidence |
| 8 | Gravitation | 183?202 | start from contents; end derived; medium range confidence |

### Frozen historical edition, not the active sequence

The 234-page `old_234p` Physics Part I is frozen evidence. Its contents pages are physical PDF pages 2?4; its chapter sequence differs from the active 143-page edition. Its separate historical list is in JSON.

## Class 12 Chemistry

### Part I

Contents source: physical PDF page(s) 31, 32 of `data/raw_pdfs/NCERT-Class-12-Chemistry-Part-1.pdf`. Source volume: `data/raw_pdfs/NCERT-Class-12-Chemistry-Part-1.pdf`.

| No. | Chapter/unit title | Printed page range | Range evidence / confidence |
|---:|---|---:|---|
| 1 | Solutions | 1?30 | start from contents; end derived; medium range confidence |
| 2 | Electrochemistry | 31?60 | start from contents; end derived; medium range confidence |
| 3 | Chemical Kinetics | 61?88 | start from contents; end derived; medium range confidence |
| 4 | The d-and f-Block Elements | 89?117 | start from contents; end derived; medium range confidence |
| 5 | Coordination Compounds | 118?140 | start from contents; end derived; medium range confidence |

### Part II

Contents source: physical PDF page(s) 19, 20 of `data/raw_pdfs/NCERT-Class-12-Chemistry-Part-2.pdf`. Source volume: `data/raw_pdfs/NCERT-Class-12-Chemistry-Part-2.pdf`.

| No. | Chapter/unit title | Printed page range | Range evidence / confidence |
|---:|---|---:|---|
| 6 | Haloalkanes and Haloarenes | 159?192 | start from contents; end derived; medium range confidence |
| 7 | Alcohols, Phenols and Ethers | 193?226 | start from contents; end derived; medium range confidence |
| 8 | Aldehydes, Ketones and Carboxylic Acids | 227?258 | start from contents; end derived; medium range confidence |
| 9 | Amines | 259?280 | start from contents; end derived; medium range confidence |
| 10 | Biomolecules | 281?302 | start from contents; end derived; medium range confidence |

## Class 12 Mathematics

### Part I

Contents source: physical PDF page(s) 49, 50 of `data/raw_pdfs/NCERT-Class-12-Math-Part-1.pdf`. Source volume: `data/raw_pdfs/NCERT-Class-12-Math-Part-1.pdf`. Explicit chapter ranges are repeated in the Part II PDF at physical page 32.

| No. | Chapter/unit title | Printed page range | Range evidence / confidence |
|---:|---|---:|---|
| 1 | Relations and Functions | 1?17 | explicit in cross-volume contents summary; high |
| 2 | Inverse Trigonometric Functions | 18?33 | explicit in cross-volume contents summary; high |
| 3 | Matrices | 34?75 | explicit in cross-volume contents summary; high |
| 4 | Determinants | 76?103 | explicit in cross-volume contents summary; high |
| 5 | Continuity and Differentiability | 104?146 | explicit in cross-volume contents summary; high |
| 6 | Application of Derivatives | 147?186 | explicit in cross-volume contents summary; high |

### Part II

Contents source: physical PDF page(s) 33, 34 of `data/raw_pdfs/NCERT-Class-12-Math-Part-2.pdf`. Source volume: `data/raw_pdfs/NCERT-Class-12-Math-Part-2.pdf`.

| No. | Chapter/unit title | Printed page range | Range evidence / confidence |
|---:|---|---:|---|
| 7 | Integrals | 225?291 | start from contents; end derived; medium range confidence |
| 8 | Application of Integrals | 292?299 | start from contents; end derived; medium range confidence |
| 9 | Differential Equations | 300?337 | start from contents; end derived; medium range confidence |
| 10 | Vector Algebra | 338?376 | start from contents; end derived; medium range confidence |
| 11 | Three Dimensional Geometry | 377?393 | start from contents; end derived; medium range confidence |
| 12 | Linear Programming | 394?405 | start from contents; end derived; medium range confidence |
| 13 | Probability | 406?438 | start from contents; end derived; medium range confidence |

## Class 12 Physics

### Part I

Contents source: physical PDF page(s) 19, 20, 21 of `data/raw_pdfs/NCERT-Class-12-Physics-Part-1.pdf`. Source volume: `data/raw_pdfs/NCERT-Class-12-Physics-Part-1.pdf`.

| No. | Chapter/unit title | Printed page range | Range evidence / confidence |
|---:|---|---:|---|
| 1 | Electric Charges and Fields | 1?44 | start from contents; end derived; medium range confidence |
| 2 | Electrostatic Potential and Capacitance | 45?80 | start from contents; end derived; medium range confidence |
| 3 | Current Electricity | 81?106 | start from contents; end derived; medium range confidence |
| 4 | Moving Charges and Magnetism | 107?135 | start from contents; end derived; medium range confidence |
| 5 | Magnetism and Matter | 136?153 | start from contents; end derived; medium range confidence |
| 6 | Electromagnetic Induction | 154?176 | start from contents; end derived; medium range confidence |
| 7 | Alternating Current | 177?200 | start from contents; end derived; medium range confidence |
| 8 | Electromagnetic Waves | 201?214 | start from contents; end derived; medium range confidence |

### Part II

Contents source: physical PDF page(s) 26, 27, 28 of `data/raw_pdfs/NCERT-Class-12-Physics-Part-2.pdf`. Source volume: `data/raw_pdfs/NCERT-Class-12-Physics-Part-2.pdf`.

| No. | Chapter/unit title | Printed page range | Range evidence / confidence |
|---:|---|---:|---|
| 9 | Ray Optics and Optical Instruments | 221?254 | start from contents; end derived; medium range confidence |
| 10 | Wave Optics | 255?273 | start from contents; end derived; medium range confidence |
| 11 | Dual Nature of Radiation and Matter | 274?289 | start from contents; end derived; medium range confidence |
| 12 | Atoms | 290?305 | start from contents; end derived; medium range confidence |
| 13 | Nuclei | 306?322 | start from contents; end derived; medium range confidence |
| 14 | Semiconductor Electronics: Materials, Devices and Simple Circuits | 323?343 | start from contents; end derived; medium range confidence |

## Printed-page versus physical-PDF mapping

Do not use printed page ranges as PDF physical page ranges. Directly evidenced examples:

| Source PDF | Printed page | Physical PDF page | Basis |
|---|---:|---:|---|
| `data/raw_pdfs/NCERT-Class-11-Math.pdf` | 1 | 64 | Chapter 1 opener and consecutive printed pagination; answers/front matter precede body. |
| `data/raw_pdfs/NCERT-Class-12-Math-Part-1.pdf` | 2 | 52 | Printed page number in header; physical page 51 is chapter opening/epigraph. |
| `data/raw_pdfs/NCERT-Class-12-Math-Part-2.pdf` | 225 | 35 | Chapter 7 opener carries printed page 225. |

For other chapter starts, physical mappings are not asserted here. Front/end matter and cross-volume contents pages create false matches for numeric-token searches. Chapter rows therefore have `physical_pdf_start_page: null` in JSON.

## Ambiguities and manual verification

- Active Class 11 Physics Part I has no contents page in its own PDF; its seven titles and starts come from physical page 14 of companion Part II. The contents says ?Units and Measurements?; the active chapter opener says ?Units and Measurement?. Confirm against the publisher edition.
- The frozen old 234-page Class 11 Physics Part I differs from the active 143-page edition; keep them separate.
- Class 11 Physics Part II contents-page text corrupts chapter 8 and 9 title glyphs. In-memory OCR reads ?Mechanical Properties of Solids? and ?Mechanical Properties of Fluids?; visually verify physical pages 15?16.
- Printed-to-physical mapping is incomplete and must be done per PDF/edition before range-to-corpus mapping.
- Confirm the active 143-page Class 11 Physics Part I PDF is complete despite having no contents/front matter.

## Coverage

Six class/subject combinations are covered, with **74 active chapter/unit entries** and **8 separate historical entries** for frozen Class 11 Physics Part I. Non-explicit range endpoints are derived and labeled in JSON.
