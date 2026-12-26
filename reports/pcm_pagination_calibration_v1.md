# NCERT PCM Printed-to-Physical Pagination Calibration v1

**Conclusion: `CALIBRATION_PARTIALLY_VALIDATED`**

The recorded page-margin evidence validates stable pagination segments for most active volumes. Some volumes and chapter endpoints remain partial or unresolved; use only the intervals listed below. No canonical page IDs are assigned.

## Method and exclusions

The calibration used TOC locations from the discovery report and Arabic page-number markers in top/bottom and outer side margins. TOC pages were not anchors. Protected and incident-affected pages were skipped before extracting page text. No body text or sentence matching was used. The offset is `d = printed minus physical`; therefore `physical PDF page = printed page minus d`. Roman preliminary numbering is separate.

- Active source PDFs checked: **11**; SHA-256 and page counts match the manifest.
- Restricted pages excluded: **15 unique**; incident-affected pages: **2**, both included in those 15. No restricted IDs or page numbers are reported.
- Chapter ranges: **54 confirmed**, **11 partial**, **9 unresolved**.

## Source summary

| Class / subject / part | PDF | SHA-256 | PDF pages | TOC physical pages | Main calibrated printed span | Rule | Anchors / transitions | Confidence |
|---|---|---|---:|---|---|---|---:|---|
| 11 / Chemistry / Part I | `data/raw_pdfs/NCERT-Class-11-Chemistry-Part-1.pdf` | `2be61c95e3c4726f9345418f2783415b26c799296c84d79614728e4273bf92e0` | 252 | 29, 30, 31 | 2-212 | physical = printed + 32 | 149 / 148 | high |
| 11 / Chemistry / Part II | `data/raw_pdfs/NCERT-Class-11-Chemistry-Part-2.pdf` | `537e2957f36eba5a198f40d9e656c5b4abb9d636c20eff71bb5e938c084031bb` | 108 | 9 | 235-327 | physical = printed minus 219 | 47 / 46 | high |
| 11 / Mathematics / Single volume | `data/raw_pdfs/NCERT-Class-11-Math.pdf` | `c4e8d9160bafc4e55029483e2110e1cd3463600298ab748fc0aa434890c01cdc` | 376 | 52, 53, 54, 55 | 4-313 | physical = printed + 63 | 269 / 268 | high |
| 11 / Physics / Part I | `data/raw_pdfs_new/NCERT-Class-11-Physics-Part-1_143p.pdf` | `224e6b4e21c5701c84fdccab885b0e15d212509b73e3720c7fd64d6716928be8` | 143 | 14 | 2-143 | physical = printed | 109 / 108 | high |
| 11 / Physics / Part II | `data/raw_pdfs/NCERT-Class-11-Physics-Part-2.pdf` | `2bc5f2f38c6755164a14e899358a20d219331cf1587be8b17227f5e944b24f65` | 164 | 15, 16 | 168-299 | physical = printed minus 135 | 109 / 108 | high |
| 12 / Chemistry / Part I | `data/raw_pdfs/NCERT-Class-12-Chemistry-Part-1.pdf` | `5834a598500406f45b4087c33e9b7769138885646061a68c3e9a90869ed8e5a7` | 172 | 31, 32 | - | unresolved | 0 / 0 | insufficient |
| 12 / Chemistry / Part II | `data/raw_pdfs/NCERT-Class-12-Chemistry-Part-2.pdf` | `52a83f64c338396574f31f043aa98623faa901651463b1c144f42dd25dc8749b` | 164 | 19, 20 | 261-279 | physical = printed minus 138 | 10 / 9 | medium_local_only |
| 12 / Mathematics / Part I | `data/raw_pdfs/NCERT-Class-12-Math-Part-1.pdf` | `55ada3f6f46e75b89c7f8813ba50ed17607c2b0f9e916e54057ce201da913d50` | 236 | 49, 50 | 2-186 | physical = printed + 50 | 168 / 167 | high |
| 12 / Mathematics / Part II | `data/raw_pdfs/NCERT-Class-12-Math-Part-2.pdf` | `613107f5aadbf86dc906048c4de46c478db2f3461f5c620ddcf060a77a223b17` | 248 | 33, 34 | 226-438 | physical = printed minus 190 | 123 / 122 | high |
| 12 / Physics / Part I | `data/raw_pdfs/NCERT-Class-12-Physics-Part-1.pdf` | `b526a034493d3babd9d618426bd28533bd883c9ee56af7ff4a2c44cfc6235e64` | 236 | 19, 20, 21 | 2-214 | physical = printed + 22 | 190 / 189 | high |
| 12 / Physics / Part II | `data/raw_pdfs/NCERT-Class-12-Physics-Part-2.pdf` | `1773fd08fa0d72b92078e06353b2d568725f61396d780ba52dd19d2d9f2d5a4f` | 152 | 26, 27, 28 | 222-342 | physical = printed minus 191 | 107 / 106 | high |

## Per-volume evidence and chapter mappings

### Class 11 Chemistry - Part I

- Source: `data/raw_pdfs/NCERT-Class-11-Chemistry-Part-1.pdf`; edition: `reprint_2026-27`.
- SHA-256: `2be61c95e3c4726f9345418f2783415b26c799296c84d79614728e4273bf92e0`; physical PDF pages: 252.
- TOC source PDF: `data/raw_pdfs/NCERT-Class-11-Chemistry-Part-1.pdf`; physical TOC page(s): 29, 30, 31; confidence: high; bookmarks: 2; PDF page labels: none.
- Main Arabic segment: printed 2-212 to physical 34-244; `physical = printed + 32`; 149 anchors and 148 consistent consecutive transitions.
- Separate preliminary/end-matter runs: printed 2-12, physical = printed + 20 (7 anchors; front matter); printed 215-231, physical = printed minus 214 (16 anchors; answers/end matter first).
- Ambiguity: The recorded margin scan has competing physical runs for printed labels 2-12 (one front-matter run and one main-pagination run). These labels are excluded from chapter mapping until independently resolved.
- Roman preliminary markers: 154 counted separately; ambiguous margin pages: 50; no-marker pages: 27; restricted pages skipped: 0 (count only).

| Chapter | Printed range | Status | Mappable subranges (printed to physical PDF) |
|---|---:|---|---|
| 1. Some Basic Concepts of Chemistry | 1-28 | partial | 13-28 to 45-60 |
| 2. Structure of Atom | 29-73 | confirmed | 29-73 to 61-105 |
| 3. Classification of Elements and Periodicity in Properties | 74-99 | confirmed | 74-99 to 106-131 |
| 4. Chemical Bonding and Molecular Structure | 100-135 | confirmed | 100-135 to 132-167 |
| 5. Thermodynamics | 136-167 | confirmed | 136-167 to 168-199 |
| 6. Equilibrium | 168-214 | partial | 168-212 to 200-244 |

### Class 11 Chemistry - Part II

- Source: `data/raw_pdfs/NCERT-Class-11-Chemistry-Part-2.pdf`; edition: `reprint_2026-27`.
- SHA-256: `537e2957f36eba5a198f40d9e656c5b4abb9d636c20eff71bb5e938c084031bb`; physical PDF pages: 108.
- TOC source PDF: `data/raw_pdfs/NCERT-Class-11-Chemistry-Part-2.pdf`; physical TOC page(s): 9; confidence: high; bookmarks: 0; PDF page labels: none.
- Main Arabic segment: printed 235-327 to physical 16-108; `physical = printed minus 219`; 47 anchors and 46 consistent consecutive transitions.
- Separate preliminary/end-matter runs: printed 1-10, physical = printed (8 anchors; front matter); printed 329-331, physical = printed minus 317 (3 anchors; end matter).
- Roman preliminary markers: 53 counted separately; ambiguous margin pages: 9; no-marker pages: 37; restricted pages skipped: 2 (count only).

| Chapter | Printed range | Status | Mappable subranges (printed to physical PDF) |
|---|---:|---|---|
| 7. Redox Reactions | 235-255 | confirmed | 235-255 to 16-36 |
| 8. Organic Chemistry  -  Some Basic Principles and Techniques | 256-294 | confirmed | 256-294 to 37-75 |
| 9. Hydrocarbons | 295-327 | confirmed | 295-327 to 76-108 |

### Class 11 Mathematics - Single volume

- Source: `data/raw_pdfs/NCERT-Class-11-Math.pdf`; edition: `reprint_2026-27`.
- SHA-256: `c4e8d9160bafc4e55029483e2110e1cd3463600298ab748fc0aa434890c01cdc`; physical PDF pages: 376.
- TOC source PDF: `data/raw_pdfs/NCERT-Class-11-Math.pdf`; physical TOC page(s): 52, 53, 54, 55; confidence: high; bookmarks: 0; PDF page labels: none.
- Main Arabic segment: printed 4-313 to physical 67-376; `physical = printed + 63`; 269 anchors and 268 consistent consecutive transitions.
- Separate preliminary/end-matter runs: printed 315-356, physical = printed + 313 (33 anchors; answers first); printed 357-364, physical = printed + 301 (8 anchors; supplementary matter).
- Roman preliminary markers: 12 counted separately; ambiguous margin pages: 40; no-marker pages: 18; restricted pages skipped: 2 (count only).

| Chapter | Printed range | Status | Mappable subranges (printed to physical PDF) |
|---|---:|---|---|
| 1. Sets | 1-23 | partial | 4-23 to 67-86 |
| 2. Relations and Functions | 24-42 | confirmed | 24-42 to 87-105 |
| 3. Trigonometric Functions | 43-75 | confirmed | 43-75 to 106-138 |
| 4. Complex Numbers and Quadratic Equations | 76-88 | confirmed | 76-88 to 139-151 |
| 5. Linear Inequalities | 89-99 | confirmed | 89-99 to 152-162 |
| 6. Permutations and Combinations | 100-125 | confirmed | 100-125 to 163-188 |
| 7. Binomial Theorem | 126-134 | confirmed | 126-134 to 189-197 |
| 8. Sequences and Series | 135-150 | confirmed | 135-150 to 198-213 |
| 9. Straight Lines | 151-175 | confirmed | 151-175 to 214-238 |
| 10. Conic Sections | 176-207 | confirmed | 176-207 to 239-270 |
| 11. Introduction to Three Dimensional Geometry | 208-216 | confirmed | 208-216 to 271-279 |
| 12. Limits and Derivatives | 217-256 | confirmed | 217-256 to 280-319 |
| 13. Statistics | 257-288 | confirmed | 257-288 to 320-351 |
| 14. Probability | 289-313 | confirmed | 289-313 to 352-376 |

### Class 11 Physics - Part I

- Source: `data/raw_pdfs_new/NCERT-Class-11-Physics-Part-1_143p.pdf`; edition: `new_143p`.
- SHA-256: `224e6b4e21c5701c84fdccab885b0e15d212509b73e3720c7fd64d6716928be8`; physical PDF pages: 143.
- TOC source PDF: `data/raw_pdfs/NCERT-Class-11-Physics-Part-2.pdf`; physical TOC page(s): 14; confidence: high; bookmarks: 5; PDF page labels: none.
- Main Arabic segment: printed 2-143 to physical 2-143; `physical = printed`; 109 anchors and 108 consistent consecutive transitions.
- Roman preliminary markers: 60 counted separately; ambiguous margin pages: 23; no-marker pages: 6; restricted pages skipped: 5 (count only).

| Chapter | Printed range | Status | Mappable subranges (printed to physical PDF) |
|---|---:|---|---|
| 1. Units and Measurements | 1-12 | partial | 2-12 to 2-12 |
| 2. Motion in a Straight Line | 13-36 | confirmed | 13-36 to 13-36 |
| 3. Motion in a Plane | 37-48 | confirmed | 37-48 to 37-48 |
| 4. Laws of Motion | 49-70 | confirmed | 49-70 to 49-70 |
| 5. Work, Energy and Power | 71-91 | confirmed | 71-91 to 71-91 |
| 6. System of Particles and Rotational Motion | 92-126 | confirmed | 92-126 to 92-126 |
| 7. Gravitation | 127-143 | confirmed | 127-143 to 127-143 |

### Class 11 Physics - Part II

- Source: `data/raw_pdfs/NCERT-Class-11-Physics-Part-2.pdf`; edition: `reprint_2026-27`.
- SHA-256: `2bc5f2f38c6755164a14e899358a20d219331cf1587be8b17227f5e944b24f65`; physical PDF pages: 164.
- TOC source PDF: `data/raw_pdfs/NCERT-Class-11-Physics-Part-2.pdf`; physical TOC page(s): 15, 16; confidence: high; bookmarks: 0; PDF page labels: none.
- Main Arabic segment: printed 168-299 to physical 33-164; `physical = printed minus 135`; 109 anchors and 108 consistent consecutive transitions.
- Separate preliminary/end-matter runs: printed 300-314, physical = printed minus 283 (9 anchors; answers before main part).
- Roman preliminary markers: 20 counted separately; ambiguous margin pages: 22; no-marker pages: 20; restricted pages skipped: 0 (count only).

| Chapter | Printed range | Status | Mappable subranges (printed to physical PDF) |
|---|---:|---|---|
| 8. Mechanical Properties of Solids | 167-179 | partial | 168-179 to 33-44 |
| 9. Mechanical Properties of Fluids | 180-201 | confirmed | 180-201 to 45-66 |
| 10. Thermal Properties of Matter | 202-225 | confirmed | 202-225 to 67-90 |
| 11. Thermodynamics | 226-243 | confirmed | 226-243 to 91-108 |
| 12. Kinetic Theory | 244-258 | confirmed | 244-258 to 109-123 |
| 13. Oscillations | 259-277 | confirmed | 259-277 to 124-142 |
| 14. Waves | 278-299 | confirmed | 278-299 to 143-164 |

### Class 12 Chemistry - Part I

- Source: `data/raw_pdfs/NCERT-Class-12-Chemistry-Part-1.pdf`; edition: `reprint_2026-27`.
- SHA-256: `5834a598500406f45b4087c33e9b7769138885646061a68c3e9a90869ed8e5a7`; physical PDF pages: 172.
- TOC source PDF: `data/raw_pdfs/NCERT-Class-12-Chemistry-Part-1.pdf`; physical TOC page(s): 31, 32; confidence: high; bookmarks: 0; PDF page labels: none.
- No reliable Arabic printed-to-physical rule: the recorded scan found no eligible Arabic anchors.
- Roman preliminary markers: 38 counted separately; ambiguous margin pages: 5; no-marker pages: 154; restricted pages skipped: 1 (count only).

| Chapter | Printed range | Status | Mappable subranges (printed to physical PDF) |
|---|---:|---|---|
| 1. Solutions | 1-30 | unresolved | - |
| 2. Electrochemistry | 31-60 | unresolved | - |
| 3. Chemical Kinetics | 61-88 | unresolved | - |
| 4. The d-and f-Block Elements | 89-117 | unresolved | - |
| 5. Coordination Compounds | 118-140 | unresolved | - |

### Class 12 Chemistry - Part II

- Source: `data/raw_pdfs/NCERT-Class-12-Chemistry-Part-2.pdf`; edition: `reprint_2026-27`.
- SHA-256: `52a83f64c338396574f31f043aa98623faa901651463b1c144f42dd25dc8749b`; physical PDF pages: 164.
- TOC source PDF: `data/raw_pdfs/NCERT-Class-12-Chemistry-Part-2.pdf`; physical TOC page(s): 19, 20; confidence: high; bookmarks: 0; PDF page labels: none.
- Main Arabic segment: printed 261-279 to physical 123-141; `physical = printed minus 138`; 10 anchors and 9 consistent consecutive transitions.
- Separate preliminary/end-matter runs: printed 344-354, physical = printed minus 343 (9 anchors; appendix/end matter).
- Roman preliminary markers: 22 counted separately; ambiguous margin pages: 3; no-marker pages: 145; restricted pages skipped: 2 (count only).

| Chapter | Printed range | Status | Mappable subranges (printed to physical PDF) |
|---|---:|---|---|
| 6. Haloalkanes and Haloarenes | 159-192 | unresolved | - |
| 7. Alcohols, Phenols and Ethers | 193-226 | unresolved | - |
| 8. Aldehydes, Ketones and Carboxylic Acids | 227-258 | unresolved | - |
| 9. Amines | 259-280 | partial | 261-279 to 123-141 |
| 10. Biomolecules | 281-302 | unresolved | - |

### Class 12 Mathematics - Part I

- Source: `data/raw_pdfs/NCERT-Class-12-Math-Part-1.pdf`; edition: `reprint_2026-27`.
- SHA-256: `55ada3f6f46e75b89c7f8813ba50ed17607c2b0f9e916e54057ce201da913d50`; physical PDF pages: 236.
- TOC source PDF: `data/raw_pdfs/NCERT-Class-12-Math-Part-1.pdf`; physical TOC page(s): 49, 50; confidence: high; bookmarks: 0; PDF page labels: none.
- Main Arabic segment: printed 2-186 to physical 52-236; `physical = printed + 50`; 168 anchors and 167 consistent consecutive transitions.
- Separate preliminary/end-matter runs: printed 188-224, physical = printed minus 186 (28 anchors; answers first).
- Roman preliminary markers: 9 counted separately; ambiguous margin pages: 23; no-marker pages: 13; restricted pages skipped: 2 (count only).

| Chapter | Printed range | Status | Mappable subranges (printed to physical PDF) |
|---|---:|---|---|
| 1. Relations and Functions | 1-17 | partial | 2-17 to 52-67 |
| 2. Inverse Trigonometric Functions | 18-33 | confirmed | 18-33 to 68-83 |
| 3. Matrices | 34-75 | confirmed | 34-75 to 84-125 |
| 4. Determinants | 76-103 | confirmed | 76-103 to 126-153 |
| 5. Continuity and Differentiability | 104-146 | confirmed | 104-146 to 154-196 |
| 6. Application of Derivatives | 147-186 | confirmed | 147-186 to 197-236 |

### Class 12 Mathematics - Part II

- Source: `data/raw_pdfs/NCERT-Class-12-Math-Part-2.pdf`; edition: `reprint_2026-27`.
- SHA-256: `613107f5aadbf86dc906048c4de46c478db2f3461f5c620ddcf060a77a223b17`; physical PDF pages: 248.
- TOC source PDF: `data/raw_pdfs/NCERT-Class-12-Math-Part-2.pdf`; physical TOC page(s): 33, 34; confidence: high; bookmarks: 4; PDF page labels: none.
- Main Arabic segment: printed 226-438 to physical 36-248; `physical = printed minus 190`; 123 anchors and 122 consistent consecutive transitions.
- Roman preliminary markers: 31 counted separately; ambiguous margin pages: 70; no-marker pages: 51; restricted pages skipped: 1 (count only).

| Chapter | Printed range | Status | Mappable subranges (printed to physical PDF) |
|---|---:|---|---|
| 7. Integrals | 225-291 | partial | 226-291 to 36-101 |
| 8. Application of Integrals | 292-299 | confirmed | 292-299 to 102-109 |
| 9. Differential Equations | 300-337 | confirmed | 300-337 to 110-147 |
| 10. Vector Algebra | 338-376 | confirmed | 338-376 to 148-186 |
| 11. Three Dimensional Geometry | 377-393 | confirmed | 377-393 to 187-203 |
| 12. Linear Programming | 394-405 | confirmed | 394-405 to 204-215 |
| 13. Probability | 406-438 | confirmed | 406-438 to 216-248 |

### Class 12 Physics - Part I

- Source: `data/raw_pdfs/NCERT-Class-12-Physics-Part-1.pdf`; edition: `reprint_2026-27`.
- SHA-256: `b526a034493d3babd9d618426bd28533bd883c9ee56af7ff4a2c44cfc6235e64`; physical PDF pages: 236.
- TOC source PDF: `data/raw_pdfs/NCERT-Class-12-Physics-Part-1.pdf`; physical TOC page(s): 19, 20, 21; confidence: high; bookmarks: 1; PDF page labels: none.
- Main Arabic segment: printed 2-214 to physical 24-236; `physical = printed + 22`; 190 anchors and 189 consistent consecutive transitions.
- Separate preliminary/end-matter runs: printed 216-220, physical = printed minus 214 (5 anchors; answers first).
- Roman preliminary markers: 29 counted separately; ambiguous margin pages: 19; no-marker pages: 18; restricted pages skipped: 0 (count only).

| Chapter | Printed range | Status | Mappable subranges (printed to physical PDF) |
|---|---:|---|---|
| 1. Electric Charges and Fields | 1-44 | partial | 2-44 to 24-66 |
| 2. Electrostatic Potential and Capacitance | 45-80 | confirmed | 45-80 to 67-102 |
| 3. Current Electricity | 81-106 | confirmed | 81-106 to 103-128 |
| 4. Moving Charges and Magnetism | 107-135 | confirmed | 107-135 to 129-157 |
| 5. Magnetism and Matter | 136-153 | confirmed | 136-153 to 158-175 |
| 6. Electromagnetic Induction | 154-176 | confirmed | 154-176 to 176-198 |
| 7. Alternating Current | 177-200 | confirmed | 177-200 to 199-222 |
| 8. Electromagnetic Waves | 201-214 | confirmed | 201-214 to 223-236 |

### Class 12 Physics - Part II

- Source: `data/raw_pdfs/NCERT-Class-12-Physics-Part-2.pdf`; edition: `reprint_2026-27`.
- SHA-256: `1773fd08fa0d72b92078e06353b2d568725f61396d780ba52dd19d2d9f2d5a4f`; physical PDF pages: 152.
- TOC source PDF: `data/raw_pdfs/NCERT-Class-12-Physics-Part-2.pdf`; physical TOC page(s): 26, 27, 28; confidence: high; bookmarks: 0; PDF page labels: none.
- Main Arabic segment: printed 222-342 to physical 31-151; `physical = printed minus 191`; 107 anchors and 106 consistent consecutive transitions.
- Separate preliminary/end-matter runs: printed 344-354, physical = printed minus 343 (9 anchors; appendix/end matter).
- Roman preliminary markers: 14 counted separately; ambiguous margin pages: 16; no-marker pages: 16; restricted pages skipped: 0 (count only).

| Chapter | Printed range | Status | Mappable subranges (printed to physical PDF) |
|---|---:|---|---|
| 9. Ray Optics and Optical Instruments | 221-254 | partial | 222-254 to 31-63 |
| 10. Wave Optics | 255-273 | confirmed | 255-273 to 64-82 |
| 11. Dual Nature of Radiation and Matter | 274-289 | confirmed | 274-289 to 83-98 |
| 12. Atoms | 290-305 | confirmed | 290-305 to 99-114 |
| 13. Nuclei | 306-322 | confirmed | 306-322 to 115-131 |
| 14. Semiconductor Electronics: Materials, Devices and Simple Circuits | 323-343 | partial | 323-342 to 132-151 |

## Unresolved issues and needed evidence

- **Class 12 Chemistry Part I:** TOC is present, but no reliable Arabic folio anchors were available in the recorded scan. A fresh inspection of legible margin markers on eligible nonrestricted pages, or publisher pagination evidence tied to this exact PDF hash, is needed.
- **Class 11 Chemistry Part I:** printed labels 2-12 occur in competing physical runs. Those labels are excluded from Chapter 1 mapping pending independent resolution.
- Treat chapter pages outside calibrated spans as unmapped. Do not extend an offset through inserted answer, appendix, or preliminary matter.
- **Class 11 Physics Part I:** the active 143-page edition has no TOC within its own PDF. Its chapter list comes from the companion Part II contents pages recorded in discovery. The direct page rule is supported for printed pages 2-143; printed page 1 lacks a visible marker.
- Roman preliminary pagination remains unmapped separately. The PDFs have no embedded page labels.
- The available scan record preserves aggregate anchor counts and transition counts, not every anchor tuple. No individual anchor pairs have been reconstructed.

## Validation assertions

- Manifest SHA-256 and page counts match for all 11 active source PDFs.
- TOC pages and all 15 restricted pages were excluded from anchor evidence; both incident pages are within that excluded set.
- No restricted page IDs or numbers appear in the report.
- No body text, semantic matching, or inferred missing offset was used.
- Confirmed + partial + unresolved chapter statuses account for every discovery entry.
- Restricted pages used as evidence: **0**.

**CALIBRATION_PARTIALLY_VALIDATED**
