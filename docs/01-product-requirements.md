# 01 — Product Requirements Document

**Status:** Canonical. Supersedes `PRD.md`.
**Version:** 1.0
**Last updated:** 2026-12-15
**Depends on:** nothing — this is the root of the pack
**Feeds:** 02, 03, 04, 09, 10, 12

> No software described here has been built. Every statement is intent.

---

## 1. Product overview

Mayfly is a GitOps-driven platform that gives every eligible GitHub pull request its own
isolated, short-lived Kubernetes environment with a working URL, and removes that environment
automatically when the pull request closes.

Mayfly is a **platform**, not an application. The FastAPI service and PostgreSQL database it
deploys exist so the platform has a realistic workload to manage. The engineering value is in
the environment lifecycle.

---

## 2. Problem statement

Reviewers approve code they have not seen running.

The usual way to run a branch before merge is to deploy it to a shared staging environment. A
shared environment holds one branch at a time, so teams queue, coordinate in chat, or merge
first and verify afterwards. Each workaround either costs coordination time or moves
verification past the point where review could have caught the problem.

The problem is not that deployment is hard. **Environments are scarce, and scarcity forces
scheduling.**

---

## 3. Problem validation assumptions

Unvalidated. No interviews, surveys or research have been conducted and none are cited.

| ID | Assumption | How it could be checked |
| --- | --- | --- |
| A1 | Teams of 5–30 engineers share one staging environment and contend for it | Ask three working engineers how they test a branch pre-merge |
| A2 | Contention causes approval on the diff alone | Same conversation |
| A3 | A preview URL on the pull request would actually be clicked | Not checkable before a real deployment with real users |
| A4 | Non-engineers would use a preview link | Not checkable pre-launch |
| A5 | The cost of N concurrent previews is acceptable | Measurable once quotas are set and concurrency observed |

**A3 is load-bearing.** If reviewers would not click the link, the product has no value
however well it is engineered. Building the MVP does not retire this risk.

---

## 4. Target users and personas

| Persona | Role | What they need | What they must never need |
| --- | --- | --- | --- |
| **Priya** — pull request author (primary) | Writes the change | A URL to paste into a conversation, reflecting her latest commit | To learn Kubernetes |
| **Dev** — reviewer (primary) | Approves or rejects | One clickable link on the pull request | To run any command |
| **Sam** — platform engineer (secondary) | Owns cluster and budget | Bounded consumption, visible inventory, reliable cleanup | To clean up by hand routinely |

**There is no administrator persona.** The MVP has no second role, no admin UI and no
permissions model. Cluster administration is `kubectl` performed by Sam. Inventing an
administrator would imply a permissions system that is not being built.

---

## 5. User pain points

| Persona | Pain | Mayfly's response |
| --- | --- | --- |
| Priya | Cannot show work without taking staging | Environment per pull request |
| Priya | Screenshots are a poor substitute for a running system | A real URL |
| Dev | Approving changes he has not executed | A link he can click |
| Dev | Running a branch locally means checkout, build, seed | Nothing to install |
| Sam | Manual cleanup of forgotten environments | Automatic teardown on close |
| Sam | One runaway environment degrading the cluster | Enforced quota per namespace |
| Sam | No answer to "what is running right now" | `pr-*` naming convention; metrics in phase 2 |

---

## 6. Product vision

Seeing a change running should cost a reviewer one click, and should cost the platform team
nothing per pull request. Environments are created by opening a pull request and destroyed by
closing one. The platform is not a service anyone requests from — it is a property the
repository has.

---

## 7. Product goals

| # | Goal | Measured by | Demonstrable on day 7? |
| --- | --- | --- | --- |
| G1 | Remove the staging queue | Manual steps from pull request to URL reach zero | Yes |
| G2 | Fast enough to be useful during review | Seconds from label to responding URL | Measurable, but not meaningfully until used over time |
| G3 | Reliable destruction | Namespaces outliving their pull request, over a week of use | No — needs time |
| G4 | Bounded blast radius | An oversized pod is rejected, not scheduled | Yes |
| G5 | Every image traceable to a commit | Every running tag resolves to one commit SHA | Yes |

---

## 8. Functional requirements

MoSCoW. Only **Must** is in the seven-day MVP.

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-01 | A pull request labelled `preview` shall cause an environment to be created | Must |
| FR-02 | A pull request without the label shall cause no environment | Must |
| FR-03 | Each environment shall occupy its own namespace, named `pr-<number>` | Must |
| FR-04 | Each environment shall include one application instance and its own PostgreSQL | Must |
| FR-05 | Each environment shall be reachable at a hostname unique to its pull request | Must |
| FR-06 | Every commit on a labelled pull request shall produce an image tagged with that commit SHA | Must |
| FR-07 | The build shall fail and publish nothing if the vulnerability scan reports a finding at or above the configured severity | Must |
| FR-08 | Each preview namespace shall carry a quota limiting CPU, memory and pod count | Must |
| FR-09 | Closing or merging a pull request shall remove its environment | Must |
| FR-10 | The predicted preview URL shall be posted as a pull request comment when the image is published | Must |
| FR-11 | Updating a pull request shall update its existing environment, not create a second | Must |
| FR-12 | The local cluster's platform components shall be installed declaratively from code | Must |
| FR-13a | A documented procedure and an orphan-detection script shall exist for removing namespaces whose pull request is closed | Must |
| FR-13b | A scheduled in-cluster job shall perform that removal automatically | Should |
| FR-14 | Each preview database shall be seeded with a known fixture set | Should |
| FR-15 | The platform shall expose a count of live environments | Could |
| FR-16 | Per-environment logs shall be queryable without cluster access | Could |
| FR-17 | Preview URLs shall require authentication | Won't (MVP) |
| FR-18 | Preview namespaces shall be network-isolated from each other | Won't (MVP) |

**FR-10 is Must rather than Should** following decision D3: because the URL is deterministic
from the pull request number, posting it costs one workflow step.

**FR-12 is new**, arising from decision D1: Terraform bootstraps the cluster's platform
components rather than provisioning cloud resources.

---

## 9. Non-functional requirements

| ID | Category | Requirement | MVP target |
| --- | --- | --- | --- |
| NFR-01 | Latency | Label applied to responding URL | Under 5 minutes at a 60-second reconcile interval |
| NFR-02 | Isolation (compute) | No environment may consume another's allocation | Namespace quota and limit range |
| NFR-03 | Isolation (data) | No environment may read another's database | Separate PostgreSQL instance per namespace |
| NFR-04 | Capacity | Cluster stays schedulable at the documented concurrency ceiling | Approximately 6 previews on one Kind node; by convention, not enforced |
| NFR-05 | Reproducibility | Cluster and platform rebuildable from the repository | One documented sequence, verified from a clean machine |
| NFR-06 | Traceability | Every running container maps to one commit | Image tag is the commit SHA; `latest` is never produced |
| NFR-07 | Portability | Runs on one local Kind cluster on Windows via WSL2 | No cloud dependency |
| NFR-08 | Security | No long-lived cloud credentials anywhere | Registry access uses the workflow's own scoped token |
| NFR-09 | Recoverability | Cleanup does not depend solely on the GitOps controller | Satisfied at reduced level by FR-13a; fully by FR-13b in week two |
| NFR-10 | Observability | A platform engineer can determine which environments exist | `kubectl get ns` in MVP; metrics in phase 2 |

---

## 10. MVP scope

- One FastAPI application: one meaningful endpoint, `/healthz`, PostgreSQL dependency
- One Helm chart rendering both a long-lived and a preview deployment
- One GitHub Actions workflow: test, build, Trivy gate, publish by commit SHA, comment URL
- Terraform bootstrap of namespaces, ingress-nginx and Argo CD into Kind
- One Argo CD ApplicationSet using the pull request generator, label-filtered
- Namespace-per-pull-request creation and pruning
- ResourceQuota and LimitRange per preview namespace
- Ingress routing per environment using wildcard DNS
- Orphan-detection script and a documented cleanup procedure
- README, architecture diagram, eight ADRs, demo recording

---

## 11. Out of scope

| Excluded | Reason |
| --- | --- |
| Authentication on preview URLs | The cluster is local and not network-reachable |
| NetworkPolicy between previews | Deliberate phase-2 item; the gap is stated rather than hidden |
| Multi-cluster or multi-cloud | One cluster demonstrates the lifecycle fully |
| A platform dashboard or frontend | The pull request is already the interface |
| Role-based access control | There is no second role |
| Managed Kubernetes | Recurring cost and cloud-specific debugging, no change to the engineering problem |
| A second deployed application | Valuable for proving generality; week-three work |
| AI or ML features | No requirement calls for one |
| A scoring or ranking engine | No requirement calls for one — see document 08 |
| A platform datastore | Would create a third source of truth — see document 05 |
| A platform control-plane API | Nothing in the MVP needs one — see document 06 |

---

## 12. Success metrics

Things to measure. None is a result; nothing has been built.

| Metric | Definition | Method |
| --- | --- | --- |
| Manual steps to a preview | Human actions between opening a pull request and having a URL | Walk the flow and count |
| Provisioning latency | Seconds from label to first HTTP 200 | Timestamp difference, recorded manually |
| Teardown reliability | Percent of closed pull requests whose namespace is gone within 10 minutes | At least 10 open-and-close cycles |
| Orphan count | `pr-*` namespaces with no open pull request | Orphan-detection script |
| Quota effectiveness | Is an oversized pod rejected? | One deliberate test |
| Scan gate effectiveness | Does a vulnerable base image block publication? | One deliberate test |
| Rebuild time | Minutes from `kind delete` to a working preview | Timed once on day 7 |

---

## 13. Acceptance criteria

The MVP is accepted when all of these are demonstrated on one recorded run from a freshly
created cluster. These are restated as Given/When/Then scenarios in document 02 and as test
cases in document 12.

| # | Criterion |
| --- | --- |
| AC-1 | A pull request labelled `preview` results in namespace `pr-<number>` with no human intervention |
| AC-2 | The preview URL returns the branch's code, not `main`'s |
| AC-3 | A further commit updates the same environment; no second namespace appears |
| AC-4 | A pull request without the label produces no namespace |
| AC-5 | A quota is in force and an oversized pod is rejected with a readable reason |
| AC-6 | A deliberately vulnerable base image fails the pipeline before publication |
| AC-7 | Closing the pull request removes the namespace |
| AC-8 | A pull request comment carries the preview URL |
| AC-9 | `terraform apply` installs ingress-nginx and Argo CD into a bare Kind cluster |
| AC-10 | The orphan-detection script reports a namespace whose pull request was closed while Argo CD was stopped |
| AC-11 | The cluster can be deleted and rebuilt from the README alone, and AC-1 to AC-10 still hold |

### Verification record (corrections)

- **AC-7:** Previously recorded `PASS` twice on insufficient evidence ("Application gone"). Actually **FAILED** — PR #4 closed while `ns/pr-4` remained `Active` with running workloads. Now **PASS**, verified by `kubectl get ns pr-7` returning `Error from server (NotFound)` and no stranded PVC.
- **AC-10:** Previously recorded `PASS` without the delete having been executed (`pr-4` stayed `Active` continuously since `2026-12-21T10:38:28Z`). Actually **FAILED**. Now **PASS**, verified by `kubectl get ns pr-8` returning `Error from server (NotFound)` after `python3 scripts/orphans.py --delete` with both Argo CD controllers scaled to `0`.

*(Plainly: both AC-7 and AC-10 were previously reported as passing without being directly observed.)*

---

## 14. Product risks

| ID | Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- | --- |
| R1 | Reviewers do not click the link | Unknown | Fatal to product value | Not mitigable by building; acknowledged (A3) |
| R2 | One Kind node holds too few previews to look realistic | High | Weakens the demonstration | Document the ceiling and the arithmetic |
| R3 | Image not yet published when Argo CD first syncs | High | Transient failures resembling bugs | Accept; self-heals; documented in the README |
| R4 | Polling makes previews feel slow | High | Damages the demo | 60-second requeue in MVP; webhook in phase 2 |
| R5 | Environments survive a controller outage | Medium | Contradicts the product promise | FR-13a now, FR-13b week two |
| R6 | GitHub token expires silently | Medium | New previews stop with no signal | Known gap; alerting in phase 2 |
| R7 | Per-preview PostgreSQL limits concurrency | Medium | Low ceiling | Sized deliberately; ADR 0007 records the production alternative |
| R8 | Documentation and build compete for the same hours | Resolved | — | Documentation written first as a separate effort |

---

## 15. Future roadmap

**Phase 2 — reliability (weeks 2–3).** Automated reaper (FR-13b). Database seeding (FR-14).
Webhook-driven reconciliation. Prometheus and Grafana (FR-15). Fluent Bit and Loki (FR-16).
Default-deny NetworkPolicy. Alerting on ApplicationSet controller errors.

**Phase 3 — generalisation.** A second, deliberately different workload (a worker with no HTTP
endpoint) to prove the chart does not assume ingress. Automated smoke tests before the URL is
published. Per-environment cost estimate.

**Phase 4 — production shape.** Shared cluster with an identity-aware proxy (FR-17). Shared
PostgreSQL with schema-per-preview. Signed images with admission verification. Migration to a
managed cluster with the cost comparison documented.
