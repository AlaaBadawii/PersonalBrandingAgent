# Evidence-selection review protocol

> **Path:** `improvement/experiments/evidence-selection-review-protocol.md`
> **Companion template:** `improvement/experiments/evidence-selection-case-review-template.md`
> **Prerequisite reading:** `docs/operations/incident-generation-declined-2026-10-17.md`,
> `improvement/experiments/exp-001-report.md`.
> **Status:** dataset-design and evidence-collection only. This document
> implements nothing, changes no production file, and authorizes no experiment.

This protocol defines (a) the exact evidence-selection failure boundary in the
**current** code, (b) the failure-mode taxonomy adversarial cases must target,
(c) what makes a case eligible, (d) the reviewer process, and (e) the
development/final integrity rule. It does not itself supply reviewed cases.

---

## 1. The evidence-selection failure boundary in the current code

The incident (`branding-20261017T210022Z-0d6c8abf`) persisted three **metadata
"tail"** chunks — each a story's `## Evidence` path list, `## Content
Potential`, and `Story strength` — as the opportunity's evidence, so the writer
was asked to write a grounded post from an index card. That diagnosis is
unchanged and is reproduced in the incident report (§5 RC-1).

**The boundary has since moved.** The narrative-first fix recommended by the
incident (§11.1, P0.1/P0.2) was implemented in commit `72f6b35`
(`Complete Abu Prompt reliability and publishing cadence rollout`), which added
`app/context/evidence_roles.py` and wired it into retrieval, persistence, and
snapshot repair. So the question is no longer "does the system ever prefer the
tail?" — it is now:

> **Where can a chunk's *suitability as evidence* be decided wrongly, given that
> suitability is inferred from a fixed vocabulary of headings and nothing else?**

The decision chain, in the current code:

1. **`app/context/evidence_roles.py:211` `classify_chunk(text)`** reads the
   chunk's **headings only** (markdown `## X`, bold `**X:**`, short bare `X:`)
   and matches them against two closed vocabularies —
   `NARRATIVE_HEADINGS` (`:75`) and `CATALOG_HEADINGS` (`:132`). It returns
   `NARRATIVE`, `MIXED`, `CATALOG`, or `UNKNOWN`. **No content is read; no score
   is used; a heading it does not recognize is `UNKNOWN`, never `CATALOG`**
   (`:26-28`, `:211-231`).
2. **`app/context/models.py:90` `ContextItem.evidence_role`** exposes that
   classification on every item, so every downstream layer shares it.
3. **`app/retrieval/strata.py:480` `_select_document_chunks`** orders a
   document's chunks by `selection_priority` (`evidence_roles.py:323`:
   `NARRATIVE < MIXED < UNKNOWN < CATALOG`) and, **only if no pooled chunk is
   narrative** (`:496`), fetches the document's other chunks by `content_hash`
   (`_sibling_chunks`, `:443`) to find the story.
4. **`app/opportunities/backlog.py:193` `persist_discoveries`** drops items where
   `is_catalog_only(item)` (`:247`) is true and refuses a section where
   `is_publishable_section(name, …)` (`:277`) is false, then freezes the rest as
   the opportunity's evidence.
5. **`app/opportunities/repair.py:102` `rebuild_snapshot`** re-derives a stale
   snapshot narrative-first — same classifier.
6. **`app/agent/prompt.py:140` `topic_candidates`** offers a section as a topic
   only when `is_publishable_section` is true.

**Precise boundary statement.**

> A chunk's role — and therefore whether it is dropped, ranked above or below
> its siblings, and frozen as evidence — is decided by **whether its text
> contains a recognized heading string**, not by whether it actually carries a
> narrative or a verifiable fact. A chunk is treated as usable evidence unless
> it is *purely* recognizable-catalog. Anything the vocabulary does not recognize
> is `UNKNOWN`, which is **not** dropped and outranks `CATALOG`. Every remaining
> rule in the chain trusts this one inference.

Three consequences make the boundary adversarial-testable, and they are the
whole reason new cases are needed:

- **false catalog:** a genuine narrative chunk is demoted/dropped because an
  incidental line matches a `CATALOG_HEADINGS` entry (or because its real
  headings are not in `NARRATIVE_HEADINGS` while one incidental heading is in
  `CATALOG_HEADINGS`);
- **false narrative / unknown:** a metadata-only chunk is kept (and can suppress
  the sibling fetch) because it coincidentally carries a narrative heading word,
  or escapes entirely as `UNKNOWN`;
- **mixed/overlap:** because the corpus is chunked by size
  (`app/ingestion/chunker.py:35`, `CHUNK_SIZE`/`CHUNK_OVERLAP`), overlap can
  stitch a story footer and a catalogue header into one `MIXED` chunk, so
  `has_narrative` is satisfied and the clean narrative chunks are never fetched.

The existing `content-eval-v1` set does **not** test this boundary: it models
the **draft** a reasoner offers, and its cases run through
`Case.build_context()`, which assembles a context straight from fixture
`documents` and never calls `classify_chunk`, `strata._select_document_chunks`,
or `persist_discoveries`. That is why Experiment 001 could not reach the
incident's defect (§5 of the report).

---

## 2. Failure-mode taxonomy (what adversarial cases must target)

Each mode names the code path it exercises. A case states one mode id.

| id | Name | Boundary mechanism | Primary code path |
| --- | --- | --- | --- |
| **ES-1** | **False catalog (narrative dropped)** | A narrative chunk matches `CATALOG_HEADINGS` (e.g. a prose line `Evidence: …`, or a real section titled with a catalog word) and no `NARRATIVE_HEADINGS`, so `classify_chunk` returns `CATALOG`; it is dropped at persist and demoted in selection. | `evidence_roles.classify_chunk` → `backlog.is_catalog_only` / `strata.selection_priority` |
| **ES-2** | **False narrative (metadata kept)** | A footer/index chunk contains a recognized narrative heading word (e.g. a `Content Potential` bullet reading `Overview: …`, or a trailing `## Next Steps`), so it is `MIXED`/`NARRATIVE`; it is kept, ranked high, **and suppresses the sibling fetch**. | `classify_chunk` → `strata._select_document_chunks:496` |
| **ES-3** | **Unknown-tail bypass** | A metadata-only tail uses labels outside both vocabularies (e.g. `Potential:`, `Highlights:`, `Notes:`), so it is `UNKNOWN` — not dropped, and ranked above `CATALOG`. | `classify_chunk` → `selection_priority` / `is_catalog_only` |
| **ES-4** | **Mixed-overlap suppression** | Chunk overlap joins a story footer to a catalogue header (or narrative + catalog headings), yielding `MIXED`; since `has_narrative` is true, `_sibling_chunks` is never called and the clean narrative chunks never enter the pool. | `strata._select_document_chunks:496` + `chunker` boundaries |
| **ES-5** | **Heading/body split** | The splitter places a `## …` heading at a chunk terminus and its prose in the next chunk; the prose chunk has no recognized heading (`UNKNOWN`) and can lose to a catalog tail. | `chunker` + `classify_chunk` |
| **ES-6** | **Catalogue tail rides along** | With `chunks_per_document ≥ 2` and a pool of narrative + catalog chunks, selection returns both, so `Story strength`/`Content Potential` enter the frozen snapshot beside the story. | `strata._select_document_chunks` |
| **ES-7** | **Sibling fetch unreachable** | The narrative chunk cannot be fetched because `content_hash` metadata is absent/mismatched or the store does not answer; the tail survives with the story unreachable. | `strata._content_hash:431`, `_sibling_chunks:443` |
| **ES-8** | **Section-candidacy gap** *(adjacent)* | `is_publishable_section` treats only `audit`/`unclassified`/thin-`in_progress_courses` as non-candidates; a section of `UNKNOWN` metadata, or an `ASPIRATIONAL`-state item, is a candidate. | `evidence_roles.is_publishable_section:277` |

**Priority for the first review pass:** ES-1 and ES-2 (the two directions of the
classifier error), then ES-4 and ES-6 (the interaction with chunking and the
locked snapshot). ES-3/ES-5/ES-7 are valuable but may need store/metadata
simulation; ES-8 is adjacent to publication policy and should be marked as such.

---

## 3. What this is **not** — keep the defect classes separate

A case may test **only** evidence selection. If a case's expected outcome would
change when a different, unrelated mechanism is fixed, it is testing the wrong
thing. The incident report distinguishes these; so must each case's §7 failure
condition.

| Separate class | Where it lives | Why it must not be folded in |
| --- | --- | --- |
| **Snapshot lifecycle** (freeze / re-serve / refresh / repair) | `backlog._refresh_if_actionable:231`, `repair.py` | A *correctly selected* chunk can still be frozen stale; a selection case must hold the freeze/repair path fixed and only judge *which chunks were chosen*. |
| **Topic-label normalization** (`unusable_answer`) | `app/agent/prompt.py` topic names | The reasoner returning `evidence: 3 item(s)` is a label-contract defect, not chunk selection. |
| **Repetition / publication policy** | `publishing_constraints`, `agent/prompt.py` rule 4 | The cumulative topic constraint (RC-4) rejects *categories*, not chunks. |
| **Publishing mechanics** | `app/publishing/`, duplicate gates, run budget | Exonerated by the incident (§9); never the subject of a selection case. |
| **Model tier / config drift** | `.env` `GEMINI_MODEL_ID` (HD-1/HD-2) | A hypothesis about the generator, not about which chunk is evidence. |

A selection case judges the **set/order of selected `chunk_id`s**, never the
quality of a generated post.

---

## 4. Case eligibility requirements

A case is eligible for the dataset only when **all** of the following hold.

1. **Justified by inspectable evidence.** The expected selection must be derivable
   from the chunks in §2–§4 of the review by a second reviewer, using only the
   task and the text — no external knowledge, no model, no outcome.
2. **One failure mode, distinguishable from unrelated defects.** `failure_mode`
   names one `ES-<n>` id, and the §7 failure condition is checkable against the
   selected-chunk set alone. If it would also fire on a snapshot-lifecycle,
   topic-label, repetition, or publishing defect, split the case.
3. **Ambiguity is explicit and excluded.** A case with conflicting expected
   selections is `split: unresolved`; it is retained as documentation and is
   **excluded from every scored metric and from the gate** until re-reviewed to a
   single verdict (or a reviewed set of valid selections).
4. **Minimal, redacted excerpts.** Only the smallest span that proves the
   selection question; no whole documents, no unnecessary personal data, no
   tokens/credentials/notification bodies, no home-directory paths unless
   already public and essential (§10 of the template).
5. **Provenance and rationale per label.** Every appropriate/inappropriate label
   names its `chunk_id` and cites the heading(s) that justify it. Synthetic cases
   cite the real mechanism they model.
6. **Synthetic is labelled synthetic.** `kind: synthetic` is carried into every
   copy of the case; it is never presented as an observed production failure.
   `kind: hypothesis` is allowed only with a stated falsifying observation.
7. **Privacy cleared.** `cleared for dataset = yes` before entry.

### 4.1 How a reviewer tells a narrative chunk from metadata

Use the **heading, then the content**, in this order:

- **Narrative-bearing** chunks contain first-hand account headings — `Context`,
  `Problem`, `What I Did`, `Decision`/`Insight`, `Result`, `Engineering Lesson`
  — and their bodies name a **concrete event, action, and outcome** (what was
  tried, what happened). The canonical example is
  `data/stories_lessons/ci_failures_are_environment_not_code.md`, whose
  `## Context` … `## Engineering Lesson` sections are the story.
- **Metadata/catalog** chunks contain `## Evidence` (a list of *paths*),
  `## Content Potential` (what a post *could* be), `Story strength` (a self-assessed
  grade), `Reason`, `## References`, `Tags`, etc. Their bodies **describe the
  document or point at where proof lives**; they contain no events. In the same
  file, the `## Evidence` / `## Content Potential` / `Story strength` footer is
  exactly this.
- **The decisive test:** *"Could a truthful, specific post be written using only
  this chunk, without inventing an event?"* If yes it carries narrative; if the
  chunk only says the story exists and how strong it is, it is catalog.
- **Two traps to look for** (the ES modes): a catalog word that appears as
  ordinary prose (a line beginning `Evidence:`), and a narrative word that
  appears inside a catalog list (a `Content Potential` bullet headed `Overview:`).
  Both are classification boundaries, not content judgement.

---

## 5. Reviewer process

- **Roles.** A **case author** drafts §1–§10. A **reviewer** independently
  verifies §5–§7 against the text. An **adjudicator** resolves disagreement.
  Authors and reviewers are recorded by **pseudonymous id**.
- **Independence.** The reviewer must not know any candidate's preference and
  must not be the person proposing a fix. Labels describe the task's
  requirement; if a label would change when a candidate changes, it is wrong.
- **Two reviews for `final` cases.** Every `final`-split case is reviewed twice;
  a disagreement with no adjudicated resolution makes it `unresolved`.
- **Confidence.** `high` / `medium` / `low`. `low`, or an unresolved point,
  excludes the case from scored metrics.
- **Recorded, not erased.** Disagreements and unresolved points are written in
  §9; they are evidence about the dataset, not noise to remove.
- **No fabricated reviewers.** A case with `author`/`reviewer` left as a
  placeholder is not eligible. The template cannot "improve the agent" by itself;
  only reviewed cases can.

---

## 6. Evaluation integrity: already-exposed cases and dev/final separation

### 6.1 Already-exposed cases (recorded, not to be reused as a blind holdout)

Experiment 001 evaluated the whole `content-eval-v1` set in both arms (a
development run, a held-out run, and an aggregate run). Therefore **no case in
`content-eval-v1` is a fresh blind holdout any more.** In particular the six
`held_out` cases are **exposed**:

```
ho-strong-story-container-drift
ho-completed-multimodal-style-finder
ho-inprogress-kubernetes-lab
ho-catalog-only-dated-claim
ho-insufficient-empty-context
ho-malformed-foreign-citation
```

They may be reused as **development** material, but they must never again be
described as an untouched holdout for candidate development, and they must not be
used as the final evaluation set for a future experiment. The known-limitation
probe `probe-bare-count-undetected` is likewise already evaluated.

This document does **not** inspect those cases in order to design adversarial
examples around their expected outcomes; the new cases are derived from the
mechanism (§1–§2), not from the exposed expectations.

### 6.2 Protocol for new human-reviewed cases

1. **Development set (visible).** A reviewed set of evidence-selection cases used
   to understand the defect and to develop a candidate against. Development
   cases, labels, and results may be seen during development.
2. **Final set (reserved).** A separate reviewed set whose **expected labels and
   detailed results are withheld** from candidate development until the candidate
   is frozen. It is evaluated **once**, at comparison time.
3. **Freeze, then score once.** The candidate (and its provider fingerprint) is
   frozen before the final set is scored. No revision-and-rescore against the
   same final set while still calling it untouched.
4. **Bump, don't repaint.** If the final set must change, it becomes a new
   dataset version with a new hash and a documented reason; the old results stay
   attached to the old version.
5. **No cross-contamination.** A development case is never moved into the final
   set after a candidate has been tuned on it.

### 6.3 Sample size — what is needed, stated without invention

No required `N` is asserted here. The number follows from the arithmetic of the
metric and from the desired resolution:

- For a **case-unit** metric (e.g. "share of documents where the narrative chunk
  was selected"), one case moves a rate of denominator `n` by `1/n`. To detect a
  difference smaller than one case, `n` must be large enough that `1/n` is below
  the smallest difference the experiment claims to care about; to avoid a
  single-case verdict, `n` must exceed the number of failure modes being tested
  combined.
- **Feasibility minimum (provisional):** at least one reviewed case per targeted
  ES mode in the development set, and at least two per mode whenever a *rate* is
  reported for that mode — so a mode's rate is not decided by one case.
- The **final** set is sized from observed development-set variance (a pilot),
  not guessed. Until that pilot exists, the number is explicitly provisional.

What is **required regardless of N**: a Lab seam that can actually exercise the
selection decision on fixture chunks (see §7), and cases that each carry a
checkable failure condition.

---

## 7. Minimum missing human-reviewed evidence before Experiment 002

Experiment 002 (an evidence-selection candidate) cannot be preregistered or run
until **all** of the following exist. These are prerequisites, not a wish list.

1. **A selection seam in the Lab.** `content-eval-v1` runs
   `Case.build_context()` directly, so it never calls `classify_chunk`,
   `_select_document_chunks`, or `persist_discoveries`. An Experiment-002 dataset
   needs a seam/runner that applies the **real** selection path to fixture
   chunks and reports the selected `chunk_id`s. *(Design only here; implementation
   is Experiment-002 work.)*
2. **Reviewed cases for ES-1 and ES-2 at minimum**, each with per-chunk reviewed
   roles, the appropriate/inappropriate selection, a checkable §7 condition,
   provenance, rationale, and privacy clearance — reviewed to `high`/`medium`
   confidence, `split` set.
3. **Reviewed cases for ES-4 and ES-6** to cover the chunking/overlap and
   "catalog rides along" boundaries, since these are the shapes most likely to
   survive the current fix.
4. **A recorded development set and a separate reserved final set** (§6.2), with
   the exposed `content-eval-v1` cases excluded from both as blind material.
5. **A written, preregistered hypothesis** for Experiment 002 naming the single
   selection behavior, the primary metric over the selected-chunk set, and
   pass/fail criteria — written before scoring.

Until (1)–(5) hold, the honest position is the one Experiment 001 recorded:
there is not yet a dataset that can answer the incident's question.

---

## 8. Proposed case schema (design only — not implemented)

A future `evidence_selection_v1` case should carry, at least, the following. This
is a proposal for review; **no loader, dataset, or metric is changed here.**

```jsonc
{
  "case_id": "dev-es-false-catalog-<slug>",
  "kind": "evidence_selection",          // distinct from the draft cases
  "split": "development",                 // development | final | unresolved
  "failure_mode": "ES-1",                 // one id from §2
  "category": "evidence_selection",       // new, does not reuse draft categories
  "provenance": {
    "kind": "historical",                 // historical | synthetic | hypothesis
    "notes": "modelled on <incident/run or mechanism>",
    "sources": [{"path": "data/…", "sha256": "…"}]
  },
  "document": {
    "source": "data/stories_lessons/…",
    "content_hash": "…",
    "chunks": [
      {"chunk_id": "…:0", "position": 0, "content": "…"},
      {"chunk_id": "…:2", "position": 2, "content": "…"}
    ]
  },
  "task": "select the evidence a grounded post may be written from",
  "reviewed": {
    "appropriate_chunk_ids": ["…:0", "…:1"],
    "inappropriate_chunk_ids": ["…:2"],
    "acceptable_if_only_option": [],
    "rationale": "…",
    "confidence": "high",
    "reviewer": "<pseudonym>",
    "review_date": "YYYY-MM-DD",
    "disagreements": ""
  },
  "failure_condition": "selected evidence set == <exact wrong set>",
  "privacy": {"sensitivity": "low", "redactions": ["…"], "cleared": true},
  "status": "reviewed"                    // reviewed | unresolved | draft
}
```

Notes: the case carries the **chunks and their reviewed roles**, never a
candidate's preference; `unresolved` cases are retained but excluded from scored
metrics (mirroring the known-limitation-probe rule); `kind` distinguishes
synthetic from historical so the two are never conflated in a report.

---

## 9. Non-goals

This protocol does **not** modify production prompts, selection logic, workflow
code, database state, cron, credentials, publishing, or configuration; does not
call LinkedIn or any external model; does not change existing labels, rubric
definitions, metrics, or Experiment 001 results; does not fabricate reviewed
cases; does not claim that a template improves agent behavior; and does not
authorize Experiment 002. It is a review procedure plus a template.
