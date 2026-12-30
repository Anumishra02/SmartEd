"""Apply a third review to an immutable PCM-Bench annotation bundle."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from shutil import copyfile

from pydantic import BaseModel, Field

from corpus.audit import CORPUS, read_json, review_catalog, verify_staged_map
from .contracts import load_jsonl, sha256_file
from .pcm_bench import private_path, validate_benchmark, write_jsonl
from .review_lab import FINISHED, Judgment, REVIEWER, versioned_row


class Resolution(BaseModel):
    disposition: str = Field(pattern=r"^(accept|reject|defer)$")
    rationale: str = Field(min_length=1, max_length=12000)
    answerability: str = Field(default="answerable", pattern=r"^(answerable|unanswerable|out_of_scope)$")
    expected_answer: str = Field(default="", max_length=12000)
    judgments: list[Judgment] = Field(default_factory=list, max_length=200)


def resolve_rows(packet, ledger, edits, agreed, adjudicator, annotation_hash):
    outstanding = {row["query_id"]: row for row in ledger if row["status"] in {"disagreement", "unaccepted"}}
    if set(outstanding) != {row["query_id"] for row in edits} or len(outstanding) != len(edits):
        raise ValueError("The resolution file must retain every queued query ID exactly once")
    rows = list(agreed)
    dispositions = []
    for edit in edits:
        key = edit["query_id"]
        source = outstanding[key]
        independent = source["independent_reviews"]
        people = [entry["reviewer"] for entry in independent]
        if len(people) != 2 or len(set(people)) != 2 or adjudicator in people:
            raise ValueError("Adjudication requires a third, distinct reviewer")
        resolution = Resolution.model_validate(edit["resolution"]) if edit.get("resolution") is not None else None
        if not resolution:
            dispositions.append({"query_id": key, "resolution": None})
            continue
        if not resolution.rationale.strip():
            raise ValueError(f"{key} requires an adjudication rationale")
        result = resolution.model_dump()
        dispositions.append({"query_id": key, "resolution": result})
        if resolution.disposition != "accept":
            continue
        if not {"answerability", "expected_answer", "judgments"} <= resolution.model_fields_set:
            raise ValueError(f"{key} needs an explicit final answerability, answer and page judgments")
        if any(item.hard_negative and item.label != "irrelevant" for item in resolution.judgments):
            raise ValueError(f"{key} hard negatives must first be judged irrelevant")
        row = versioned_row(packet[key], result, [*people, adjudicator])
        row["adjudication_state"] = "adjudicated"
        for judgment in row["judgments"]:
            page_id, label = judgment["page_id"], judgment["label"]
            needs_negative = page_id in row["hard_negative_page_ids"]
            supporters = []
            for entry in independent:
                review = entry["review"]
                if review["decision"] in FINISHED and any(
                    item["page_id"] == page_id and item["label"] == label
                    and (not needs_negative or item["hard_negative"])
                    for item in review["judgments"]
                ):
                    supporters.append(entry["reviewer"])
            judgment["reviewers"] = [*supporters, adjudicator]
        row["adjudication"] = {"reviewer": adjudicator, "rationale": resolution.rationale.strip()}
        row["independent_reviews_sha256"] = annotation_hash
        rows.append(row)
    return rows, dispositions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("bundle", "packet", "map", "resolutions", "output-dir"):
        parser.add_argument("--" + arg, type=Path, required=True)
    parser.add_argument("--adjudicator", required=True)
    args = parser.parse_args()
    try:
        bundle, packet, edits, output = map(private_path, (
            args.bundle, args.packet, args.resolutions, args.output_dir))
        adjudicator = args.adjudicator.strip().casefold()
        if not REVIEWER.fullmatch(adjudicator):
            raise ValueError("Enter a valid adjudicator ID")
        manifest = read_json(bundle / "manifest.json")
        verify_staged_map(args.map)
        snapshot = f"sha256:{sha256_file(CORPUS)}"
        reviewers = manifest["reviewers"]
        if (len(set(reviewers)) != 2 or adjudicator in reviewers
                or manifest["source_packet_sha256"] != sha256_file(packet)
                or manifest["corpus_snapshot"] != snapshot
                or manifest["page_map_sha256"] != sha256_file(args.map)):
            raise ValueError("Independent review bundle, packet, map and adjudicator must agree")
        annotation = bundle / "independent-reviews.jsonl"
        annotation_hash = sha256_file(annotation)
        if annotation_hash != manifest["independent_reviews"]["sha256"]:
            raise ValueError("Independent review bundle hash does not match")
        agreed = []
        if "validation" in manifest["splits"]:
            agreed_file = bundle / "validation.jsonl"
            if manifest["splits"]["validation"]["sha256"] != sha256_file(agreed_file):
                raise ValueError("Agreed validation labels differ from their manifest")
            agreed = load_jsonl(agreed_file)
        inputs = {row["query_id"]: row for row in load_jsonl(packet)}
        ledger = load_jsonl(annotation)
        if (len(ledger) != manifest["independent_reviews"]["rows"]
                or set(inputs) != {row["query_id"] for row in ledger}
                or any([entry["reviewer"] for entry in row["independent_reviews"]] != reviewers for row in ledger)):
            raise ValueError("Independent review bundle has missing or unexpected entries")
        rows, decisions = resolve_rows(inputs, ledger, load_jsonl(edits), agreed, adjudicator, annotation_hash)
        if rows:
            validate_benchmark(rows, review_catalog(args.map), snapshot, reviewed=True)
        output.mkdir(parents=True, exist_ok=False)
        copyfile(annotation, output / annotation.name)
        write_jsonl(output / "adjudicated-decisions.jsonl", decisions)
        for row in rows:
            original = inputs[row["query_id"]].get("image_path")
            if original:
                image = private_path(packet.parent / original)
                if not image.is_relative_to(packet.parent) or image.suffix.lower() != ".png":
                    raise ValueError("Invalid packet image reference")
                digest = sha256_file(image)
                relative = Path("diagrams") / f"{digest[:16]}.png"
                (output / relative).parent.mkdir(exist_ok=True)
                copyfile(image, output / relative)
                row.update(image_path=relative.as_posix(), image_sha256=digest)
        validation = output / "validation.jsonl"
        if rows:
            write_jsonl(validation, rows)
        released = manifest | {
            "version": output.name, "adjudicator": adjudicator, "source_bundle_sha256": sha256_file(bundle / "manifest.json"),
            "adjudicated_decisions": {"rows": len(decisions), "sha256": sha256_file(output / "adjudicated-decisions.jsonl")},
            "splits": {"validation": {"rows": len(rows), "sha256": sha256_file(validation)}} if rows else {},
        }
        (output / "manifest.json").write_text(json.dumps(released, indent=2) + "\n", encoding="utf-8")
        print(f"Archived {len(decisions)} decisions and exported {len(rows)} validation rows under {output}")
    except (ValueError, OSError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
