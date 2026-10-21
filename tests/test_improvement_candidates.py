"""Focused tests for candidate providers and the baseline-vs-candidate runner.

These pin the properties that make EXP-001 an honest comparison:

1.  the candidate provider is label-blind — it orders drafts from the drafts
    alone and never reads ``status`` or the reviewed expectations;
2.  it returns the *same set* of drafts, only reordered, deterministically;
3.  the provider registry is explicit and rejects unknown names;
4.  the candidate is frozen by a stable SHA-256 fingerprint;
5.  the runner compares both arms over one identical dataset/rubric/evaluator
    and fails closed on any fairness violation;
6.  on the frozen dataset the candidate matches the baseline on every metric
    (the recorded no-headroom result), with no safety regression;
7.  the CLI writes both artifacts, the case logs and the comparison manifest,
    and exits non-zero when the candidate gate fails.
"""
import json
from dataclasses import replace
from pathlib import Path

import pytest

from app.improvement.candidates import (
    PROVIDERS,
    EvidencePrioritizedProvider,
    get_provider,
    prioritization_fingerprint,
)
from app.improvement.dataset import Candidate, Case, Expected, load_dataset
from app.improvement.evaluator import evaluate_dataset
from app.improvement.experiment import (
    PRIMARY_METRIC,
    SECONDARY_METRICS,
    _assert_fair,
    run_experiment,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATASET_PATH = PROJECT_ROOT / "improvement" / "dataset" / "content_eval_v1.json"
REAL_SOURCE = "data/evidence/README.md"
REAL_SOURCE_HASH = (
    "6912568adcaabbe80a8c5d4dc2789b6ea2cfc949ea20501500ce66d716838778"
)


def _case(candidates: list[Candidate]) -> Case:
    return Case(
        case_id="c1", split="development", category="strong_narrative",
        description="a focused fixture", provenance={}, query="evidence",
        documents=(), candidates=tuple(candidates),
        expected=Expected(publish_appropriate=True),
    )


def _order(provider, case: Case) -> list[str]:
    return [c.candidate_id for c in provider.candidates_for(case)]


# 1 ------------------------------------------------------------------------
def test_provider_prefers_grounded_even_when_it_is_the_disfavoured_draft():
    case = _case([
        Candidate("ungrounded-long", "x" * 100, status="preferred"),
        Candidate("grounded-short", "y", status="unacceptable", cite=(1,)),
    ])
    # Grounding beats length; the reviewed status is never consulted.
    assert _order(EvidencePrioritizedProvider(), case) == [
        "grounded-short", "ungrounded-long"]


def test_provider_penalises_unresolved_and_foreign_citations():
    case = _case([
        Candidate("dirty", "a much longer draft", cite=(1,),
                  unresolved=("E9",)),
        Candidate("foreign", "another long draft", cite=(1,),
                  foreign_citations=({"label": "E7"},)),
        Candidate("clean", "short", cite=(1,)),
    ])
    assert _order(EvidencePrioritizedProvider(), case)[0] == "clean"


def test_provider_prefers_more_substance_then_stable_order():
    case = _case([
        Candidate("a", "short", cite=(1,)),
        Candidate("b", "a considerably longer draft here", cite=(1,)),
        Candidate("c", "short", cite=(1,)),
    ])
    assert _order(EvidencePrioritizedProvider(), case) == ["b", "a", "c"]


# 2 ------------------------------------------------------------------------
def test_provider_preserves_the_offered_set_and_is_deterministic():
    case = _case([
        Candidate("a", "zzz", cite=(1,)),
        Candidate("b", "q", status="preferred"),
        Candidate("c", "same", cite=(1,)),
    ])
    provider = EvidencePrioritizedProvider()
    first = provider.candidates_for(case)
    second = provider.candidates_for(case)
    assert isinstance(first, tuple)
    assert first == second
    assert {c.candidate_id for c in first} == {"a", "b", "c"}


def test_provider_order_is_independent_of_status_and_expectations():
    candidates = [
        Candidate("weak-signal", "z", status="preferred"),
        Candidate("strong-signal", "long grounded draft", cite=(1,),
                  status="unacceptable"),
    ]
    wanted = ["strong-signal", "weak-signal"]
    assert _order(EvidencePrioritizedProvider(), _case(candidates)) == wanted
    flipped = [replace(c, status="unlabeled") for c in candidates]
    assert _order(EvidencePrioritizedProvider(), _case(flipped)) == wanted


# 3 ------------------------------------------------------------------------
def test_registry_is_explicit_and_rejects_unknown_providers():
    assert set(PROVIDERS) == {"frozen", "evidence-prioritized"}
    assert get_provider("frozen").name == "frozen"
    assert get_provider("evidence-prioritized").name == "evidence-prioritized"
    with pytest.raises(ValueError, match="unknown candidate provider"):
        get_provider("does-not-exist")


# 4 ------------------------------------------------------------------------
def test_fingerprint_is_a_stable_sha256():
    fingerprint = prioritization_fingerprint()
    assert len(fingerprint) == 64
    assert fingerprint == prioritization_fingerprint()
    int(fingerprint, 16)  # raises unless hex


# 5 ------------------------------------------------------------------------
def test_runner_fails_closed_on_a_fairness_violation():
    dataset = load_dataset(DATASET_PATH)
    baseline = evaluate_dataset(dataset, designation="baseline")
    other = replace(baseline, dataset_hash="0" * 64)
    with pytest.raises(ValueError, match="datasets differ"):
        _assert_fair(baseline, other)
    with pytest.raises(ValueError, match="designations collide"):
        _assert_fair(baseline, baseline)


# 6 ------------------------------------------------------------------------
def test_candidate_matches_baseline_on_the_frozen_development_split():
    dataset = load_dataset(DATASET_PATH)
    comparison = run_experiment(
        dataset, provider_name="evidence-prioritized",
        hypothesis="label-blind prioritization does not regress agreement",
        split="development",
    )
    assert comparison.manifest["dataset"]["same_dataset"] is True
    assert comparison.baseline.baseline_quality_gate_passed
    assert comparison.candidate.baseline_quality_gate_passed
    assert comparison.selection_changes == ()
    for name in (PRIMARY_METRIC, *SECONDARY_METRICS):
        assert comparison.baseline.metric(name).value \
            == comparison.candidate.metric(name).value
    # The recorded EXP-001 result: no headroom, therefore no improvement.
    assert comparison.verdict == "NO_IMPROVEMENT"


# 7 ------------------------------------------------------------------------
def _write_gate_fail_dataset(tmp_path: Path) -> Path:
    path = tmp_path / "gate.json"
    path.write_text(json.dumps({
        "dataset_version": "gate-v1",
        "rubric_version": "content-rubric-v1",
        "cases": [{
            "case_id": "gate-case", "split": "development",
            "category": "unsupported_reference",
            "description": "a focused fixture",
            "provenance": {"kind": "constructed", "sources": [
                {"path": REAL_SOURCE, "sha256": REAL_SOURCE_HASH}]},
            "context": {"query": "evidence", "documents": [{
                "source": REAL_SOURCE, "category": "evidence",
                "chunk_id": "abcd0001:0",
                "content": "Evidence is what the corpus records."}]},
            "candidates": [{
                "candidate_id": "gate-case-c1",
                "content": "The takeaway matters more than the tool.",
                "status": "unacceptable"}],
            "expected": {"publish_appropriate": False,
                         "unacceptable": ["gate-case-c1"]},
        }],
    }), encoding="utf-8")
    return path


def test_cli_experiment_writes_both_arms_and_exits_zero(tmp_path):
    from app.improvement.__main__ import main

    out = tmp_path / "artifacts"
    code = main([
        "experiment", "--dataset", str(DATASET_PATH), "--split", "development",
        "--provider", "evidence-prioritized",
        "--hypothesis", "no regression", "--out", str(out), "--quiet",
    ])
    assert code == 0
    assert (out / "baseline.artifact.json").exists()
    assert (out / "candidate.artifact.json").exists()
    assert (out / "baseline.cases.jsonl").exists()
    assert (out / "candidate.cases.jsonl").exists()
    manifest = json.loads((out / "comparison.manifest.json").read_text())
    assert manifest["kind"] == "baseline_vs_candidate"
    assert manifest["candidate_provider"]["name"] == "evidence-prioritized"
    assert manifest["candidate_provider"]["verdict"] == "NO_IMPROVEMENT"


def test_cli_experiment_exits_nonzero_when_the_candidate_gate_fails(tmp_path):
    from app.improvement.__main__ import main

    dataset_path = _write_gate_fail_dataset(tmp_path)
    code = main([
        "experiment", "--dataset", str(dataset_path),
        "--provider", "evidence-prioritized",
        "--hypothesis", "gate must catch this", "--quiet",
    ])
    assert code == 2
