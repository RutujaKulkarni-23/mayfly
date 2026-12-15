# Documentation Consistency Report

**Version:** 1.0
**Date:** 2026-12-15
**Scope:** 4 foundation documents, 12 numbered documents, 1 decision record — 17 files

---

## 1. File inventory

| # | File | Words | Status |
| --- | --- | --- | --- |
| — | `PRD.md` | 2,859 | Stage 1, superseded by 01 |
| — | `Architecture.md` | 2,635 | Stage 1, superseded by 04 |
| — | `System-Design.md` | 2,460 | Stage 1, superseded by 04 |
| — | `MVP-Tech-Doc.md` | 1,840 | Stage 1, current |
| — | `Open-Questions.md` | 2,311 | Resolved, retained as the decision record |
| 01 | `product-requirements.md` | 2,454 | Canonical |
| 02 | `user-stories-and-acceptance-criteria.md` | 1,891 | Complete |
| 03 | `information-architecture.md` | 1,483 | Complete |
| 04 | `system-architecture.md` | 3,091 | Canonical |
| 05 | `database-schema.md` | 1,762 | Complete |
| 06 | `api-contracts.md` | 1,862 | Complete |
| 07 | `monorepo-structure.md` | 1,478 | Complete |
| 08 | `scoring-engine-spec.md` | 842 | Complete — states non-applicability |
| 09 | `engineering-scope-definition.md` | 2,277 | Complete |
| 10 | `development-phases.md` | 2,396 | Complete |
| 11 | `environment-and-devops.md` | 2,010 | Complete |
| 12 | `testing-strategy.md` | 2,718 | Complete |

**All required files exist. None was skipped.** Document 08 is short because its content is a
reasoned statement that a scoring engine is not applicable, which the brief explicitly
requested in place of an invented system.

---

## 2. Dependency graph

```mermaid
flowchart TB
    D01["01 requirements"] --> D02["02 user stories"]
    D01 --> D04["04 architecture"]
    D01 --> D09["09 scope"]
    D01 --> D08["08 scoring — not applicable"]
    D03["03 information architecture"] --> D04
    D04 --> D05["05 database"]
    D04 --> D06["06 api"]
    D04 --> D07["07 repo structure"]
    D05 --> D06
    D06 --> D07
    D07 --> D10["10 phases"]
    D09 --> D10
    D10 --> D11["11 environment"]
    D01 --> D12["12 testing"]
    D02 --> D12
    D04 --> D12
    D06 --> D12
```

No cycles. Document 01 is the root; document 12 is the sink. Document 08 is a leaf that
nothing depends on, which is consistent with its content.

---

## 3. Consistency checks performed

| # | Check | Result |
| --- | --- | --- |
| 1 | Every required file exists | **Pass** — 17 of 17 |
| 2 | Architecture supports the documented PR lifecycle | **Pass** — see section 4 |
| 3 | Database justified by actual requirements | **Pass** — see section 5 |
| 4 | API contracts match the architecture | **Pass** — see section 6 |
| 5 | Directory structure supports the implementation | **Pass** — see section 7 |
| 6 | Seven-day plan is realistic | **Fail as specified; pass as planned** — see section 8 |
| 7 | FR identifiers consistent across documents | **Pass with one documented divergence** — section 9 |
| 8 | No contradictions between requirements, architecture, API, database, testing | **Pass** — section 10 |
| 9 | No claim that anything is implemented | **Pass** — all documents carry the intent disclaimer |
| 10 | No invented research, interviews or performance figures | **Pass** — five assumptions marked unvalidated in 01 §3 |

---

## 4. Architecture against the PR lifecycle

Each of the ten steps in the original brief traced to its owning component.

| Brief step | Component | Documented in | Verified |
| --- | --- | --- | --- |
| 1. Developer opens a pull request | GitHub | 03 §5 | Yes |
| 2. Actions builds and tests | `ci.yaml` | 04 §5, 07 | Yes |
| 3. Trivy scans the image | Pipeline step between build and push | 04 §5 | Yes |
| 4. Image pushed with SHA tag | GHCR | 04 §6 | Yes |
| 5. ApplicationSet detects eligible PRs | Pull request generator, label filter | 04 §7 | Yes |
| 6. Namespace created per PR | Argo CD, `CreateNamespace=true` | 04 §8 | Yes |
| 7. Helm deploys into the namespace | Chart with three required values | 04 §9 | Yes |
| 8. Unique preview URL | ingress-nginx plus wildcard DNS | 04 §10 | Yes |
| 9. Bot posts the URL | **Modified** — the pipeline posts the *predicted* URL | 04 §5, decision D3 | Yes, with the change recorded |
| 10. Environment deleted on close | Argo CD pruning, plus the orphan detector | 04 §12 | Yes |

**Step 9 is the only deviation from the brief**, and it is a correction rather than a
simplification: the pipeline cannot know Argo CD has finished, so it posts a URL derived from
the pull request number and states that it becomes live shortly. The alternative that
preserves the brief's wording exactly — Argo CD Notifications — is specified as phase 2
(09 §2, C3).

---

## 5. Database justification

| Question | Finding |
| --- | --- |
| Does the platform have a database? | No, and document 05 §1 argues why: GitHub and Kubernetes already hold the two states, and a third store could disagree with both |
| Is the demo application's schema justified? | Yes — three tables, each with a stated reason and a stated consequence of removal (05 §3) |
| Was the schema inflated? | No. Product catalogue, payments, shipments, users and audit log were considered and excluded by name |
| Does it contradict any other document? | No. 03 §2 and 09 §2 both state the platform stores no state |
| Do fixtures and tests agree? | Yes — the fixture total of `163.50` in 05 §8 is the expected value in TC-A2 in 12 §3 |

---

## 6. API contracts against the architecture

| Check | Result |
| --- | --- |
| Does the platform expose an API? | No — 06 §1, consistent with 03 §4 and 05 §1 |
| Are the application's endpoints implementable against the schema? | Yes — `/api/orders/{id}` maps to the aggregate query in 05 §7 |
| Do the health endpoints match the chart's probes? | Yes — 06 §5 and 04 §9 both specify liveness on `/healthz` and readiness on `/readyz` |
| Is the liveness/readiness distinction consistent? | Yes, in three places: 06 §2.3, 12 TC-A1, 11 §14 |
| Is decimal precision consistent? | Yes — `numeric(12,2)` in 05, string in the JSON response in 06, asserted in TC-A3 |
| Is the webhook correctly scoped? | Yes — specified in 06 §7.3 and marked phase 2, matching 04 §7 and 09 §2 |

---

## 7. Directory structure against the implementation

Every file in 07 §2 traced to a document that requires it. Spot checks:

| Path | Required by |
| --- | --- |
| `gitops/applicationset.yaml` | FR-01, FR-02, FR-09, FR-11; 04 §7; day 5 in 10 |
| `gitops/project.yaml` | 04 §7 blast-radius control; TC-G4 |
| `charts/api/templates/limitrange.yaml` | 04 §14 — without it the quota is unenforceable; TC-H3 |
| `charts/api/templates/migrate-job.yaml` | 05 §10 Helm hook; TC-H7 |
| `infra/main.tf` | FR-12, decision D1; 04 §11; TC-S6 |
| `scripts/orphans.py` | FR-13a; 04 §12; TC-R1 |
| `app/openapi.json` | 06 §6 contract governance; TC-B7 |

**No orphan files** — nothing in the tree lacks a requirement. **No missing files** — every
Must item in 09 §2 has a home in the tree.

---

## 8. Seven-day feasibility

**This check does not pass against the brief as written, and the pack says so rather than
asserting otherwise.**

| Measure | Value |
| --- | --- |
| Must-have estimate (09 §2) | 23 hours |
| Available (7 × 2–3 h) | 17–21 hours |
| Shortfall | 2–6 hours, before any debugging |
| Reduced scope after cuts 1–3 (09 §7) | ~19 hours — fits |
| Documentation effort | Moved outside the sprint by decision C1 |

Documents 09 §3, 09 §11 and 10 §1 all state this consistently. No document claims the full
Must list fits.

---

## 9. Identifier consistency

| Check | Result |
| --- | --- |
| FR-01 to FR-18 defined once, in 01 §8 | Pass |
| Every FR referenced elsewhere exists in 01 | Pass |
| Test case IDs unique across 12 | Pass — prefixes A, B, C, D, H, K, S, G, R, E |
| Acceptance criteria AC-1 to AC-11 traced to tests | Pass — 12 §12 maps all eleven |
| ADR numbers 0001–0008 consistent | Pass — 04 §17, 05 §10, 07 §2, System-Design.md §11 |

**One documented divergence.** `PRD.md` (Stage 1) numbers its requirements FR-01 to FR-16;
`docs/01` numbers FR-01 to FR-18, having added FR-12 (Terraform bootstrap, from decision D1)
and split FR-13 into FR-13a and FR-13b (decision D5). The two files therefore disagree from
FR-12 onwards.

This is handled by the supersession banner at the top of `PRD.md`. **Document 01 is canonical
and must be the one cited.** The alternative — renumbering `PRD.md` — would destroy the record
of what changed and why.

---

## 10. Contradictions found and resolved

All seven contradictions identified at Stage 1 have been closed. Resolutions are carried
consistently through every affected document.

| ID | Contradiction | Resolution | Documents updated |
| --- | --- | --- | --- |
| C1 | 16 documents did not fit the 7-day budget | Documentation written first, as a separate effort | MVP-Tech-Doc §9, 09 §3, 10 §1 |
| C2 | The pipeline cannot know when a preview is live | Post the predicted URL with a caveat | 04 §5, 06 §7.2, 02 US-R3, 12 TC-S4 |
| C3 | Terraform had nothing to provision | Local bootstrap via Kubernetes and Helm providers | 04 §11, 07, 09, 11 §10, ADR 0008 |
| C4 | Reliable cleanup required, mechanism deferred | FR-13a manual now, FR-13b automated week 2 | 01 §8, 04 §12, 12 TC-R1 |
| C5 | "Isolation" claimed, network isolation absent | Boundary stated precisely; NetworkPolicy is phase 2 | 04 §15, 09 §8, 01 FR-18 |
| C6 | Database schema requested for a stateless platform | 05 argues the platform has no database; schema covers the demo app only | 05 §1, 03 §2 |
| C7 | API contracts requested for a platform with no API | 06 §1 states this; covers the app and consumed interfaces | 06 §1, 03 §9 |

**Three stale cross-references** to then-unresolved decisions were found in the Stage 1
documents during this review and corrected: `System-Design.md` §5 and `PRD.md` NFR-03 both
described the concurrency cap as unresolved, and `MVP-Tech-Doc.md` §3 described Checkov's
scope as conditional. All three now state the resolved position.

---

## 11. Remaining unresolved technical decisions

Nothing blocks the start of development. These are deliberately deferred and each has a
recorded trigger for revisiting.

| ID | Decision | Deferred until | Why it can wait |
| --- | --- | --- | --- |
| U1 | NetworkPolicy model between preview namespaces | Week 2 | The cluster is single-user and loopback-only |
| U2 | Whether to move from PAT to a GitHub App | If the PAT proves insufficient (EA4) | A PAT is expected to work; the fallback costs ~2 hours |
| U3 | TTL value for environment expiry | When the reaper is built (FR-13b) | 24 hours proposed, nothing depends on it yet |
| U4 | Who may apply the `preview` label | A shared repository | Irrelevant to a solo project |
| U5 | Log retention policy | When Loki arrives (C2) | No logging stack in the MVP |
| U6 | Whether `--ignore-unfixed` weakens the scan gate too far | After observing real findings | Documented as a trade-off in 11 §11 |
| U7 | Untagged image cleanup in GHCR | When storage becomes a concern | Free tier for public repositories |

---

## 12. Known weaknesses in the documented design

Listed so they are chosen rather than discovered. Each is stated in the pack itself.

| Weakness | Where stated | Severity |
| --- | --- | --- |
| Silent failure on generator token expiry | 04 §13, 02 FS-04, 12 TC-R3 | **High** — likely and invisible |
| No network isolation between previews | 04 §15, 09 §8 | Medium |
| ~6 concurrent previews on one node | 04 §14, 09 EA3 | Medium — limits the demonstration |
| Orphan cleanup is manual in the MVP | 04 §12, decision D5 | Medium |
| Up to 60 s reconciliation latency | 04 §7, NFR-01 | Low |
| Preview link briefly dead after the comment | 04 §5, 02 US-R3 | Low |
| Fork pull requests unsupported | 02 EC-09 | Low for a solo project, blocking for real use |
| No TLS on preview URLs | 04 §10 | Low on loopback |

**The first row is the one to fix first in week 2.** A failure that is both likely and
invisible is worse than a failure that is loud.

---

## 13. Handoff checklist for starting development

### Before writing any code

- [ ] Read 01, 04, 07 and 10 end to end — requirements, architecture, structure, plan
- [ ] Read `gitops/applicationset.yaml` as specified in 04 §7 until every field is clear
- [ ] Accept the reduced scope in 09 §7 and the cut order, in advance rather than on day 6
- [ ] Confirm the repository can be public (assumption EA2)

### Day 0 setup (11 Part A)

- [ ] WSL2 with Ubuntu, verified at version 2
- [ ] Docker Desktop with WSL integration, `docker run hello-world` works **inside** WSL
- [ ] `kubectl`, `kind`, `helm`, `terraform`, `python3` installed in WSL
- [ ] `~/.wslconfig` set to at least 6GB
- [ ] `git config --global core.autocrlf false`
- [ ] Repository cloned to `~/src/mayfly`, **not** `/mnt/c`
- [ ] `.gitignore` committed as the **first** commit
- [ ] `preview` label created in the repository
- [ ] Read-only PAT created, stored outside the repository
- [ ] **`nslookup pr-1.127.0.0.1.nip.io` returns 127.0.0.1** (assumption EA5)

### Working practice during the sprint

- [ ] Commit at the end of every day, even an unfinished one
- [ ] `helm template` before every `helm install`
- [ ] `kubectl describe` before `kubectl logs`
- [ ] Read every AI-generated file before committing it
- [ ] **Record the demo on day 5**, when the loop first works (risk DR6)
- [ ] Keep a running note of every failure and its fix — it becomes the README's troubleshooting section and the best interview material in the project

### Definition of done

- [ ] 09 §10 for each work item
- [ ] 12 §15 release checklist for the MVP as a whole

---

## 14. Verdict

The pack is internally consistent and ready to build against. Seventeen documents describe one
product, one architecture and one plan, with no contradictions between requirements,
architecture, API, database and testing.

Two things are deliberately *not* reconciled, and both are honest rather than oversights:

1. **The seven-day budget does not cover the full Must list.** The pack states this in three
   places and provides a cut order instead of pretending otherwise.
2. **`PRD.md` and `docs/01` number requirements differently.** The Stage 1 document is kept as
   the record of what the plan looked like before the decisions were taken.

No application code has been written.
