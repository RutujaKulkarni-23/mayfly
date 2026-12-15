# Mayfly — Product Requirements Document

**Status:** Draft, Stage 1 foundation
**Version:** 0.1
**Last updated:** 2026-12-15

> **Nothing in this document describes implemented software.** Mayfly does not exist yet.
> Every requirement below is a statement of intent for a seven-day MVP build.

> **Stage 1 artefact.** The canonical, decision-resolved product requirements live in
> `docs/01-product-requirements.md`. This document is retained as the foundation it was built
> from. Where the two differ, document 01 wins.

---

## 1. Product overview

Mayfly is a GitOps-driven platform that gives every eligible GitHub pull request its own
isolated, short-lived Kubernetes environment with a working URL, and removes that environment
automatically when the pull request closes.

The name describes the behaviour: a mayfly lives for a single day. Preview environments in
Mayfly are expected to live for hours, not weeks, and are treated as disposable by design.

Mayfly is a **platform**, not an application. The application it deploys (a small FastAPI
service backed by PostgreSQL) exists so that the platform has something real to manage. The
engineering value of the project is in the environment lifecycle, not in the demo service.

---

## 2. Problem statement

Reviewers approve code they have not seen running.

The usual way to run a branch before merge is to deploy it to a shared staging environment.
A shared environment holds one branch at a time, so teams queue for it, coordinate access in
chat, or merge first and verify afterwards. Each of those workarounds either costs
coordination time or moves verification to after the point where review could have caught a
problem.

The problem is not that deployment is hard. The problem is that **environments are scarce**,
and scarcity forces scheduling.

---

## 3. Problem validation assumptions

The following are **unvalidated assumptions**. They have not been tested against users,
surveys, or industry research, and no such research is cited anywhere in this document pack.
They are recorded here so they can be challenged rather than inherited silently.

| ID | Assumption | How it could be checked |
| --- | --- | --- |
| A1 | Teams of roughly 5–30 engineers share a single staging environment and experience contention for it | Ask three working engineers how their team tests a branch before merge |
| A2 | Contention causes reviewers to approve on the diff alone rather than wait | Same conversation; ask how often they run a branch before approving |
| A3 | A preview URL posted on the pull request would actually be clicked by reviewers | Cannot be checked without a real deployment and real users |
| A4 | Non-engineers (product, design) would use a preview link if given one | Cannot be checked pre-launch |
| A5 | The cost of running N concurrent preview environments is acceptable to the team | Measurable once resource quotas are set and concurrency is observed |

**A3 and A4 are the load-bearing assumptions.** If reviewers would not click the link, the
product has no value regardless of how well it is engineered. This is the single largest
product risk and it cannot be retired by building the MVP alone.

---

## 4. Target users and personas

### Persona 1 — Priya, the pull request author (primary)

Writes the change, wants a reviewer and a product manager to see it working before merge.
Comfortable with Git and Docker. Does not want to learn Kubernetes to share a link.

**Needs from Mayfly:** a URL she can paste into a conversation, within a few minutes of
opening the pull request, that reflects her latest commit.

### Persona 2 — Dev, the reviewer (primary)

Reads the diff and decides whether to approve. Wants to exercise the change against something
resembling real data. Has no interest in the platform at all.

**Needs from Mayfly:** one clickable link on the pull request. Nothing else. If using Mayfly
requires Dev to run a command, Mayfly has failed.

### Persona 3 — Sam, the platform engineer (secondary)

Owns the cluster, the chart template and the resource budget. Is accountable when a preview
environment destabilises the cluster or when environments accumulate.

**Needs from Mayfly:** bounded resource consumption per environment, visibility into how many
environments exist, and a reliable cleanup path that does not depend on anyone remembering.

### Non-persona — the administrator

The MVP has no administrative user, no admin UI and no role model. Cluster administration is
performed with `kubectl` by the platform engineer. An administrator persona is deliberately
**out of scope**; inventing one would imply a permissions system the MVP does not build.

---

## 5. User pain points

| Persona | Pain point | Mayfly's intended response |
| --- | --- | --- |
| Priya | Cannot show work in progress without taking staging | Environment per pull request, no coordination |
| Priya | Screenshots are a poor substitute for a running system | A real URL |
| Dev | Approving changes he has not executed | A link in the pull request he can click |
| Dev | Running a branch locally means checking out, building, seeding data | Nothing to install |
| Sam | Manual cleanup of forgotten environments | Automatic teardown on pull request close |
| Sam | One runaway environment degrading the cluster | Enforced quota per namespace |
| Sam | No answer to "what is running right now" | Namespace naming convention in MVP; metrics in a later phase |

---

## 6. Product vision

Seeing a change running should cost a reviewer one click, and should cost the platform team
nothing per pull request.

Environments are created by opening a pull request and destroyed by closing one. No human
stands in either path. The platform is not a service anyone requests from — it is a property
the repository has.

---

## 7. Product goals

| # | Goal | Measured by |
| --- | --- | --- |
| G1 | Remove the shared-staging queue as a coordination step | Number of manual steps between opening a pull request and having a URL reaches zero |
| G2 | Make environment creation fast enough to be useful during review | Time from labelling a pull request to a responding URL |
| G3 | Make environment destruction reliable | Number of namespaces outliving their pull request, measured over a week of use |
| G4 | Bound the blast radius of any single environment | A pod exceeding the namespace quota is rejected rather than scheduled |
| G5 | Make every deployed image traceable to a commit | Every running image tag resolves to exactly one commit SHA |

**G1, G4 and G5 are achievable and verifiable within the seven-day MVP.**
**G2 and G3 require the environment to be used over time and cannot be demonstrated on day 7.**

---

## 8. Functional requirements

Priority uses MoSCoW. Only **Must** items are in the seven-day MVP.

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-01 | A pull request carrying the label `preview` shall cause a preview environment to be created | Must |
| FR-02 | A pull request without the `preview` label shall not cause any environment to be created | Must |
| FR-03 | Each preview environment shall occupy its own Kubernetes namespace, named `pr-<number>` | Must |
| FR-04 | Each preview environment shall include one instance of the application and its own PostgreSQL instance | Must |
| FR-05 | Each preview environment shall be reachable at a hostname unique to its pull request | Must |
| FR-06 | Every commit pushed to a labelled pull request shall produce a container image tagged with that commit SHA | Must |
| FR-07 | The image build shall fail, and no image shall be published, if a vulnerability scan reports a finding at or above the configured severity | Must |
| FR-08 | Each preview namespace shall carry a resource quota limiting CPU, memory and pod count | Must |
| FR-09 | Closing or merging a pull request shall cause its preview environment to be removed | Must |
| FR-10 | The preview URL shall be made visible on the pull request | Should |
| FR-11 | Updating a labelled pull request shall update its existing environment rather than create a second one | Must |
| FR-12 | Each preview database shall be seeded with a known fixture set on creation | Should |
| FR-13a | A documented manual procedure and an orphan-detection script shall exist for removing preview namespaces whose pull request is closed | Must |
| FR-13b | A scheduled in-cluster process shall perform the same removal automatically | Should (week 2) |
| FR-14 | The platform shall expose a count of live preview environments | Could |
| FR-15 | Per-environment application logs shall be queryable without cluster access | Could |
| FR-16 | Preview URLs shall require authentication | Won't (MVP) |

---

## 9. Non-functional requirements

| ID | Category | Requirement | MVP target |
| --- | --- | --- | --- |
| NFR-01 | Latency | Time from labelling to a responding URL | Under 5 minutes; a stretch target of under 90 seconds depends on webhook rather than polling reconciliation |
| NFR-02 | Isolation | No preview environment can read or write another's database | Enforced by namespace separation and per-namespace credentials |
| NFR-03 | Capacity | The cluster shall remain schedulable at the documented concurrency ceiling | Roughly 6 previews on one Kind node, by convention and documentation only (decision D4) |
| NFR-04 | Reproducibility | The entire cluster and platform shall be rebuildable from the repository | Single documented command sequence, verified from a clean machine |
| NFR-05 | Traceability | Every running container maps to one commit | Image tag is the commit SHA; `latest` is never used |
| NFR-06 | Portability | The MVP runs on a single local Kind cluster on Windows via WSL2 | No cloud dependency required to run the platform |
| NFR-07 | Security | No long-lived cloud credentials in the repository or in CI | GitHub Actions uses its own scoped token for registry access |
| NFR-08 | Observability | A platform engineer can determine which environments exist | `kubectl get ns` in MVP; metrics are a later phase |
| NFR-09 | Recoverability | Cleanup does not depend solely on the GitOps controller being healthy | Satisfied only once FR-13 is built |

**NFR-09 is satisfied at a reduced level by FR-13a** (a documented procedure plus an orphan
detection script), with full automation deferred to FR-13b in week two. This resolves decision
D5; the inconsistency flagged during Stage 1 review is closed.

---

## 10. MVP scope

In scope for the seven-day build:

- One FastAPI application with one meaningful endpoint, a health endpoint and a PostgreSQL dependency
- One Helm chart that renders both a normal deployment and a preview deployment
- One GitHub Actions workflow: test, build, scan, publish by commit SHA
- One Argo CD installation on one local Kind cluster
- One Argo CD ApplicationSet using the pull request generator, filtered by label
- Namespace-per-pull-request creation and pruning
- Resource quota and limit range per preview namespace
- Ingress routing per environment using wildcard DNS
- Documentation: this pack, plus a README and architecture decision records

---

## 11. Out of scope

Explicitly excluded, with the reason stated so the exclusion reads as a decision:

| Excluded | Reason |
| --- | --- |
| Authentication on preview URLs | The MVP runs on a local cluster not reachable from any network |
| Multi-cluster or multi-cloud | One cluster is sufficient to demonstrate the lifecycle; more clusters add operational surface without adding insight |
| A web dashboard or frontend for the platform | The pull request is already the interface; a dashboard would duplicate it |
| Role-based access control | There is no second user role in the MVP |
| Managed Kubernetes (EKS or equivalent) | Adds recurring cost and cloud-specific debugging without changing the engineering problem |
| A second deployed application | Generalising the chart is valuable but is week-two work |
| AI or machine-learning features | No requirement in this product calls for one |
| A scoring or ranking engine | No requirement in this product calls for one; see `docs/08-scoring-engine-spec.md` |

---

## 12. Success metrics

Metrics are stated as things to **measure**, not as results. No target below has been achieved,
because nothing has been built.

| Metric | Definition | How measured |
| --- | --- | --- |
| Manual steps to a preview | Human actions between opening a pull request and having a URL | Counted by walking the flow |
| Provisioning latency | Seconds from label applied to first HTTP 200 from the preview URL | Timestamp difference, recorded manually during testing |
| Teardown reliability | Percentage of closed pull requests whose namespace is gone within 10 minutes | Count over a test set of at least 10 open-and-close cycles |
| Orphan count | Namespaces matching `pr-*` with no corresponding open pull request | Scripted check |
| Quota effectiveness | Whether an intentionally oversized pod is rejected | Single deliberate test |
| Scan gate effectiveness | Whether a deliberately vulnerable base image blocks publication | Single deliberate test |

---

## 13. Acceptance criteria

The MVP is accepted when all of the following are demonstrated on a recorded run:

1. Opening a pull request with the `preview` label results in a namespace `pr-<number>` appearing without human intervention.
2. The preview URL for that pull request returns the application's response, reflecting the branch's code and not `main`.
3. Pushing a further commit to the same pull request updates the same environment; no second namespace appears.
4. A pull request without the label produces no namespace.
5. `kubectl describe quota -n pr-<number>` shows a quota in force, and a pod requesting more than it allows is rejected with a readable reason.
6. A deliberately vulnerable base image causes the pipeline to fail before publishing.
7. Closing the pull request results in the namespace being removed.
8. The entire cluster can be deleted and rebuilt from the repository following only the README, and the above still holds.

---

## 14. Product risks

| ID | Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- | --- |
| R1 | Reviewers do not click the link, so the product delivers no value | Unknown | Fatal to product value | Cannot be mitigated by building; acknowledge as unvalidated (A3) |
| R2 | A single-node Kind cluster cannot hold enough concurrent previews to be realistic | High | Weakens the demonstration | Set and document a concurrency cap; size quotas against it |
| R3 | Image is not yet published when Argo CD first tries to deploy the commit | High | Transient failures that look like bugs | Accept and document the retry behaviour; see System Design |
| R4 | Pull request generator polling makes previews feel slow | High | Damages the demo | Lower the requeue interval during development; webhook as a stretch goal |
| R5 | Preview environments survive a controller outage and accumulate | Medium | Cluster fills; contradicts the product promise | FR-13 reaper; currently Should, arguably Must |
| R6 | Seven days at 2–3 hours is insufficient for the MVP plus this documentation pack | High | Incomplete MVP | See Open Questions; documentation time is not currently budgeted |
| R7 | Per-preview PostgreSQL is memory-hungry on one node | Medium | Low concurrency ceiling | Size the database container deliberately; shared-instance-with-schema-per-preview as a later design |

---

## 15. Future roadmap

Phases are ordered by dependency, not by date.

**Phase 2 — reliability (weeks 2–3)**
Reaper for orphaned environments (FR-13). Database seeding (FR-12). Webhook-driven
reconciliation. Prometheus and Grafana for environment count, age and resource use (FR-14).
Fluent Bit and Loki for per-environment logs (FR-15).

**Phase 3 — generalisation**
A second, deliberately different application (a worker with no HTTP endpoint) to prove the
chart does not assume ingress. Automated smoke tests run before the URL is published. Cost
estimate per environment.

**Phase 4 — production shape**
Shared cluster with an identity-aware proxy in front of previews (FR-16). Shared PostgreSQL
with a schema per preview instead of a database pod per preview. Migration from Kind to a
managed cluster, with the cost comparison documented.

---

## 16. Document dependencies

| This document feeds | Which depends on it for |
| --- | --- |
| `02-user-stories-and-acceptance-criteria.md` | FR identifiers, personas, acceptance criteria |
| `04-system-architecture.md` | Functional and non-functional requirements |
| `09-engineering-scope-definition.md` | MoSCoW priorities, out-of-scope list |
| `12-testing-strategy.md` | Acceptance criteria, success metrics |

This document depends on nothing. It is the root of the pack.
