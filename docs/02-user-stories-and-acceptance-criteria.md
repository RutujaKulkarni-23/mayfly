# 02 — User Stories and Acceptance Criteria

**Version:** 1.0
**Last updated:** 2026-12-15
**Depends on:** 01 (personas, FR identifiers, acceptance criteria)
**Feeds:** 10 (what each day delivers), 12 (test scenarios)

---

## 1. Story format and priority

Stories use MoSCoW inherited from document 01. A story's priority equals the lowest priority
of the functional requirements it depends on.

---

## 2. Developer stories (Priya)

### US-D1 — Get a preview for my pull request — **Must** (FR-01, FR-03, FR-05)

*As a pull request author, I want an environment created automatically when I label my pull
request, so that I can share working software instead of a description of it.*

Acceptance:
- Adding the `preview` label to an open pull request causes namespace `pr-<number>` to appear
- No command is run by the author
- The environment serves the pull request branch's code

### US-D2 — Keep the preview current — **Must** (FR-11)

*As an author, I want pushing a commit to update the existing preview, so the link I shared
stays correct.*

Acceptance:
- A second commit updates the same namespace
- No `pr-<number>` duplicate or suffixed namespace appears
- The URL does not change

### US-D3 — Know where my preview is — **Must** (FR-10)

*As an author, I want the URL posted on the pull request, so I do not have to construct it.*

Acceptance:
- A comment appears carrying `http://pr-<number>.<base-domain>`
- The comment states that the environment becomes available shortly
- One comment per pull request, updated rather than duplicated on each push

### US-D4 — Not pay for previews I do not need — **Must** (FR-02)

*As an author, I want environments only for pull requests I label, so trivial changes do not
consume the cluster.*

Acceptance: an unlabelled pull request produces no namespace; removing the label removes the
environment.

### US-D5 — Work against realistic data — **Should** (FR-14)

*As an author, I want the preview database seeded with known fixtures, so the preview shows
something meaningful.*

Acceptance: a newly created environment responds with fixture data without manual seeding.

---

## 3. Reviewer stories (Dev)

### US-R1 — Run the change before approving — **Must** (FR-05, FR-10)

*As a reviewer, I want to click one link and use the change, so my approval is based on
behaviour rather than on reading.*

Acceptance:
- The pull request carries a clickable URL
- The reviewer installs nothing, runs nothing and needs no cluster access
- The URL serves the pull request's code

### US-R2 — Trust that I am seeing the right code — **Must** (FR-06, NFR-06)

*As a reviewer, I want certainty that the preview reflects the commit I am reviewing.*

Acceptance: the running image tag equals the pull request head SHA, and this is verifiable
with one command.

### US-R3 — Understand when a preview is not ready — **Must** (R3 mitigation)

*As a reviewer, I want to tell "not ready yet" apart from "broken".*

Acceptance: the pull request comment states that the environment takes a short time to become
available. **Note:** the MVP provides no status indicator beyond this sentence. A reviewer who
clicks too early sees a connection error. This is a known MVP limitation, not a defect.

---

## 4. Platform engineer stories (Sam)

### US-P1 — Bound what one preview can consume — **Must** (FR-08)

*As the platform engineer, I want each environment capped, so one pull request cannot
destabilise the cluster.*

Acceptance:
- Every `pr-*` namespace has a ResourceQuota and a LimitRange
- A pod requesting more than the quota allows is rejected with a readable reason
- A container declaring no requests still counts against the quota, via LimitRange defaults

### US-P2 — Know what exists — **Must** (NFR-10)

*As the platform engineer, I want to list live environments.*

Acceptance: `kubectl get ns | grep '^pr-'` is a complete and accurate inventory, because the
naming convention is the only mechanism by which previews are created.

### US-P3 — Clean up what the controller missed — **Must** (FR-13a)

*As the platform engineer, I want a way to find and remove environments whose pull request is
closed, even when Argo CD did not prune them.*

Acceptance:
- A script lists `pr-*` namespaces with no corresponding open pull request
- The script is read-only by default and requires an explicit flag to delete
- The procedure is documented in the README

### US-P4 — Rebuild the platform from nothing — **Must** (FR-12, NFR-05)

*As the platform engineer, I want the cluster's platform components installed from code.*

Acceptance: from a bare Kind cluster, `terraform apply` installs ingress-nginx and Argo CD,
and the result is identical each time.

### US-P5 — Stop unsafe images reaching the cluster — **Must** (FR-07)

*As the platform engineer, I want vulnerable images blocked before publication.*

Acceptance: a deliberately vulnerable base image produces a red pipeline and no published
image. **Note:** this is a pipeline gate, not an admission control. An image pushed by any
other route would not be stopped. Admission-level enforcement is phase 4.

---

## 5. Administrator stories

**None.** The MVP has no administrator role, no admin interface and no permissions model.
Document 01 section 4 records this as a deliberate exclusion. Writing speculative
administrator stories here would imply capabilities that are not being built and would
contradict documents 01, 03 and 06.

---

## 6. User journey

```mermaid
journey
    title Priya ships a change with a preview
    section Author
      Open pull request: 4: Priya
      Add preview label: 5: Priya
      Wait for pipeline and sync: 2: Priya
      Share URL from the PR comment: 5: Priya
    section Review
      Click the link: 5: Dev
      Exercise the change: 5: Dev
      Leave feedback with evidence: 5: Dev
    section Iterate
      Push a fix: 4: Priya
      Same URL shows the fix: 5: Dev
    section Close
      Merge: 5: Priya
      Environment disappears: 5: Sam
```

The low score on "wait for pipeline and sync" is deliberate and honest: it is the weakest part
of the MVP experience and the reason webhook reconciliation is a phase-2 priority.

---

## 7. Given / When / Then scenarios

These map one-to-one onto the test cases in document 12.

| ID | Scenario |
| --- | --- |
| **GWT-01** | **Given** an open pull request #42 with no labels, **when** the `preview` label is added, **then** within one reconcile interval namespace `pr-42` exists and an Argo CD Application named `preview-pr-42` exists. |
| **GWT-02** | **Given** environment `pr-42` is running, **when** `http://pr-42.<base>` is requested, **then** HTTP 200 is returned and the response reflects the branch's code. |
| **GWT-03** | **Given** environment `pr-42` is running at commit A, **when** commit B is pushed to the same pull request, **then** the deployment's image tag becomes B and no additional namespace is created. |
| **GWT-04** | **Given** an open pull request with no `preview` label, **when** the reconcile interval elapses, **then** no namespace is created for it. |
| **GWT-05** | **Given** namespace `pr-42` with a quota of `limits.memory: 1Gi`, **when** a pod requesting 2Gi is applied, **then** it is rejected and the reason is visible in events. |
| **GWT-06** | **Given** a Dockerfile pinned to a base image with a known critical vulnerability, **when** the pipeline runs, **then** the Trivy step exits non-zero and no image is pushed. |
| **GWT-07** | **Given** environment `pr-42` is running, **when** pull request #42 is merged, **then** the Application is removed and namespace `pr-42` terminates. |
| **GWT-08** | **Given** a pipeline run completes for pull request #42, **when** the comment step runs, **then** a comment containing `pr-42.<base>` exists on the pull request. |
| **GWT-09** | **Given** a bare Kind cluster, **when** `terraform apply` is run in `infra/`, **then** ingress-nginx and Argo CD are installed and reach a ready state. |
| **GWT-10** | **Given** Argo CD is stopped and pull request #42 is then closed, **when** the orphan-detection script runs, **then** `pr-42` is reported as an orphan and is not deleted without an explicit flag. |
| **GWT-11** | **Given** a label is removed from an open pull request, **when** the reconcile interval elapses, **then** the environment is pruned exactly as if the pull request had closed. |

---

## 8. Edge cases

| ID | Case | Expected behaviour | Covered in MVP? |
| --- | --- | --- | --- |
| EC-01 | Label added before the first build finishes | Pods enter `ImagePullBackOff`, recover automatically when the image appears | Yes — documented, not prevented |
| EC-02 | Label removed from an open pull request | Environment pruned, same as close | Yes (GWT-11) |
| EC-03 | Label re-added after removal | New environment created with the same name | Yes |
| EC-04 | Pull request reopened after closing | Environment recreated | Yes — follows from the generator's model |
| EC-05 | Two pull requests open simultaneously | Two independent namespaces | Yes |
| EC-06 | More labelled pull requests than the node can schedule | Later pods stay `Pending` | Partially — occurs, but nothing prevents or explains it |
| EC-07 | Pull request number reused | Not possible; GitHub numbers are monotonic | N/A |
| EC-08 | Force-push rewriting the head SHA | New tag, rolling update of the same environment | Yes |
| EC-09 | Pull request from a fork | **Not supported in the MVP.** Fork pull requests do not receive repository secrets, so the pipeline cannot publish an image | Explicitly out of scope |
| EC-10 | Branch name containing characters invalid in a hostname | Not an issue — names derive from the pull request number, never the branch | Yes, by design |

**EC-09 deserves emphasis.** A real deployment of this pattern must handle fork pull requests,
and the standard answer is to require a maintainer to apply the label as an approval gate. The
MVP works only with same-repository branches.

---

## 9. Failure scenarios

| ID | Failure | Expected behaviour | Detectable by the user? |
| --- | --- | --- | --- |
| FS-01 | Build fails | No image published; environment stays on the previous commit or fails to start | Yes — the pull request shows the red check |
| FS-02 | Scan fails | No image published | Yes — intended behaviour |
| FS-03 | Chart renders invalid manifests | Argo CD reports a comparison error; nothing is applied | Only in the Argo CD UI |
| FS-04 | GitHub token expires | New environments silently stop being created | **No — this is the MVP's worst failure mode** |
| FS-05 | Argo CD down when a pull request closes | Namespace orphaned | Only via the orphan script |
| FS-06 | Node out of resources | Pods `Pending` | Only via `kubectl` |
| FS-07 | PostgreSQL fails to start | App readiness fails; URL returns 502 from ingress | Yes — visible on the URL |
| FS-08 | Cluster deleted | Everything gone | Yes, obviously |

FS-04 is the only failure that is both likely and invisible. Alerting on ApplicationSet
controller errors is the phase-2 fix.

---

## 10. MVP prioritisation summary

| Priority | Stories |
| --- | --- |
| **Must** | US-D1, US-D2, US-D3, US-D4, US-R1, US-R2, US-R3, US-P1, US-P2, US-P3, US-P4, US-P5 |
| **Should** | US-D5 |
| **Could** | — |
| **Won't (MVP)** | Authentication, network isolation, fork pull request support, any administrator story |
