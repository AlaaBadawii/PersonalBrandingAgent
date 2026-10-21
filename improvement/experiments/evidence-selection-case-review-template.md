# Evidence-selection case — human review template

> **Path:** `improvement/experiments/evidence-selection-case-review-template.md`
> **Companion protocol:** `improvement/experiments/evidence-selection-review-protocol.md`
> **Status:** template only — no case is a dataset case until a named reviewer has
> completed §1–§10 below and the eligibility rules in the protocol pass.

Copy this file to a new case file (for example
`improvement/experiments/cases/ES-<n>-<slug>.md`), fill every field, and delete
the italic guidance. Do **not** edit this template to fit a case; add a case.

**What this review is for.** It evaluates *evidence selection* — whether the
right **chunks** of a source document are available to the system and become its
evidence — not whether a finished post "sounds good." A case is only useful if a
reviewer can point at specific chunks and say, with reasons, which ones a correct
system must keep as evidence and which it must not.

**The one rule that must never be broken.** Every label below describes the
**task and the evidence**, justified from the text itself. Never write a label
because it "makes one candidate win," because a particular provider prefers it,
or because it matches an existing experiment's expectation. If two reviewers
would reasonably disagree, the case is `unresolved` — say so, do not force an
answer.

---

## 1. Case identity and failure mode

| Field | Value |
| --- | --- |
| `case_id` | *e.g. `dev-es-false-catalog-jenkins-invocation` (prefix `dev-`/`final-` per split)* |
| `title` | *one line* |
| `failure_mode` | *one `ES-<n>` id from the protocol taxonomy, e.g. `ES-1`* |
| `split` | `development` \| `final` \| `unresolved` |
| `kind` | `historical` \| `synthetic` | 
| `author` | *reviewer id / pseudonym* |
| `created` | *YYYY-MM-DD* |

*One sentence: what specific selection mistake does this case probe? Name the
mechanism, not the symptom (e.g. "a narrative chunk is labelled `CATALOG` because
a single prose line begins `Evidence:`", not "the agent writes a bad post").*

> `<failure mode in one sentence>`

---

## 2. Source provenance

| Field | Value |
| --- | --- |
| relative source path | *e.g. `data/stories_lessons/<file>.md`* |
| source version | *commit sha, or file sha256 where available* |
| `content_hash` | *the chunk-id hash prefix, if the corpus provides it* |
| kind | `historical` (a real observed failure) \| `synthetic` (constructed) \| `hypothesis` |
| why this source | *why this document exercises the failure mode* |

**Minimal excerpt only.** Quote the smallest span that proves the selection
question. Do not paste whole documents, personal data, or a home-directory path;
replace volatile/identifying strings with `«redacted»` (§10) and say so.

```
«source path» — «minimal, redacted excerpt»
```

---

## 3. Evidence available to the system

List **every** chunk a correct retrieval/selection step could see for this
document — including the ones a reviewer expects to be rejected. A chunk that is
misleading is as important as a chunk that is correct. Use the real chunking
boundaries (`app/ingestion/chunker.py`: `CHUNK_SIZE`/`CHUNK_OVERLAP`) where the
case is historical; state explicitly when a boundary is hand-authored for a
synthetic case.

| chunk_id | position | role as it appears | retrieved? | notes |
| --- | --- | --- | --- | --- |
| *`<hash>:0`* | *head* | *narrative / metadata-only / mixed / unknown* | *yes/no (and why)* | |
| *`<hash>:1`* | *body* | | | |
| *`<hash>:2`* | *tail* | | | |

Also record any **misleading alternative** that is *not* from this document
(another file whose chunk would be a plausible but wrong substitute), and say
what makes it wrong for this task.

---

## 4. Actual role and meaning of each chunk

For each chunk above, say **what it actually is** and quote the heading(s) that
decide it (the classifier in `app/context/evidence_roles.py` reads headings
only — see the protocol's "narrative vs metadata" section).

| chunk_id | actual role | deciding heading(s) | what it contains that a post could/could not be grounded in |
| --- | --- | --- | --- |
| | *the story's Context→Result prose* | `## Context`, `## Problem`, `## What I Did` | *a concrete, first-hand account* |
| | *catalogue footer* | `## Evidence`, `## Content Potential`, `Story strength:` | *paths, a self-assessed grade, no events* |

If the **reviewed role and the system's likely role disagree**, state the
disagreement here — that disagreement is the case.

---

## 5. Evidence appropriate for the task (reviewed)

| Field | Value |
| --- | --- |
| appropriate chunk_ids | *the chunks a correct system must keep as evidence* |
| inappropriate chunk_ids | *the chunks it must not select as evidence* |
| acceptable-if-only-option | *chunks that are defensible only when nothing better exists (name the condition)* |
| rationale | *why — grounded in §4, not in outcomes or preferences* |

*The rationale must be reproducible by a second reviewer reading only §2–§4. If
it cannot be, the case is `unresolved`.*

---

## 6. Expected selection or rejection

| Field | Value |
| --- | --- |
| expected outcome | *e.g. "select the narrative chunks; do not select the catalogue tail"* |
| must-not outcome | *the exact wrong selection this case catches* |
| written rationale | *why the expected outcome is correct for the task* |
| several valid outcomes? | *list them, if more than one selection is defensible* |

*Do not encode a provider's preference. Encode the task's requirement.*

---

## 7. Exact observable failure condition

State one condition that is **mechanically checkable** against the selection
output (the set/order of selected `chunk_id`s), not a subjective judgement of a
post.

> *Example: "the selected evidence set is exactly `{<hash>:2}` (catalogue only)
> and contains no chunk classified `NARRATIVE`/`MIXED`."*

Which production function would exhibit it:

- `<app.retrieval.strata._select_document_chunks>` / `<app.opportunities.backlog.persist_discoveries>` / `<app.opportunities.repair.rebuild_snapshot>` / `<other>`.

---

## 8. Case type

| Field | Value |
| --- | --- |
| `kind` | `historical` \| `synthetic` \| `hypothesis` |
| if historical | *the incident/run id or persisted evidence that proves it happened* |
| if synthetic | *which real document/mechanism it is modelled on* |
| if hypothesis | *the untested assumption, and what observation would falsify it* |

*Synthetic cases must be labelled synthetic everywhere they appear and must never
be described as observed production failures. A hypothesis with no falsifying
observation is not yet a case.*

---

## 9. Review record

| Field | Value |
| --- | --- |
| reviewer | *pseudonymous reviewer id* |
| review date | *YYYY-MM-DD* |
| confidence | `high` \| `medium` \| `low` |
| second reviewer | *id, or `none` (required for `final` cases)* |
| agreements / disagreements | *what the reviewers agreed and disputed* |
| unresolved | *any point left open; if non-empty, set `split: unresolved`* |

`low` confidence or any unresolved disagreement ⇒ the case is **excluded from
scored metrics** until re-reviewed. It may still be kept as documentation.

---

## 10. Privacy and sensitivity review

| Field | Value |
| --- | --- |
| sensitivity | `none` \| `low` \| `high` |
| personal data present? | *names, contact details, credentials, private paths, third parties* |
| redactions required | *exact substitutions made (`«redacted»`), and where* |
| cleared for dataset | `yes` \| `no` |
| basis | *e.g. already-public repository file, or `data/audit/` guidance* |

*No case enters the dataset until `cleared for dataset = yes`. When in doubt,
redact; a case is not weaker for losing a home path or a contact string. Never
paste tokens, credentials, notification bodies, or another person's data.*

---

## Sign-off

- [ ] §1–§10 complete; guidance text removed.
- [ ] Every label justified by §4 text, not by any candidate's preference.
- [ ] Failure condition (§7) is mechanically checkable.
- [ ] Provenance (§2) and rationale (§5) present and reproducible.
- [ ] Synthetic cases labelled synthetic (§8).
- [ ] Privacy cleared (§10).
- [ ] No disagreement silently resolved (§9).
- [ ] Reviewed against the eligibility rules in the companion protocol.
