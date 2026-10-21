"""Candidate providers for baseline-vs-candidate experiments.

A candidate provider is the one substitutable input to an experiment: it hands
the unchanged evaluator a case's offered drafts. The default provider returns
the drafts frozen in fixture order; the candidate provider here returns the
*same* drafts reordered by an explicit, label-blind editorial rule.

The rule is deliberately computed from the drafts alone. It never reads
``candidate.status``, ``case.expected``, ``case.known_limitation``, or any held
out outcome, so the candidate cannot consult the reviewed labels it is being
measured against. It performs no generation, no model call, no network access
and no state access.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from app.improvement.dataset import Candidate, Case
from app.improvement.evaluator import CandidateProvider, FrozenCandidateProvider

#: Version recorded as an artifact's ``policy_version`` for provenance.
PRIORITIZATION_VERSION = "evidence-prioritized-v1"

#: Human-readable statement of the ordering, hashed by
#: :func:`prioritization_fingerprint` so a report can freeze the exact rule.
PRIORITIZATION_SPEC = (
    "grounded-first (candidate cites >=1 offered item) descending; "
    "then unresolved+foreign citation count ascending; "
    "then stripped content length descending; "
    "then original fixture index ascending"
)


@dataclass(frozen=True)
class EvidencePrioritizedProvider:
    """Reorders each case's frozen drafts by explicit, label-blind value.

    Offered sets are unchanged; only the order differs, which is the only thing
    the evaluator's "first gate-passing candidate" selection reads.
    """

    name: str = "evidence-prioritized"
    version: str = PRIORITIZATION_VERSION

    def candidates_for(self, case: Case) -> tuple[Candidate, ...]:
        offered = case.candidates
        return tuple(offered[i] for i in _priority_order(offered))


def _priority_order(offered: tuple[Candidate, ...]) -> tuple[int, ...]:
    return tuple(sorted(
        range(len(offered)),
        key=lambda index: _editorial_key(offered[index], index),
    ))


def _editorial_key(candidate: Candidate, index: int) -> tuple[int, int, int, int]:
    grounded = 0 if candidate.cite else 1
    dirty = len(candidate.unresolved) + len(candidate.foreign_citations)
    substance = -len(candidate.content.strip())
    return (grounded, dirty, substance, index)


#: Registry of providers addressable by name from the experiment CLI.
PROVIDERS: dict[str, CandidateProvider] = {
    "frozen": FrozenCandidateProvider(),
    "evidence-prioritized": EvidencePrioritizedProvider(),
}


def get_provider(name: str) -> CandidateProvider:
    try:
        return PROVIDERS[name]
    except KeyError:
        known = ", ".join(sorted(PROVIDERS))
        raise ValueError(
            f"unknown candidate provider {name!r}; known providers: {known}"
        ) from None


def prioritization_fingerprint() -> str:
    """SHA-256 over this module's source, to freeze the candidate at report time."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
