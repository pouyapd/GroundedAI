"""Planted bugs, shrinking and the HTTP protocol."""

from __future__ import annotations

import threading
from collections.abc import Iterator

import pytest

from docstress.case import make_case, replay
from docstress.edits import ORIGINAL, generate_variants, prepare
from docstress.model import builtin_suite
from docstress.runner import TargetSpec, run_prepared, run_suite
from docstress.serve import make_server
from docstress.shrink import shrink
from docstress.validate import validate

SUITE = builtin_suite("arden_hx200")


def test_every_planted_bug_is_found_at_its_stage_and_nothing_else() -> None:
    checks = validate(SUITE)
    assert {c.target for c in checks} == {
        "planted-extraction",
        "planted-retrieval",
        "planted-stale",
        "planted-citation",
    }
    for check in checks:
        assert check.ok, check.to_dict()
        assert check.detected == check.predicted > 0


def test_shrinking_keeps_the_failure_and_removes_the_rest() -> None:
    variant = next(
        v
        for v in generate_variants(SUITE)
        if v.id == "boundary_shift/clearance/page_split_before_value"
    )
    prepared = prepare(SUITE, variant)
    spec = TargetSpec("naive")
    (result,) = [
        r for r in run_prepared(prepared, spec.build, "naive") if r.question.id == "q_clearance"
    ]
    assert result.diagnosis.failed_stage == "citation"
    documents = {d.filename: d.sha256 for d in prepared.rendered.documents}
    case = make_case(SUITE, spec, {}, result, documents)
    shrunk = shrink(case)
    assert shrunk.blocks_after < shrunk.blocks_before
    assert shrunk.documents_after == 1
    assert shrunk.case["diagnosis"]["failed_stage"] == "citation"
    assert replay(shrunk.case).reproduced


@pytest.fixture
def served_naive() -> Iterator[str]:
    server = make_server("naive", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def test_http_target_matches_the_in_process_target(served_naive: str) -> None:
    variants = [v for v in generate_variants(SUITE) if v.fact == "clearance"][:4]
    direct = run_suite(SUITE, [TargetSpec("naive")], variants)
    remote = run_suite(SUITE, [TargetSpec("http", {"url": served_naive})], variants)
    assert [r.diagnosis.to_dict() for r in direct.results] == [
        r.diagnosis.to_dict() for r in remote.results
    ]


def test_ground_truth_targets_cannot_be_served() -> None:
    with pytest.raises(ValueError, match="ground truth"):
        make_server("reference", port=0)


def test_original_variant_is_always_first() -> None:
    run = run_suite(SUITE, [TargetSpec("reference")], [])
    assert {r.variant.id for r in run.results} == {ORIGINAL.id}
