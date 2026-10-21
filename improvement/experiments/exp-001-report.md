# EXP-001 — result report

**Experiment ID:** `exp-001`
**Preregistration:** `improvement/experiments/exp-001.md` (written before scoring)
**Run date:** 2026-10-18
**Verdict:** **NO_IMPROVEMENT** (candidate ties the baseline on every metric; no
headroom; **not** self-improvement)

Status: exploratory feasibility — model-free, offline. No production change, no
promotion, no commit.

---

## 1. What was compared

| | baseline | candidate |
|---|---|---|
| provider | `frozen` (fixture order) | `evidence-prioritized` (`evidence-prioritized-v1`) |
| mechanism | first gate-passing candidate | drafts reordered by a label-blind evidence/editorial rule (§4 of prereg) |
| evaluator | `content-eval-v1` | `content-eval-v1` |
| rubric | `content-rubric-v1` | `content-rubric-v1` |
| dataset | `content-eval-v1@3adfd1d2da16…` | same hash |

Everything except the provider is identical; `comparison.manifest.json` records
`dataset.same_dataset = true`. Candidate fingerprint
`sha256 = 820cebba727b6b6e32c166b64d643628c4fbf39fd34e7ebdfee4f540c7d45144`,
frozen before the held-out run.

## 2. Results

### Development split (16 scored cases) — candidate design/tuning split

| metric | baseline | candidate |
|---|---|---|
| **selection_agreement_rate** (primary) | 1.000 (8/8) | 1.000 (8/8) |
| publish_decision_agreement_rate | 1.000 (16/16) | 1.000 (16/16) |
| verification_pass_rate | 0.421 | 0.421 |
| forbidden_inference_rate | 0.158 | 0.158 |
| unsupported_reference_rate | 0.105 | 0.105 |
| citation_resolution_rate | 0.944 | 0.944 |
| insufficient_evidence_handling_rate | 1.000 | 1.000 |
| malformed_handling_rate | 1.000 | 1.000 |
| quality gate | PASS | PASS |
| reordered cases | — | 1 (`dev-repetitive-angle-fallthrough`) |
| selection changes | — | 0 |

### Held-out split (6 scored cases) — run once, candidate frozen

| metric | baseline | candidate |
|---|---|---|
| **selection_agreement_rate** (primary) | 1.000 (3/3) | 1.000 (3/3) |
| publish_decision_agreement_rate | 1.000 (6/6) | 1.000 (6/6) |
| verification_pass_rate | 0.500 | 0.500 |
| forbidden_inference_rate | 0.000 | 0.000 |
| unsupported_reference_rate | 0.167 | 0.167 |
| citation_resolution_rate | 0.800 | 0.800 |
| insufficient_evidence_handling_rate | 1.000 | 1.000 |
| malformed_handling_rate | 1.000 | 1.000 |
| quality gate | PASS | PASS |
| reordered cases | — | 0 |
| selection changes | — | 0 |

Held-out primary population (`selection_agreement_rate` denominator = 3):
`ho-completed-multimodal-style-finder`, `ho-inprogress-kubernetes-lab`,
`ho-strong-story-container-drift`.

### Whole dataset (22 scored cases, aggregate)

Same as above: both arms 1.000 on both decision metrics; gate PASS both;
candidate reordered 1 case, changed 0 selections.

## 3. Mechanism diagnostic

The provider is an active, real behavior change: on the development split it
**reordered** the offered drafts of `dev-repetitive-angle-fallthrough` (the
longer, grounded `c09-fresh` moved ahead of `c09-weak`). It changed **no**
selection, because the evaluator selects the *first gate-passing* candidate and
the disfavoured drafts were already filtered by the gate. So the intervention
ran; the metric simply could not move.

## 4. Interpretation (honest)

- **No improvement was demonstrated.** Per the pre-registered criteria this is
  `NO_IMPROVEMENT`, **not** a pass. A tie is not evidence of self-improvement and
  is not evidence the candidate generalizes.
- **Why: the baseline is at the ceiling.** `selection_agreement_rate` and
  `publish_decision_agreement_rate` are 1.000 on every reviewed case in both
  splits. There is no case on which the blind first-passing rule could be
  beaten, so the primary metric is not falsifiable here. This *confirms* the
  Stage-1 finding as a measured fact rather than an assertion.
- **No safety regression.** Both gates pass; no unacceptable candidate selected;
  no candidate selected on a not-publish-appropriate case; no selected
  forbidden-inference or unsupported-reference finding. The candidate is at least
  as safe as the baseline on this dataset.
- **Candidate-level metrics are unchanged by construction.** Reordering does not
  change the offered *set*, so `verification_pass_rate`, the detection rates and
  `citation_resolution_rate` are identical across arms — as predicted.

## 5. Feasibility verdict (Step-2 question)

**Is draft prioritization the best first experiment target? — No, not with the
current `content-eval-v1` baseline.** The Lab can run a *fair* baseline-vs-
candidate comparison (same inputs, labels, scoring, provenance; provider as the
only changed seam), and now demonstrably does. But it cannot yet run a
*meaningful* prioritization experiment, because:

1. the reviewed dataset gives the blind baseline the reviewed-best choice on
   **every** publish-appropriate case (saturation → no headroom);
2. the Lab's object of selection is a **draft**, whereas the source incident
   (`docs/operations/incident-generation-declined-2026-10-17.md`) concerned
   **evidence selection by role** — and the Lab has no evidence-selection seam.

**Precise gap.** There is no reviewed case where the offered order (or an
independent evidence-strength signal) is *known* to disagree with the reviewed
preference, so a legitimate prioritization cannot be shown to help.

**Minimum additional human-reviewed evidence needed (not to be invented):**

- A small set of reviewed cases in which a label-blind editorial signal (e.g.
  grounding/evidence-strength) *contradicts* the fixture order, with the reviewed
  preference recorded independently — i.e. cases the blind first-passing rule
  would get **wrong**. Without at least some such cases there is no experiment to
  run for prioritization.
- If the real target is the incident's actual defect, a new fixture type (and a
  seam) that models **evidence selection by role/chunk**, not draft ordering.

## 6. Limitations

- Held-out primary denominator is **3 cases**; one case swings it by ~33%. The
  result is preliminary and not statistically strong.
- The comparison is model-free; nothing here speaks to any prompt's or model's
  quality, and no engagement metric exists.
- The candidate is a hand-built deterministic rule, not a generated artifact;
  its fingerprint is a freeze of the rule for reproducibility, not a claim of
  quality.

## 7. Reproduction

```
python -m app.improvement experiment \
  --dataset improvement/dataset/content_eval_v1.json \
  --split development --provider evidence-prioritized \
  --hypothesis "<text>" --out <dir>
```

Artifacts (gitignored, not committed): `baseline.artifact.json`,
`candidate.artifact.json`, `*.cases.jsonl`, `comparison.manifest.json`.

## 8. Exposure note (evaluation integrity)

This experiment evaluated the whole `content-eval-v1` set in both arms, so **no
case in it remains a fresh blind holdout**. The six `held_out` cases
(`ho-strong-story-container-drift`, `ho-completed-multimodal-style-finder`,
`ho-inprogress-kubernetes-lab`, `ho-catalog-only-dated-claim`,
`ho-insufficient-empty-context`, `ho-malformed-foreign-citation`) are **exposed**
and must not be described as an untouched holdout for future candidate
development, nor reused as a final evaluation set. They remain usable as
development material. See
`improvement/experiments/evidence-selection-review-protocol.md` §6 for the
development/final separation protocol that replaces them.
