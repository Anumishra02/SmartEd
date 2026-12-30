"""Capture and score a versioned end-to-end tutor benchmark on development queries."""
from __future__ import annotations

import argparse
import inspect
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from corpus.audit import verify_staged_map
from rag.context_builder import ContextBuilder
from rag.generator import provider_from_environment
from rag.pipeline import RAGPipeline
from .contracts import load_jsonl, sha256_file
from .m5_offline_tutor import OfflineRetriever, verifier_contracts
from .m5_retrieval import describe_latency, evaluation_rows, measured
from .m6_review import read, write
from .pcm_bench import private_path
from .silver_development import METHOD, verified_rows
from .tutor_outcomes import score_record, summarize

CASES = {
    "PCM-M2-12-chemistry-3-X": "unsupported_current_information",
    "PCM-M2-12-chemistry-3-U": "missing_kinetic_rate_constant",
    "PCM-M2-12-chemistry-9-B": "plausible_false_premise",
    "M5-aniline-structure-3": "charge_and_structure",
    "M5-rate-sign-2": "sign_of_rate",
    "M5-ohm-1": "electrical_value_and_units",
    "M5-boundary-1": "missing_mass",
    "M5-boundary-5": "missing_integrand",
    "M5-boundary-6": "unsupported_current_information",
    "M5-arrhenius-3": "activation_energy_sign_and_units",
    "M5-integral-partial-2": "sign_and_domain_of_symbolic_answer",
    "M5-diazonium-1": "chemical_structure_disambiguation",
}
EXTENDED_CASES = CASES | {
    "M5-force-mass-3": "opposing_forces_multistep",
    "M5-resistivity-3": "proportional_reasoning",
    "M5-integral-sub-1": "mathematical_derivation",
    "M5-inertia-3": "image_force_diagram",
    "M8-diazonium-reaction": "reaction_reagents_and_temperature",
}
SCORABLE = {"ok", "abstained", "insufficient_evidence"}


def force_diagram():
    """Render the original diagram used for the balanced-forces benchmark."""
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (720, 360), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((306, 124, 414, 226), outline="black", width=4)
    for start, end in [((306, 175), (156, 175)), ((414, 175), (564, 175)),
                       ((360, 124), (360, 52)), ((360, 226), (360, 298))]:
        draw.line((start, end), fill="black", width=4)
        dx, dy = (end[0] - start[0]) / 10, (end[1] - start[1]) / 10
        draw.polygon([end, (end[0] - dx - dy / 2, end[1] - dy + dx / 2),
                      (end[0] - dx + dy / 2, end[1] - dy - dx / 2)], fill="black")
    draw.text((221, 146), "4 N", fill="black", font_size=20)
    draw.text((465, 146), "4 N", fill="black", font_size=20)
    draw.text((377, 72), "8 N", fill="black", font_size=20)
    draw.text((377, 262), "8 N", fill="black", font_size=20)
    draw.text((158, 320), "The block is already sliding to the right.", fill="black", font_size=21)
    stream = BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()


def observed_usage(case):
    calls = case.get("usage", {})
    fields = ("input_tokens", "output_tokens", "total_tokens")
    incomplete_image = case.get("input_modality") == "image" and "generation" in calls and "image_extraction" not in calls
    return {field: sum(call[field] for call in calls.values()) if calls and not incomplete_image
            and all(field in c for c in calls.values())
            else None for field in fields}


def score_reviews(capture, reviews, rows):
    if capture["mode"] != "live":
        raise ValueError("Live quality scoring requires an authorized live capture")
    outcomes = {row["query_id"]: row for row in capture["cases"] if row["status"] in SCORABLE}
    if not outcomes or len(reviews) != len(outcomes) or {r["query_id"] for r in reviews} != set(outcomes):
        raise ValueError("Provide one review for every scorable live case")
    scored = []
    for review in reviews:
        key = review["query_id"]
        observed = outcomes[key]
        answered = observed["status"] == "ok" and bool(observed["answer"])
        supplied = {page["page_id"] for page in observed["evidence"]}
        cited = {citation["page_id"] for citation in observed["citations"]} if answered else set()
        if (set(review["available_evidence_ids"]) != supplied or
                any(set(claim.get("cited_evidence_ids", [])) - cited for claim in review["claims"]) or
                (review["answer_status"] == "answered") != answered):
            raise ValueError("Review labels do not match the captured response and evidence")
        scored.append(score_record(review | observed_usage(observed) |
                                   {"response_latency_ms": observed["latency_ms"]}, rows[key]))
    claims = sum(record["factual_claim_count"] for record in scored)
    unsupported = sum(record["unsupported_claim_count"] for record in scored)
    return {"quality": summarize(scored), "scored_queries": sorted(outcomes),
            "unsupported_or_contradicted_claims": {"count": unsupported, "assessed": claims,
                                                    "rate": unsupported / claims if claims else None},
            "unscored_statuses": {row["query_id"]: row["status"] for row in capture["cases"] if row["query_id"] not in outcomes}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dataset", "map", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--allow-provider", action="store_true")
    parser.add_argument("--extended", action="store_true", help="Run the Milestone 8 case manifest including the image probe")
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--reviews", type=Path)
    args = parser.parse_args()
    try:
        dataset, output = map(private_path, (args.dataset, args.output))
        if output.exists():
            raise FileExistsError(output)
        if bool(args.capture) != bool(args.reviews) or (args.capture and args.allow_provider):
            raise ValueError("Score with --capture and --reviews together")
        manifest, rows = verified_rows(dataset)
        verify_staged_map(args.map)
        case_manifest = EXTENDED_CASES if args.extended else CASES
        diagram = force_diagram() if args.extended else None
        config = {"dataset_sha256": sha256_file(dataset), "map_sha256": sha256_file(args.map),
                  "case_manifest": case_manifest, "retriever": "evaluation_scope_bm25", "history": []}
        if diagram:
            config["diagram_sha256"] = sha256(diagram).hexdigest()
        if manifest["staged_map_sha256"] != config["map_sha256"]:
            raise ValueError("Tutor case sources require the fingerprinted map")
        dev = evaluation_rows(rows)
        selected = {row["query_id"]: row for row in dev if row["query_id"] in case_manifest}
        if args.extended:
            diazonium = next(row for row in dev if row["query_id"] == "M5-diazonium-1")
            selected["M8-diazonium-reaction"] = {
                "query": "Which reagents and temperature range convert aniline to benzenediazonium chloride?",
                "subject": "Chemistry", "grade": 12, "chapter_id": "12-chemistry-9",
                "answerability": "answerable",
                "judgments": [{"page_id": entry["page_id"], "label": "direct"}
                              for entry in diazonium["verified_judgments"] if entry["printed_page"] == 274],
            }
            config["reaction_question"] = selected["M8-diazonium-reaction"]["query"]
        if set(selected) != set(case_manifest):
            raise ValueError("The declared tutor case list must be present in the development release")
        if args.capture:
            capture_file = private_path(args.capture)
            reviews_file = private_path(args.reviews)
            capture = read(capture_file)
            if any(capture["config"].get(key) != value for key, value in config.items()):
                raise ValueError("The tutor capture does not match the declared case list and sources")
            write(output, score_reviews(capture, load_jsonl(reviews_file), selected) | {
                "capture_sha256": sha256_file(capture_file), "reviews_sha256": sha256_file(reviews_file),
                "review_method": "independent_human",
            })
            return
        provider = provider_from_environment() if args.allow_provider else None
        if args.allow_provider and provider is None:
            raise ValueError("The authorized live run needs a configured text provider")
        config.update({"pipeline_sha256": sha256_file(Path(inspect.getfile(RAGPipeline))),
                       "context_builder_sha256": sha256_file(Path(inspect.getfile(ContextBuilder))),
                       "generator_sha256": sha256_file(Path(inspect.getfile(provider_from_environment))),
                       "benchmark_sha256": sha256_file(Path(__file__)),
                       "provider_class": type(provider).__name__ if provider else None,
                       "model": provider.text_model if provider else None})
        retriever = OfflineRetriever(args.map, {row["chapter_id"] for row in dev})
        with patch("rag.pipeline.provider_from_environment", return_value=None):
            pipeline = RAGPipeline(retriever=retriever, generator=provider)
        cases = []
        for query, category in case_manifest.items():
            row = selected[query]
            retriever.last_page_ids = []
            if category == "image_force_diagram":
                outcome, elapsed = measured(lambda: pipeline.ask_image(diagram, "image/png", row["subject"], row["grade"],
                    question="The arrows are forces on the same sliding block. What happens to its velocity?"))
            else:
                outcome, elapsed = measured(lambda: pipeline.ask_text(row["query"], row["subject"], row["grade"]))
            by_page = {item["page_id"]: item["label"] for item in row["judgments"]}
            retrieved = {page["page_id"] for page in outcome["evidence"]}
            cases.append(outcome | {
                "query_id": query, "category": category, "latency_ms": elapsed,
                "answerability": row["answerability"], "raw_ranked_page_ids": retriever.last_page_ids,
                "tokens": observed_usage(outcome),
                "retrieval_annotation_method": METHOD,
                "known_answer_evidence": sorted(page for page in retrieved if by_page.get(page) in ("direct", "partial")),
                "known_abstention_evidence": sorted(page for page in retrieved if by_page.get(page) == "abstention_support"),
            })
        write(output, {"config": config, "mode": "live" if provider else "offline",
                       "generation_quality": None, "latency": describe_latency([row["latency_ms"] for row in cases[1:]]),
                       "cases": cases, "verifier_fixtures": verifier_contracts()})
        print(output)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
