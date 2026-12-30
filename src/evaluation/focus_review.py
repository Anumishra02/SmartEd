"""Prepare a focused review packet from a fingerprinted provisional split."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from shutil import copyfile

from corpus.audit import CORPUS, read_json, review_catalog, verify_staged_map
from .contracts import load_jsonl, sha256_file
from .pcm_bench import private_path, validate_benchmark, write_jsonl


def select_validation(plan, rows):
    queue = plan["splits"]["validation"]["review_queue"]
    by_id = {row["query_id"]: row for row in rows}
    ids = [item["query_id"] for item in queue]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Expected a nonempty, unique validation queue")
    partitions = [{chapter["chapter_id"] for chapter in plan["splits"][split]["chapters"]}
                  for split in ("train", "validation", "independent_test_reserve")]
    if any(partitions[i] & partitions[j] for i in range(3) for j in range(i + 1, 3)):
        raise ValueError("Chapter assignments overlap")
    selected = []
    for item in queue:
        row = by_id[item["query_id"]]
        if (row["chapter_id"] != item["chapter_id"] or row["chapter_id"] not in partitions[1]
                or row["grade"] != 12 or row["subject"] != "Chemistry"
                or row["split"] != "validation" or row["adjudication_state"] != "draft"):
            raise ValueError("Validation queue contains a draft with incompatible scope or provenance")
        selected.append(row)
    return selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("plan", "packet", "map", "output-dir"):
        parser.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    try:
        plan_path, packet, output = map(private_path, (args.plan, args.packet, args.output_dir))
        plan = read_json(plan_path)
        verify_staged_map(args.map)
        if (plan["packet_sha256"] != sha256_file(packet)
                or plan["staged_map_sha256"] != sha256_file(args.map)):
            raise ValueError("The provisional plan fingerprints differ from the packet or staged map")
        rows = select_validation(plan, load_jsonl(packet))
        snapshot = f"sha256:{sha256_file(CORPUS)}"
        validate_benchmark(rows, review_catalog(args.map), snapshot, reviewed=False)
        images = {}
        for row in rows:
            if row.get("image_path"):
                relative = Path(row["image_path"])
                image = (packet.parent / relative).resolve()
                if not image.is_relative_to(packet.parent) or image.suffix.lower() != ".png" or not image.is_file():
                    raise ValueError("A draft diagram is unavailable")
                images[relative] = image
        output.mkdir(parents=True, exist_ok=False)
        for relative, image in images.items():
            destination = output / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            copyfile(image, destination)
        focus = output / "review-packet.jsonl"
        write_jsonl(focus, rows)
        receipt = {"status": "draft_review_queue", "rows": len(rows), "packet_sha256": sha256_file(focus),
                   "plan_sha256": sha256_file(plan_path), "source_packet_sha256": sha256_file(packet),
                   "map_sha256": sha256_file(args.map), "corpus_snapshot": snapshot}
        (output / "queue-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        print(f"{len(rows)} draft questions prepared in {focus}")
    except (ValueError, OSError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
