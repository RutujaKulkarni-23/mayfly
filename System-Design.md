# Mayfly — System Design

**Status:** Draft, Stage 1 foundation
**Version:** 0.1
**Last updated:** 2026-12-15
**Depends on:** `PRD.md`, `Architecture.md`

> Design intent only. Nothing described here has been implemented.
> Where this document names a concrete value (a quota, an interval, a port), that value is a
> **proposed default** chosen to be reasonable and revisable, not a measured optimum.

---

## 1. Purpose of this document

`Architecture.md` says what the components are and why. This document says how they behave:
the sequences, the contracts between them, the concrete values, and what happens when each
step fails.

---

## 2. End-to-end sequence

```mermaid
sequenceDiagram
    actor Priya as Developer
    participant GH as GitHub
    participant GHA as GitHub Actions
    participant REG as Registry
    participant AS as ApplicationSet controller
    participant ARGO as Argo CD
    participant K8S as Kind cluster
    actor Dev as Reviewer

    Priya->>GH: Open PR #42, add label "preview"
    GH-->>GHA: pull_request event
    GHA->>GHA: pytest
    GHA->>GHA: docker build, tag = <sha>
    GHA->>GHA: trivy image, exit 1 on findings
    GHA->>REG: push mayfly-api:<sha>
    GHA->>GH: comment preview URL on PR #42

    Note over AS: independently, on its own interval
    AS->>GH: GET open PRs with label "preview"
    GH-->>AS: [#42, head_sha=<sha>]
    AS->>ARGO: create Application preview-pr-42
    ARGO->>K8S: create namespace pr-42
    ARGO->>K8S: apply chart (quota, postgres, app, ingress)
    K8S->>REG: pull mayfly-api:<sha>
    K8S-->>ARGO: healthy
    Dev->>K8S: GET http://pr-42.127.0.0.1.nip.io

    Priya->>GH: Merge PR #42
    AS->>GH: GET open PRs with label "preview"
    GH-->>AS: []
    AS->>ARGO: Application preview-pr-42 no longer generated
    ARGO->>K8S: prune namespace pr-42
```

**The race in this diagram is real and intended to be visible.** The ApplicationSet path and
the Actions path run concurrently. If the generator reaches the new head SHA before the build
publishes it, the pods enter `ImagePullBackOff` and recover on kubelet's retry once the image
appears. Section 9 covers this.

---

## 3. Naming contract

Every name is derived from the pull request number. Nothing is random, so every object can be
found from the pull request alone and vice versa.

| Object | Pattern | Example (PR 42) |
| --- | --- | --- |
| Namespace | `pr-<number>` | `pr-42` |
| Argo CD Application | `preview-pr-<number>` | `preview-pr-42` |
| Helm release | `api` (scoped by namespace) | `api` |
| Ingress host | `pr-<number>.<wildcard-base>` | `pr-42.127.0.0.1.nip.io` |
| Image tag | `<full commit sha>` | `mayfly-api:9c1f0ab...` |
| Database name | `mayfly` (scoped by namespace) | `mayfly` |

**Consequence:** `kubectl get ns | grep '^pr-'` is a complete inventory of preview
environments. The MVP relies on this convention instead of a database, which is why the
platform needs no datastore of its own (see section 11).

---

## 4. Helm values contract

The interface between the ApplicationSet and the chart. The generator sets exactly these; the
chart must accept exactly these.

| Value | Type | Set by | MVP default |
| --- | --- | --- | --- |
| `image.repository` | string | chart default | registry path |
| `image.tag` | string | generator, from `head_sha` | none — required |
| `ingress.host` | string | generator, from `number` | none — required |
| `ingress.className` | string | chart default | `nginx` |
| `preview.enabled` | bool | generator | `false` |
| `preview.prNumber` | int | generator, from `number` | none |
| `resourceQuota.enabled` | bool | follows `preview.enabled` | `false` |
| `postgres.enabled` | bool | chart default | `true` |
| `replicaCount` | int | chart default | `1` |

Adding a value to this table is a breaking change to the ApplicationSet template. Keeping the
list short is a design goal, not an accident.

---

## 5. Resource governance

Proposed defaults for one preview namespace. These are starting values; the correct numbers
come from observing actual usage, which has not happened.

**ResourceQuota (per preview namespace)**

| Field | Proposed value | Reasoning |
| --- | --- | --- |
| `requests.cpu` | `500m` | App and PostgreSQL idle well below this |
| `limits.cpu` | `1` | One environment cannot monopolise a core |
| `requests.memory` | `512Mi` | PostgreSQL dominates this figure |
| `limits.memory` | `1Gi` | Hard ceiling before the namespace is throttled |
| `pods` | `6` | App, database, and headroom for job pods |
| `persistentvolumeclaims` | `1` | One database volume |

**LimitRange (per container, same namespace)**

| Field | Proposed value | Why it is needed |
| --- | --- | --- |
| default `cpu` request | `50m` | A container with no request declared would otherwise be admitted with none, making the quota unenforceable |
| default `memory` request | `128Mi` | Same reason |
| default `cpu` limit | `500m` | Prevents a single container claiming the namespace's whole allowance |
| default `memory` limit | `512Mi` | Same |

**The LimitRange is not optional.** A ResourceQuota that counts requests cannot constrain pods
that declare no requests. Quota without LimitRange is a quota that looks enforced and is not.

**Concurrency ceiling.** At 512Mi requested per environment, a Kind node with 4GiB available
to workloads supports roughly 6 concurrent previews before scheduling fails, less the overhead
of Argo CD and ingress-nginx. **The maximum concurrent previews is set by convention and
documentation only** (decision D4): the MVP has no mechanism to enforce one, because the
generator will create an Application for every labelled pull request. The arithmetic belongs
in the README.

---

## 6. Namespace lifecycle in detail

| Phase | Trigger | Actions | Observable result | Typical duration |
| --- | --- | --- | --- | --- |
| Create | Generator sees a new labelled open PR | Application created; namespace created; chart applied | `kubectl get ns pr-N` returns | Bounded below by the reconcile interval |
| Start | Chart applied | PVC bound, PostgreSQL ready, app passes readiness | URL returns 200 | 30–90 s, unmeasured |
| Update | New commit; generator sees new `head_sha` | Application's `image.tag` changes; rolling update | Same URL serves new code | One reconcile interval plus rollout |
| Terminate | PR closed or merged | Application no longer generated; pruned | Namespace gone | One reconcile interval plus termination |
| Orphan | Argo CD unavailable at close | Nothing happens | Namespace persists | Indefinite until the reaper exists |

**Update semantics.** Because the Application name is derived from the pull request number and
not from the commit, a new commit mutates the existing Application rather than creating a
second one. This satisfies FR-11 by construction rather than by logic.

---

## 7. Reconciliation timing

| Setting | Default | MVP proposal | Rationale |
| --- | --- | --- | --- |
| `requeueAfterSeconds` (pull request generator) | 1800 | 60 during development | 30 minutes makes the system appear broken during a demo |
| Argo CD application resync | 180 s | default | Fine for a single cluster |
| kubelet image pull backoff | exponential, capped | default | This is what resolves the image race |

Lowering the requeue interval increases GitHub API calls. On a single repository with a
personal access token, the default rate limit is not a practical constraint at 60-second
polling, but this should be re-checked if the interval is lowered further.

Phase 2 replaces polling with the ApplicationSet webhook receiver, which removes the latency
entirely at the cost of requiring inbound connectivity.

---

## 8. Data design

Two separate data concerns, often conflated:

**The platform's state.** Mayfly stores none. The set of environments that should exist is
derived from GitHub (open pull requests with a label). The set that does exist is derived from
Kubernetes (namespaces matching `pr-*`). Argo CD holds the mapping between them as Kubernetes
objects. There is no Mayfly database, no Mayfly API server and no Mayfly state file.

This is a deliberate design property, not an omission. **Any datastore added to the platform
would become a third source of truth that could disagree with the other two.**

**The demo application's data.** The FastAPI service needs a schema to be a realistic
workload. It is intentionally small — detailed in `docs/05-database-schema.md` — and exists to
give the environment something stateful to stand up, seed and tear down. Enlarging it would
add work without adding platform capability.

---

## 9. Failure modes in detail

### 9.1 Image not yet published (expected, high frequency)

**Cause.** The generator sees `head_sha` as soon as GitHub reports the pull request; the build
for that SHA may still be running.

**Symptom.** Pods in `pr-N` show `ErrImagePull`, then `ImagePullBackOff`.

**Resolution.** kubelet retries with exponential backoff and succeeds once the image is
published. No intervention required.

**Design position.** The MVP accepts this. It is visible, self-healing, and the alternative —
making Argo CD wait for the build — would couple the two paths and remove the convergence
property that justifies the architecture. It should be documented in the README so it is not
mistaken for a defect.

### 9.2 Orphaned namespace (the designed-for failure)

**Cause.** Argo CD, or the ApplicationSet controller, is not running when a pull request
closes. No event is replayed on restart for a pull request that no longer appears in the list.

**Symptom.** A `pr-*` namespace with no matching open pull request.

**Resolution.** None in the MVP. The reaper (FR-13) exists specifically for this and is the
strongest argument for promoting it from Should to Must.

### 9.3 Silent credential expiry

**Cause.** The GitHub personal access token used by the generator expires.

**Symptom.** New pull requests produce no environments. Nothing fails loudly. Existing
environments are unaffected, so the system looks healthy.

**Resolution.** None in the MVP. Phase 2 adds an alert on ApplicationSet controller errors.
This is the most dangerous failure mode in the design precisely because it is quiet.

### 9.4 Quota exhaustion

**Cause.** More concurrent previews than the node can schedule.

**Symptom.** Pods `Pending` with insufficient-resource events.

**Resolution.** Manual — close pull requests or remove labels. No admission-level cap in MVP
(decision D4).

### 9.5 Chart rendering failure

**Cause.** An invalid template or a missing required value.

**Symptom.** The Argo CD `Application` reports a `ComparisonError`; nothing is applied.

**Resolution.** Reproduce with `helm template` locally. Because nothing is applied, the
cluster is not left in a partial state.

---

## 10. Security design

### Threat model for the MVP

The MVP runs on a single-user local cluster with no inbound network path. The realistic threat
is **accidental credential disclosure through the repository**, not an external attacker.

| Control | MVP | Rationale |
| --- | --- | --- |
| No long-lived cloud keys in CI | Yes — workflow-scoped token only | NFR-07 |
| `.gitignore` excludes `.env`, `*.tfstate`, `*.tfvars` before the first commit | Yes | State files contain secrets in plaintext |
| Vulnerability gate before publication | Yes — Trivy, blocking | FR-07 |
| IaC policy scan | Yes — Checkov against the Terraform bootstrap configuration | Has real configuration to scan following decision D1 |
| Secrets in the cluster | Kubernetes `Secret` only | Base64, not encryption. Acceptable locally; not acceptable shared |
| NetworkPolicy between preview namespaces | **No** | Known gap — isolation is organisational, not enforced |
| TLS on preview URLs | **No** | Loopback only |
| Image signing and admission verification | **No** | Phase 4 |

### What would change on a shared cluster

Stating this is part of the design, because the gap list above is only defensible while the
cluster is local:

- Preview URLs behind an identity-aware proxy (FR-16)
- Default-deny NetworkPolicy per preview namespace
- Database credentials from a secrets manager rather than generated into the chart
- TLS via cert-manager with real DNS
- Signed images with an admission policy refusing unsigned ones

---

## 11. Design decisions recorded as ADRs

These will be written as separate files during the build. Listed here so the decisions are
visible in the foundation, not buried later.

| ADR | Decision | Principal reason |
| --- | --- | --- |
| 0001 | Kind rather than a managed cluster for the MVP | Same engineering problem, no recurring cost |
| 0002 | Helm rather than Kustomize | The generator passes values directly; overlays would reintroduce file generation |
| 0003 | The reaper is separate from Argo CD pruning | A cleanup mechanism must not share a failure mode with what it cleans up after |
| 0004 | Argo CD is installed outside Argo CD in the MVP | Self-management is correct but makes the first failure much harder to debug |
| 0005 | The platform stores no state of its own | A third source of truth could disagree with GitHub and Kubernetes |
| 0006 | Image tag is the full commit SHA; `latest` is never produced | Traceability (NFR-05) |
| 0007 | PostgreSQL pod per preview in the MVP, schema-per-preview in production | Simplicity now; the production design is recorded so the trade-off is deliberate |
| 0008 | Terraform bootstraps the local cluster rather than provisioning cloud resources | Keeps Terraform and Checkov meaningful at zero cost |

---

## 12. Design decisions, resolved

All six questions raised during Stage 1 review are now settled. Full reasoning is in
`Open-Questions.md`.

| ID | Question | Resolution |
| --- | --- | --- |
| D1 | What does Terraform manage? | Local bootstrap — Kubernetes and Helm providers install ingress-nginx and Argo CD into Kind. No cloud resources, no cost |
| D2 | Which registry? | GitHub Container Registry, using the workflow's own scoped token |
| D3 | How is the preview URL communicated? | The pipeline comments the predicted URL immediately, noting it becomes live shortly. Argo CD Notifications in phase 2 |
| D4 | Cap on concurrent previews? | Convention and documentation only. The arithmetic (roughly six on one Kind node) goes in the README |
| D5 | Reaper Must or Should? | Manual runbook plus an orphan-detection script in the MVP (FR-13a); automated CronJob in week two (FR-13b) |
| D6 | Database per preview? | One PostgreSQL pod per namespace in the MVP, with ADR 0007 recording that schema-per-preview on a shared instance is the correct production design |

---

## 13. Document dependencies

| Depends on | For |
| --- | --- |
| `PRD.md` | Requirements, priorities |
| `Architecture.md` | Component boundaries, technology rationale |

| Feeds | What it provides |
| --- | --- |
| `MVP-Tech-Doc.md` | Concrete values, naming contract |
| `docs/03-information-architecture.md` | Lifecycle states and flows |
| `docs/05-database-schema.md` | The position that the platform itself is stateless |
| `docs/06-api-contracts.md` | The position that the platform exposes no API |
| `docs/12-testing-strategy.md` | Failure modes to test |
