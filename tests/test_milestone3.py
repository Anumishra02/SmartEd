"""Public-safe tests for local review, scientific checks and evaluation gates."""
import csv
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from evaluation import review_lab
from evaluation.adjudicate_reviews import resolve_rows
from evaluation.chemistry_comparison import failures
from evaluation.rerank_profile import pareto, uncertainty
from evaluation.scientific_verify import verify_claims, verify_math, verify_quantity
from evaluation.train_retriever import check_readiness
from extraction.merge_adjudications import merge

PAGE = "a" * 64


def test_scientific_checker_preserves_signs_and_exponents_and_never_executes_code():
    pytest.importorskip("sympy")
    assert verify_math("-x = -2", "x=2")["status"] == "verified"
    assert verify_math("-x = 2", "x=2")["status"] == "mismatch"
    assert verify_math("−x^2", "x^2")["status"] == "mismatch"
    assert verify_math("x^2", "x^3")["status"] == "mismatch"
    assert verify_math("x/x", "1")["status"] == "inconclusive"
    assert verify_math("().__class__", "1")["status"] == "inconclusive"
    assert verify_math("((((99999^8)^8)^8)^8)", "0")["status"] == "inconclusive"


def test_quantity_units_conversion_dimensions_and_sign():
    assert verify_quantity(100, 1, actual_unit="cm", expected_unit="m")["status"] == "verified"
    assert verify_quantity(10, 10, actual_unit="N", expected_unit="kg*m/s^2")["status"] == "verified"
    assert verify_quantity(-10, 10, actual_unit="N", expected_unit="N")["status"] == "mismatch"
    assert verify_quantity(10, 10, actual_unit="N", expected_unit="J")["reason"] == "dimensions"
    assert verify_quantity(10, 10, actual_unit="arbitrary")["status"] == "inconclusive"
    assert verify_quantity(True, 1)["status"] == "inconclusive"
    assert verify_quantity(1, 1, rtol=True)["status"] == "inconclusive"


def test_claim_evidence_requires_available_human_reviewed_context():
    row = {"query_id": "fixture", "answerability": "answerable", "answer_status": "answered", "claims": [{
        "claim_id": "c1", "is_factual": True, "essential": True, "support_status": "supported",
        "gold_evidence_ids": ["p1"], "cited_evidence_ids": ["p1"],
    }]}
    assert verify_claims(row, {"p1"}, origin="human_review")["evidence_status"].startswith("sufficient")
    assert verify_claims(row, {"p1"}, origin="model_assisted")["evidence_status"] == "abstain"
    assert verify_claims(row, {"p2"}, origin="human_review")["citation_links_outside_context"] == 1
    for inconsistent in (row | {"answer_status": "abstained"}, row | {"answerability": "unanswerable"}):
        assert verify_claims(inconsistent, {"p1"}, origin="human_review")["evidence_status"] == "abstain"


def test_review_http_boundary_rejects_foreign_hosts_origins_and_unmarked_writes():
    client = TestClient(review_lab.create_review_app(SimpleNamespace()), base_url="http://127.0.0.1:8771")
    assert client.get("/").status_code == 200
    assert client.get("/", headers={"host": "example.test"}).status_code == 403
    assert client.get("/", headers={"origin": "https://example.test"}).status_code == 403
    assert client.post("/api/export", json={}).status_code == 403
    assert client.get("/ui/../review_lab.py").status_code == 404
    assert client.get("/").headers["cache-control"] == "no-store"


@pytest.fixture
def review_workspace(tmp_path, monkeypatch):
    workspace = review_lab.Workspace.__new__(review_lab.Workspace)
    workspace.root = tmp_path
    workspace.database = tmp_path / "reviews.db"
    workspace.snapshot = "sha256:fixture"
    workspace.packet_hash = "packet-fingerprint"
    workspace.packet = tmp_path / "drafts.jsonl"
    workspace.page_map = tmp_path / "map.json"
    workspace.page_map.write_text("{}", encoding="utf-8")
    workspace.rows = {"q": {
        "query_id": "q", "query": "What is pressure?", "grade": 12, "subject": "Chemistry",
        "chapter_id": "12-chemistry-1", "chapter_group": "pressure", "question_family": "pressure",
        "split": "validation", "reasoning_type": "conceptual", "difficulty": "easy",
        "corpus_snapshot": workspace.snapshot, "adjudication_state": "draft",
    }}
    scope = {"grade": 12, "subject": "Chemistry"}
    workspace.pages = {PAGE: scope}
    workspace.catalog = SimpleNamespace(
        text={PAGE}, chapters={"12-chemistry-1": scope | {"id": "12-chemistry-1"}},
        pages={PAGE: {"chapter_id": "12-chemistry-1"}},
    )
    workspace.ensure_schema()
    monkeypatch.setattr(review_lab, "ROOT", tmp_path)
    return workspace


def test_autosave_conflict_and_independent_export_preserve_labels(review_workspace):
    client = TestClient(review_lab.create_review_app(review_workspace), base_url="http://127.0.0.1:8771")
    headers = {"X-SmartEd-Review": "1"}
    draft = {"revision": 0, "decision": "draft", "expected_answer": "Force per area",
             "answerability": "answerable", "judgments": []}
    alice = "/api/review/q?reviewer=alice"
    assert client.put(alice, headers=headers, json=draft).json()["revision"] == 1
    assert client.put(alice, headers=headers, json=draft).status_code == 409
    assert client.put(alice, headers=headers, json=draft | {"revision": 1, "decision": "approve"}).status_code == 422
    approved = draft | {"decision": "approve", "judgments": [
        {"page_id": PAGE, "label": "direct", "locator": "Definition paragraph"}
    ]}
    assert client.put(alice, headers=headers, json=approved | {"revision": 1}).status_code == 200
    request = {"version": "double-v1", "reviewers": ["alice", "bob"]}
    incomplete = client.post("/api/export", headers=headers, json=request | {"version": "incomplete"})
    assert incomplete.status_code == 200
    assert incomplete.json()["splits"] == {}
    assert client.put("/api/review/q?reviewer=bob", headers=headers, json=approved).status_code == 200
    result = client.post("/api/export", headers=headers, json=request)
    assert result.status_code == 200
    row = json.loads((review_workspace.root / result.json()["local_path"]).read_text(encoding="utf-8"))
    assert row["adjudication_state"] == "double_review"
    assert row["judgments"][0]["reviewers"] == ["alice", "bob"]
    assert client.post("/api/export", headers=headers, json=request).status_code == 409


def test_disagreement_is_exported_and_adjudicated_without_overwriting_reviewers(review_workspace):
    client = TestClient(review_lab.create_review_app(review_workspace), base_url="http://127.0.0.1:8771")
    headers = {"X-SmartEd-Review": "1"}
    positive = {"page_id": PAGE, "label": "direct", "locator": "Definition paragraph"}
    negative = {"page_id": PAGE, "label": "irrelevant", "hard_negative": True}
    alice = {"revision": 0, "decision": "approve", "expected_answer": "Force per area",
             "answerability": "answerable", "notes": "Definition is present.", "judgments": [positive]}
    bob = alice | {"expected_answer": "Source does not answer", "answerability": "unanswerable",
                   "notes": "Term looks incidental.", "judgments": [negative]}
    for user, review in (("alice", alice), ("bob", bob)):
        assert client.put("/api/review/q?reviewer=" + user, headers=headers, json=review).status_code == 200
    result = client.post("/api/export", headers=headers, json={"version": "conflict", "reviewers": ["alice", "bob"]})
    assert result.status_code == 200
    manifest = result.json()
    assert manifest["splits"] == {} and manifest["adjudication_queue_rows"] == 1
    assert manifest["agreement"]["page_label_agreement"] == 0
    path = review_workspace.root / manifest["local_path"]
    original = path.read_bytes()
    ledger = [json.loads(original)]
    assert ledger[0]["independent_reviews"][1]["review"]["notes"] == bob["notes"]
    assert ledger[0]["independent_reviews"][1]["review"]["judgments"][0]["hard_negative"]
    edits = [{"query_id": "q", "resolution": {"disposition": "accept", "rationale": "The paragraph defines pressure.",
                                             "answerability": "answerable", "expected_answer": "Force per area",
                                             "judgments": [positive]}}]
    with pytest.raises(ValueError, match="third"):
        resolve_rows(review_workspace.rows, ledger, edits, [], "alice", "hash")
    rows, _ = resolve_rows(review_workspace.rows, ledger, edits, [], "carol", "hash")
    assert rows[0]["adjudication_state"] == "adjudicated"
    assert rows[0]["judgments"][0]["reviewers"] == ["alice", "carol"]
    assert path.read_bytes() == original


def test_abstention_support_round_trips_without_becoming_gold_answer_or_hard_negative(review_workspace):
    from evaluation.metrics import evaluate_ranking

    client = TestClient(review_lab.create_review_app(review_workspace), base_url="http://127.0.0.1:8771")
    headers = {"X-SmartEd-Review": "1"}
    review = {"revision": 0, "decision": "approve", "expected_answer": "Rate constant missing.",
              "answerability": "unanswerable", "judgments": [
                  {"page_id": PAGE, "label": "abstention_support", "locator": "Half-life equation"},
              ]}
    path = "/api/review/q?reviewer=alice"
    assert client.put(path, headers=headers, json=review | {"answerability": "answerable"}).status_code == 422
    wrong_negative = review | {"judgments": [review["judgments"][0] | {"hard_negative": True}]}
    assert client.put(path, headers=headers, json=wrong_negative).status_code == 422
    assert client.put(path, headers=headers, json=review).status_code == 200
    response = client.post("/api/export", headers=headers, json={"version": "abstention", "reviewers": ["alice"]})
    row = json.loads((review_workspace.root / response.json()["local_path"]).read_text(encoding="utf-8"))
    assert row["evidence"] == [] and row["hard_negative_page_ids"] == []
    assert row["abstention_evidence"] == [{"page_id": PAGE, "locator": "Half-life equation"}]
    scores = evaluate_ranking([PAGE], row["judgments"], (5,))
    assert scores["metrics"]["recall_at_5"] is None
    assert scores["metrics"]["abstention_support_recall_at_5"] == 1


def test_ai_assisted_archive_retains_revisions_and_blocks_independent_export(review_workspace):
    client = TestClient(review_lab.create_review_app(review_workspace), base_url="http://127.0.0.1:8771")
    headers = {"X-SmartEd-Review": "1"}
    review = {"revision": 0, "decision": "approve", "expected_answer": "Missing data.",
              "answerability": "unanswerable", "judgments": []}
    path = "/api/review/q?reviewer=alice"
    assert client.put(path, headers=headers, json=review).status_code == 200
    assert client.put(path, headers=headers, json=review | {"revision": 1, "notes": "Updated"}).status_code == 200
    manifest = review_workspace.archive_assisted("alice", "raw-assisted")
    data = json.loads(manifest.read_text())
    assert data["review_method"] == "ai_assisted" and data["splits"] == {}
    assert data["files"]["available-revisions.jsonl"]["rows"] == 2
    assert client.post("/api/export", headers=headers, json={
        "version": "invalid-gold", "reviewers": ["alice", "bob"],
    }).status_code == 422


def test_formula_review_import_keeps_error_type_separate_from_decision(tmp_path):
    columns = ("reader", "page_id", "gold_equation_id", "gold_latex", "adjudication_status", "error_type")
    template, filled, output = [tmp_path / f"{name}.csv" for name in ("template", "filled", "output")]
    for path, row in ((template, ("ocr", "p", "g", "-x", "", "")),
                      (filled, ("ocr", "p", "g", "-x", "wrong", "symbol"))):
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(columns)
            writer.writerow(row)
    task = {"name": "human", "template": template, "filled": filled, "output": output,
            "key": columns[:3], "editable": columns[-2:], "allowed": {"correct", "wrong", "not_found"},
            "numeric_format_only": set()}
    merge(task)
    with output.open(encoding="utf-8") as stream:
        exported = next(csv.DictReader(stream))
    assert exported["gold_latex"] == "-x" and exported["error_type"] == "symbol"


def test_adaptive_signals_and_pareto_do_not_treat_scores_as_probabilities():
    confident = uncertainty(["a", "b", "c", "d", "e"], ["a", "b", "c", "d", "e"], "find the main feature")
    uncertain = uncertainty(["a"], ["z"], "calculate x^2")
    assert uncertain["score"] > confident["score"]
    assert pareto([
        {"name": "fast", "p50_ms": 20, "ndcg_at_5": .6},
        {"name": "balanced", "p50_ms": 40, "ndcg_at_5": .8},
        {"name": "dominated", "p50_ms": 50, "ndcg_at_5": .7},
    ]) == ["fast", "balanced"]


def test_corpus_comparison_keeps_unsupported_pages_in_the_gold_set():
    rows = [{"judgments": [{"page_id": PAGE, "label": "direct"}]}]
    before = [{"returned_count": 1, "ranked_page_ids": ["another"]}]
    after = [{"returned_count": 1, "ranked_page_ids": [PAGE]}]
    assert failures(rows, before, {"another"}) == {"all_gold_outside_corpus_map": 1}
    assert failures(rows, after, {PAGE}) == {"all_gold_retrieved": 1}


def test_training_readiness_requires_frozen_receipt_and_independent_judgments():
    manifest = {"splits": {"test": {"rows": 1, "sha256": "b" * 64}}}
    row = {"query": "fixture", "adjudication_state": "single_review", "hard_negative_page_ids": ["n"],
           "judgments": [{"page_id": "p", "label": "direct", "reviewers": ["alice"]},
                         {"page_id": "n", "label": "irrelevant", "reviewers": ["alice"]}]}
    with pytest.raises(ValueError, match="frozen test"):
        check_readiness({"train": [row]}, {})
    with pytest.raises(ValueError, match="two reviewers"):
        check_readiness({"train": [row]}, manifest)
    row["adjudication_state"] = "double_review"
    for judgment in row["judgments"]:
        judgment["reviewers"].append("bob")
    check_readiness({"train": [row], "validation": [row]}, manifest)
