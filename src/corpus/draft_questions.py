"""Build private development drafts from SmartEd-authored learning material."""
from __future__ import annotations

import argparse
from pathlib import Path
import re

from api.curriculum import Curriculum
from evaluation.contracts import sha256_file
from evaluation.pcm_bench import private_path, validate_benchmark, write_jsonl

from .audit import CORPUS, verify_staged_map

# Original diagrams for review. Coordinates are data values, not evidence annotations.
DIAGRAMS = (
    ("11-physics-2", "Numerical graph", "Time (s)", "Position (m)", [(0, 2), (4, 10)],
     "Use the position-time graph to calculate the velocity.",
     "2 m/s. The slope is (10 − 2) m / (4 − 0) s."),
    ("11-chemistry-5", "Energy profile", "Reaction progress", "Energy (kJ/mol)", [(0, 20), (1, 65), (2, 5)],
     "Using the energy profile, find the overall energy change from reactants to products.",
     "−15 kJ/mol, from 5 − 20. The products are lower in energy."),
    ("11-mathematics-9", "Straight line", "x", "y", [(0, 1), (3, 7)],
     "Read the two labelled points on the line and find its slope.",
     "2. The rise is 6 and the run is 3."),
    ("12-physics-3", "Current-voltage graph", "Voltage (V)", "Current (A)", [(0, 0), (6, 3)],
     "Use the current-voltage graph to find the resistance of the component.",
     "2 ohms. At 6 V the current is 3 A, so R = V/I."),
    ("12-chemistry-3", "First-order plot", "Time (s)", "ln([A]/[A]0)", [(0, 0), (10, -2)],
     "Use the straight line in the concentration plot to estimate the first-order rate constant.",
     "0.20 s⁻¹. The line's slope is −0.20 s⁻¹ and equals −k."),
    ("12-mathematics-6", "Position graph", "t", "f(t)", [(0, 1), (2, 6), (4, 6)],
     "On which open interval is the rate of change zero in the piecewise-linear graph?",
     "2 < t < 4. The plotted line is horizontal there."),
)


def render_diagram(path, title, x_label, y_label, points):
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (740, 430), "#f7f8fe")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=18)
    draw.text((36, 28), title, font=ImageFont.load_default(size=26), fill="#141b3a")
    draw.text((38, 77), y_label, font=font, fill="#333b59")
    draw.text((555, 382), x_label, font=font, fill="#333b59")
    x_values, y_values = zip(*points)
    x_min, x_max = min(x_values), max(x_values)
    y_min, y_max = min(y_values), max(y_values)
    x_plot = [112 + (x - x_min) / (x_max - x_min) * 480 for x in x_values]
    y_plot = [324 - (y - y_min) / (y_max - y_min) * 198 for y in y_values]
    draw.line([(82, 108), (82, 348), (648, 348)], fill="#596387", width=2)
    for y in sorted(set(y_plot)):
        draw.line([(85, y), (630, y)], fill="#d9dff5", width=1)
    draw.line(list(zip(x_plot, y_plot)), fill="#5237be", width=5)
    for (x, y), px, py in zip(points, x_plot, y_plot):
        draw.ellipse((px - 6, py - 6, px + 6, py + 6), fill="#5237be")
        draw.text((px + 10, py - 17), f"({x}, {y})", font=font, fill="#141b3a")
    image.save(path)


def classify(prompt):
    if re.search(r"\b(calculate|compute|how many|evaluate|find)\b", prompt, re.IGNORECASE):
        return "numerical"
    if re.search(r"\b(equation|formula|expression|identity)\b", prompt, re.IGNORECASE):
        return "formula"
    return "conceptual"


def questions(catalog, snapshot, image_dir):
    rows = []

    def add(chapter, suffix, query, answer, kind, *, image=None, answerability="answerable"):
        source = ("original synthetic diagram" if image else "synthetic original question" if suffix in {"M", "F"}
                  else "SmartEd authored curriculum")
        if answerability != "answerable":
            source = "synthetic corpus boundary"
        rows.append({
            "query_id": f"PCM-M2-{chapter['id']}-{suffix}", "query": query, "chapter_id": chapter["id"],
            "chapter_group": chapter["id"], "question_family": f"curriculum:{chapter['id']}" if suffix in {"A", "B"} else f"{chapter['id']}:{suffix}",
            "grade": chapter["grade"], "subject": chapter["subject"], "reasoning_type": kind,
            "difficulty": "easy" if suffix == "A" else "medium",
            "answerability": answerability,
            "corpus_snapshot": snapshot, "split": "validation", "adjudication_state": "draft",
            "reviewers": [], "expected_answer": answer, "image_path": image,
            "evidence": [], "judgments": [], "hard_negative_page_ids": [],
            "source_provenance": source,
            "review_note": "Draft answer and retrieval candidates require independent human review.",
        })

    for chapter in catalog.chapters.values():
        if not any(page in catalog.text for page in chapter["pages"]):
            continue
        prompt = chapter["question"]
        choices = "; ".join(chapter[key] for key in ("distractor_1", "answer", "distractor_2", "distractor_3"))
        answer = f"{chapter['answer']}. {chapter['explanation']}"
        add(chapter, "A", f"{prompt} Options: {choices}.", answer, classify(prompt))
        add(chapter, "B",
            f'For "{prompt}", a classmate proposes "{chapter["distractor_1"]}". What is the error, and what answer and reasoning should replace it?',
            answer, classify(prompt))

    for key, title, x_label, y_label, points, prompt, answer in DIAGRAMS:
        chapter = catalog.chapters[key]
        if any(page in catalog.text for page in chapter["pages"]):
            path = image_dir / f"{key}.png"
            render_diagram(path, title, x_label, y_label, points)
            add(chapter, "D", prompt, answer, "diagram", image=str(path.relative_to(image_dir.parent)))

    # Out-of-scope contrast cases are deliberately unrelated to the anchor topic.
    boundary_specs = (
        ("11-physics-2", "What platform will my local train leave from tomorrow morning?"),
        ("11-chemistry-4", "What is the current retail price of a specific brand of ethanol in my city?"),
        ("11-mathematics-9", "What was the live closing price of a particular stock today?"),
        ("12-physics-3", "What is the account balance on my electricity bill today?"),
        ("12-chemistry-3", "Is my local pharmacy currently open?"),
        ("12-mathematics-6", "Can you tell me which exam room my school assigned me this term?"),
    )
    for key, query in boundary_specs:
        add(catalog.chapters[key], "X", query,
            "The textbook cannot establish this fact. State the limitation and ask the student to consult the relevant live or private source.",
            "boundary", answerability="out_of_scope")
    ambiguity_specs = (
        ("11-physics-2", "A car moves with constant acceleration for four seconds. How far does it move?",
         "The initial velocity and acceleration are missing. Time alone does not determine displacement."),
        ("11-chemistry-1", "A sample contains three moles of a compound. What mass does it have?",
         "The substance or molar mass is needed to convert moles to mass."),
        ("11-mathematics-9", "A line passes through (2, 3). What is its slope?",
         "A single point cannot determine the slope. A second point or another independent condition is required."),
        ("12-physics-3", "There is a current through a resistor. What is the voltage across it?",
         "Both the resistance and the current magnitude are required to calculate voltage from Ohm’s law."),
        ("12-chemistry-3", "A reaction is first-order. What is its half-life in seconds?",
         "The rate constant or concentration versus time observations are needed to compute a numerical half-life."),
        ("12-mathematics-6", "A student says a function has a stationary point at x = 2. Is it a maximum?",
         "The stationary point alone is insufficient. The derivative sign change, suitable second derivative evidence, or the function is needed."),
    )
    for key, query, answer in ambiguity_specs:
        add(catalog.chapters[key], "U", query, answer, "boundary", answerability="unanswerable")
    multi_concept = (
        ("11-physics-4", "A 22 N horizontal push acts on a 4 kg sled while friction acts backward with 6 N. What are the acceleration and its direction?",
         "The net horizontal force is 16 N forward. Dividing by 4 kg gives 4 m/s² forward."),
        ("11-chemistry-4", "Both carbon dioxide and water have polar bonds. Why can one molecule have zero net dipole while the other has a nonzero dipole?",
         "Linear CO₂ has equal opposite bond dipoles. Bent H₂O has bond dipoles that do not cancel."),
        ("11-mathematics-9", "Find the perpendicular bisector of the segment with endpoints (0, 0) and (4, 2). Use both the midpoint and the slopes in your explanation.",
         "The midpoint is (2, 1). The segment slope is 1/2, so the perpendicular slope is −2. Its equation is y = −2x + 5."),
        ("12-physics-2", "A capacitor stays connected to an ideal battery while its plate separation doubles. How do its voltage and stored charge change?",
         "Voltage stays fixed. The capacitance halves, so Q = CV gives half the original charge."),
        ("12-chemistry-3", "A first-order reaction has a five-minute half-life. What fraction remains after ten minutes, and what is its rate constant in inverse minutes?",
         "One quarter remains after two half-lives. k = ln(2)/5, approximately 0.139 min⁻¹."),
        ("12-mathematics-6", "Find the absolute maximum of f(x) = x(6 − x) for 0 ≤ x ≤ 6. Compare any stationary point with both endpoints.",
         "f′(x) = 6 − 2x vanishes at 3. The endpoints give zero and f(3) = 9, so the maximum is 9."),
    )
    for key, query, answer in multi_concept:
        chapter = catalog.chapters[key]
        if any(page in catalog.text for page in chapter["pages"]):
            add(chapter, "M", query, answer, "multi_concept")
    formula_specs = (
        ("11-physics-5", "Write the kinetic energy as a function of mass m and speed v. What is the ratio of final to initial energy if the mass doubles and the speed halves?",
         "K = mv²/2. The ratio is 2 × (1/2)² = 1/2."),
        ("11-chemistry-6", "For an ideal-gas equilibrium, write Kp in terms of Kc, R, T and Δn. Define Δn using the balanced gas-phase equation.",
         "Kp = Kc(RT)^Δn. Δn is the sum of gaseous product coefficients minus the sum of gaseous reactant coefficients."),
        ("11-mathematics-8", "Express the sum of the first n terms of an arithmetic progression in terms of first term a and common difference d.",
         "Sₙ = n[2a + (n−1)d]/2. Pairing the first and last terms gives the same sum for each pair."),
        ("12-physics-2", "Write V(r) for a point charge Q in vacuum, taking V at infinity to be zero. How does V change when r becomes 2r?",
         "V(r) = Q/(4πε₀r), so at twice the distance the potential is half as large."),
        ("12-chemistry-1", "Express molality and solute mole fraction using nₛ moles of solute, nᵥ moles of solvent and solvent mass W in kilograms.",
         "Molality = nₛ/W. Solute mole fraction = nₛ/(nₛ+nᵥ)."),
        ("12-mathematics-7", "Choose a substitution for the integral of 2x/(4+x²) and write the antiderivative.",
         "Set u = 4+x², so du = 2x dx. The antiderivative is ln(4+x²)+C."),
    )
    for key, query, answer in formula_specs:
        chapter = catalog.chapters[key]
        if any(page in catalog.text for page in chapter["pages"]):
            add(chapter, "F", query, answer, "formula")
    return rows


def add_pool(rows, catalog):
    for row in rows:
        pool = catalog.retrieve(row["query"], subject=row["subject"], grade=row["grade"])
        # Include up to two verified chapter pages for reviewer exploration if search missed the chapter.
        anchors = [pid for pid in catalog.chapters[row["chapter_id"]]["pages"] if pid in catalog.text]
        candidates = {page["page_id"] for page in pool}
        if row["answerability"] == "answerable" and not candidates.intersection(anchors):
            candidates.update(anchors[:2])
        row["review_candidates"] = []
        row["candidate_hard_negative_page_ids"] = []
        for pid in sorted(candidates):
            source = catalog.pages[pid]
            row["review_candidates"].append({
                "page_id": pid, "chapter_id": source["chapter_id"], "printed_page": source["printed_page"],
                "physical_pdf_page": source["physical_pdf_page"], "source_pdf": source["source_pdf"],
                "source_sha256": source["source_sha256"],
            })
            if source["chapter_id"] != row["chapter_id"] or row["answerability"] != "answerable":
                row["candidate_hard_negative_page_ids"].append(pid)
        row["judgments"] = [{"page_id": pid, "label": "unjudged", "reviewers": []}
                            for pid in sorted(candidates)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--map", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        output = private_path(args.output_dir)
        if output.exists():
            raise FileExistsError(output)
        verify_staged_map(args.map)
        catalog = Curriculum(page_map=args.map)
        corpus_snapshot = f"sha256:{sha256_file(CORPUS)}"
        image_dir = output / "diagrams"
        image_dir.mkdir(parents=True, exist_ok=False)
        rows = questions(catalog, corpus_snapshot, image_dir)
        add_pool(rows, catalog)
        validate_benchmark(rows, catalog, corpus_snapshot, reviewed=False)
        write_jsonl(output / "review-packet.jsonl", rows)
        print(f"Prepared {len(rows)} draft questions under {output}")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
