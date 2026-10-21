"""Baseline-vs-candidate experiment runner for the Improvement Lab.

This is the smallest thing that makes a controlled comparison honest: it runs
the **same** frozen dataset, rubric, evaluator and gate over both arms, changing
**only** the candidate provider, then records the pre-registered hypothesis and
criteria next to the two artifacts and a machine-checkable verdict.

It cannot promote a candidate, write production state, call a model, or touch
the network. Its verdict is advisory evidence for a human, never an action.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from app.improvement.artifacts import EvaluationArtifact
from app.improvement.candidates import (
    get_provider,
    prioritization_fingerprint,
)
from app.improvement.dataset import Dataset
from app.improvement.evaluator import evaluate_dataset
from app.improvement.manifest import build_experiment_manifest, write_manifest

#: The one metric a verdict is read from; everything else is diagnostic.
PRIMARY_METRIC = "selection_agreement_rate"
#: Reported alongside the primary metric; never summed with it.
SECONDARY_METRICS = (
    "publish_decision_agreement_rate",
    "verification_pass_rate",
    "forbidden_inference_rate",
    "unsupported_reference_rate",
    "citation_resolution_rate",
    "insufficient_evidence_handling_rate",
    "malformed_handling_rate",
)

VERDICT_PASS = "PASS"
VERDICT_NO_IMPROVEMENT = "NO_IMPROVEMENT"
VERDICT_FAIL = "FAIL"


@dataclass(frozen=True)
class ExperimentComparison:
    """The outcome of one baseline-vs-candidate comparison."""

    baseline: EvaluationArtifact
    candidate: EvaluationArtifact
    manifest: dict
    verdict: str
    reordered_cases: tuple[str, ...]
    selection_changes: tuple[str, ...]


def _value(artifact: EvaluationArtifact, name: str) -> float | None:
    metric = artifact.metric(name)
    return None if metric is None else metric.value


def run_experiment(dataset: Dataset, *,
                   provider_name: str,
                   hypothesis: str,
                   accept_criteria: tuple[str, ...] = (),
                   reject_criteria: tuple[str, ...] = (),
                   split: str | None = None,
                   generated_at: str | None = None,
                   ) -> ExperimentComparison:
    """Evaluate baseline and candidate over one identical dataset/split.

    Fails closed on any fairness violation: the two arms must see the same
    dataset hash, rubric and case set, and the candidate designation must
    actually use the named provider.
    """
    provider = get_provider(provider_name)

    baseline = evaluate_dataset(
        dataset, designation="baseline", split=split,
        generated_at=generated_at,
    )
    candidate = evaluate_dataset(
        dataset, designation="candidate", split=split, provider=provider,
        policy_version=getattr(provider, "version", None),
        generated_at=generated_at,
    )

    _assert_fair(baseline, candidate)

    reordered = _reordered_cases(dataset, provider, split)
    changes = _selection_changes(baseline, candidate)
    verdict = _verdict(baseline, candidate)

    manifest = build_experiment_manifest(
        baseline, candidate,
        hypothesis=hypothesis,
        accept_criteria=accept_criteria,
        reject_criteria=reject_criteria,
        split=split,
    )
    manifest["candidate_provider"] = {
        "name": provider.name,
        "version": getattr(provider, "version", None),
        "fingerprint_sha256": prioritization_fingerprint(),
        "primary_metric": PRIMARY_METRIC,
        "secondary_metrics": list(SECONDARY_METRICS),
        "verdict": verdict,
        "reordered_case_count": len(reordered),
        "selection_change_count": len(changes),
    }

    return ExperimentComparison(
        baseline=baseline, candidate=candidate, manifest=manifest,
        verdict=verdict, reordered_cases=reordered, selection_changes=changes,
    )


def _assert_fair(baseline: EvaluationArtifact,
                 candidate: EvaluationArtifact) -> None:
    if baseline.dataset_hash != candidate.dataset_hash:
        raise ValueError("unfair comparison: datasets differ")
    if baseline.rubric_version != candidate.rubric_version:
        raise ValueError("unfair comparison: rubric versions differ")
    if baseline.evaluator_version != candidate.evaluator_version:
        raise ValueError("unfair comparison: evaluator versions differ")
    if baseline.designation == candidate.designation:
        raise ValueError("unfair comparison: designations collide")
    base_ids = {case.case_id for case in baseline.cases}
    cand_ids = {case.case_id for case in candidate.cases}
    if base_ids != cand_ids:
        raise ValueError("unfair comparison: case sets differ")


def _reordered_cases(dataset: Dataset, provider, split: str | None
                     ) -> tuple[str, ...]:
    cases = dataset.cases if split is None else dataset.split(split)
    reordered = []
    for case in cases:
        fixture_order = tuple(c.candidate_id for c in case.candidates)
        offered_order = tuple(
            c.candidate_id for c in provider.candidates_for(case))
        if fixture_order != offered_order:
            reordered.append(case.case_id)
    return tuple(sorted(reordered))


def _selection_changes(baseline: EvaluationArtifact,
                       candidate: EvaluationArtifact) -> tuple[str, ...]:
    base = {c.case_id: c.selected_candidate_id for c in baseline.cases}
    changed = [
        c.case_id for c in candidate.cases
        if base.get(c.case_id) != c.selected_candidate_id
    ]
    return tuple(sorted(changed))


def _verdict(baseline: EvaluationArtifact,
             candidate: EvaluationArtifact) -> str:
    if not candidate.baseline_quality_gate_passed:
        return VERDICT_FAIL
    base_primary = _value(baseline, PRIMARY_METRIC)
    cand_primary = _value(candidate, PRIMARY_METRIC)
    base_publish = _value(baseline, "publish_decision_agreement_rate")
    cand_publish = _value(candidate, "publish_decision_agreement_rate")
    if _regressed(cand_primary, base_primary):
        return VERDICT_FAIL
    if _regressed(cand_publish, base_publish):
        return VERDICT_FAIL
    if cand_primary is not None and base_primary is not None \
            and cand_primary > base_primary:
        return VERDICT_PASS
    return VERDICT_NO_IMPROVEMENT


def _regressed(candidate: float | None, baseline: float | None) -> bool:
    return (candidate is not None and baseline is not None
            and candidate < baseline)


def write_experiment(out_dir: Path | str,
                     comparison: ExperimentComparison) -> dict[str, Path]:
    """Write both artifacts, both case logs and the comparison manifest."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}
    for name, artifact in (("baseline", comparison.baseline),
                           ("candidate", comparison.candidate)):
        artifact_path = out / f"{name}.artifact.json"
        artifact_path.write_text(artifact.to_json(), encoding="utf-8")
        case_log = out / f"{name}.cases.jsonl"
        with open(case_log, "w", encoding="utf-8") as fh:
            for case in artifact.cases:
                fh.write(json.dumps(case.as_dict(), sort_keys=True))
                fh.write("\n")
        written[f"{name}_artifact"] = artifact_path
        written[f"{name}_cases"] = case_log
    manifest_path = write_manifest(
        out / "comparison.manifest.json", comparison.manifest)
    written["manifest"] = manifest_path
    return written
