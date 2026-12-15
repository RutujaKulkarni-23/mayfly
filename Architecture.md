# Mayfly — Architecture

**Status:** Draft, Stage 1 foundation
**Version:** 0.1
**Last updated:** 2026-12-15
**Depends on:** `PRD.md`

> This document describes a design that has not been built. No component described here exists.

> **Stage 1 artefact.** The canonical, decision-resolved architecture lives in
> `docs/04-system-architecture.md`. Where the two differ, document 04 wins.

---

## 1. Architecture overview

Mayfly is built from components that already exist. Almost nothing here is custom code. The
engineering content of the project is the **composition** — choosing which component owns
which decision, and designing the boundaries between them.

The system has two paths that begin at the same event and converge on one namespace:

- **The build path** turns a commit into a scanned, immutably tagged container image.
- **The deploy path** turns an *open labelled pull request* into a running environment.

These two paths are deliberately decoupled. The build path does not deploy anything. The
deploy path does not build anything. They meet only at the image tag, which both sides derive
independently from the commit SHA.

```mermaid
flowchart TB
    DEV["Developer"] -->|opens PR, adds preview label| PR["GitHub pull request"]

    PR -->|push event| GHA["GitHub Actions<br/>test, build, Trivy scan"]
    GHA -->|publishes image tagged with commit SHA| REG[("Container registry")]

    PR -->|polled or webhook| AS["Argo CD ApplicationSet<br/>pull request generator"]
    AS -->|renders one Application per open labelled PR| ARGO["Argo CD"]
    ARGO -->|applies Helm chart| NS["Namespace pr-N<br/>app + PostgreSQL + quota"]

    REG -.->|image pulled by kubelet| NS
    NS --> ING["ingress-nginx<br/>pr-N.127.0.0.1.nip.io"]
    ING --> REV["Reviewer"]

    PR -->|closed or merged| AS
    AS -->|Application removed| ARGO
    ARGO -->|prunes namespace| NS

    REAP["Reaper CronJob<br/>phase 2"] -.->|deletes orphans past TTL| NS
```

**Why the two paths are separate.** If the pipeline deployed directly, then the cluster's
state would be whatever the last pipeline run happened to do. Because the ApplicationSet
derives the desired set of environments from the current list of open pull requests, the
cluster converges on the correct state even if individual pipeline runs failed, were skipped,
or ran out of order. This is the core architectural property of the system and the reason
Argo CD is not optional.

---

## 2. Component responsibilities

Each component owns exactly one decision. If two components could answer the same question,
the design is wrong.

| Component | The one question it answers | Explicitly not responsible for |
| --- | --- | --- |
| GitHub pull request | Should an environment exist? (label present, PR open) | Anything about how it is deployed |
| GitHub Actions | Is this commit safe and buildable, and what is its image? | Whether or where it is deployed |
| Trivy | Does this image carry an unacceptable vulnerability? | Fixing it |
| Container registry | Where does the artefact for commit X live? | Lifecycle of environments |
| Argo CD ApplicationSet | Which environments should exist right now? | What is inside them |
| Argo CD | Does the cluster match the declared state? | Deciding what the declared state is |
| Helm chart | What Kubernetes objects make up one environment? | When one is created |
| ResourceQuota / LimitRange | How much may one environment consume? | Anything else |
| ingress-nginx | Which hostname reaches which namespace? | TLS in MVP, authentication in MVP |
| PostgreSQL (per namespace) | Where does this environment's data live? | Data shared with other environments |
| Reaper (phase 2) | Which namespaces should no longer exist? | Normal teardown, which Argo CD owns |

---

## 3. System boundaries

```mermaid
flowchart LR
    subgraph EXT["External — not operated by Mayfly"]
        GH["GitHub: repo, PRs, Actions runners"]
        REG[("Container registry")]
    end

    subgraph LOCAL["Developer machine — Windows + WSL2"]
        subgraph CLUSTER["Kind cluster — operated by Mayfly"]
            ARGOCD["argocd namespace"]
            INGRESS["ingress-nginx namespace"]
            PREVIEWS["pr-* namespaces"]
        end
    end

    GH -->|HTTPS, read: PR list| ARGOCD
    GH -->|HTTPS, read: manifests| ARGOCD
    REG -.->|image pull| PREVIEWS
    ARGOCD --> PREVIEWS
    INGRESS --> PREVIEWS
```

**Trust boundary.** The cluster reaches out to GitHub; GitHub never reaches into the cluster.
This matters: the MVP needs no inbound connectivity, no port forwarding and no public
endpoint. It is also why the pull request generator polls by default, and why moving to
webhooks in phase 2 means accepting inbound traffic and the exposure that comes with it.

**Everything inside `CLUSTER` is disposable.** The cluster can be deleted and recreated from
the repository. Nothing of value lives only in the cluster.

---

## 4. GitHub integration

Mayfly reads three things from GitHub and writes one.

| Direction | What | Mechanism | Credential |
| --- | --- | --- | --- |
| Read | The list of open pull requests and their labels | Argo CD pull request generator, GitHub REST API | Personal access token stored as a Kubernetes secret |
| Read | Repository manifests and the Helm chart | Argo CD repository source | Public repository, no credential in MVP |
| Read | Source code to build | GitHub Actions checkout | Workflow-scoped token |
| Write | The preview URL as a pull request comment | GitHub Actions | Workflow-scoped token with `pull-requests: write` |

The label `preview` is the single control the developer has. It is deliberately opt-in rather
than automatic: not every pull request needs an environment, and a cluster that builds one for
every documentation typo will exhaust itself.

---

## 5. GitHub Actions pipeline

Triggered on `pull_request` events and on pushes to the pull request branch.

```mermaid
flowchart LR
    A["Checkout"] --> B["Install dependencies"]
    B --> C["Run tests"]
    C --> D["Build image<br/>tag = commit SHA"]
    D --> E["Trivy scan"]
    E -->|findings at or above threshold| F["Fail — nothing published"]
    E -->|clean| G["Push to registry"]
    G --> H["Comment preview URL on PR"]
```

The scan sits **between** build and push, not after push. An image that fails the scan is
never published, so no pull of that tag can ever succeed. If the scan ran after publication,
a failing scan would be advisory rather than preventive.

**Resolved (decision D3).** Step H posts the *predicted* URL, which is deterministic from the
pull request number, together with a line stating that the environment becomes available
shortly. The pipeline does not wait for Argo CD and the two paths stay decoupled. Argo CD
Notifications replaces this with a health-triggered comment in phase 2.

---

## 6. Container image lifecycle

| Stage | Tag | Lifetime |
| --- | --- | --- |
| Built in CI | `<registry>/mayfly-api:<commit-sha>` | Permanent until manually removed |
| Pulled by a preview namespace | same | For the life of the environment |
| Superseded by a new commit | previous SHA remains in the registry, unreferenced | Untagged cleanup is out of MVP scope |

**`latest` is never produced.** A mutable tag would break the guarantee that a running
container maps to exactly one commit (NFR-05), and would make it possible for two environments
pulling "the same" tag to run different code.

---

## 7. Argo CD architecture

Two Argo CD objects, with different jobs:

**The `ApplicationSet`** holds the generator. It asks GitHub for open pull requests carrying
the `preview` label and renders one `Application` per result, substituting the pull request
number and head SHA into a template.

**Each generated `Application`** points at the Helm chart in the repository, with values
overridden for that pull request: namespace, image tag, hostname.

```mermaid
flowchart TB
    AS["ApplicationSet<br/>generator: pullRequest<br/>filter: label = preview"]
    AS --> A1["Application preview-pr-41<br/>ns: pr-41, tag: abc123"]
    AS --> A2["Application preview-pr-42<br/>ns: pr-42, tag: def456"]
    A1 --> N1["Namespace pr-41"]
    A2 --> N2["Namespace pr-42"]
```

**Bootstrap decision.** Argo CD itself is installed once, outside Argo CD, as a documented
setup step. Argo CD does not manage its own installation in the MVP. This is a deliberate
simplification: self-management is a real pattern but it makes the first failure of the week
much harder to debug for a beginner. The decision is recorded as an ADR.

**Reconciliation interval.** The pull request generator polls GitHub on an interval controlled
by `requeueAfterSeconds`, which defaults to 30 minutes — far too slow to demonstrate. The MVP
lowers it; phase 2 replaces polling with a webhook. See
[the Argo CD pull request generator documentation](https://argo-cd.readthedocs.io/en/latest/operator-manual/applicationset/Generators-Pull-Request/).

---

## 8. Kubernetes namespace lifecycle

```mermaid
stateDiagram-v2
    [*] --> Absent
    Absent --> Creating: PR opened with preview label
    Creating --> Running: Helm release healthy
    Creating --> Failing: image not yet published, or chart error
    Failing --> Running: retry succeeds after image appears
    Running --> Updating: new commit pushed to PR
    Updating --> Running
    Running --> Terminating: PR closed or merged
    Failing --> Terminating: PR closed or merged
    Terminating --> Absent
    Running --> Orphaned: controller unavailable when PR closed
    Orphaned --> Absent: reaper, phase 2
```

The `Orphaned` state is the reason the reaper exists. Argo CD prunes only while Argo CD is
running. Any cleanup mechanism that shares a failure mode with the thing it cleans up after is
incomplete.

---

## 9. Helm deployment process

One chart renders both a long-lived deployment and a preview. The difference is entirely in
values.

| Value | Long-lived | Preview |
| --- | --- | --- |
| `namespace` | `demo` | `pr-<number>` |
| `image.tag` | release tag | commit SHA |
| `ingress.host` | fixed hostname | `pr-<number>.<wildcard domain>` |
| `postgres.enabled` | `true` | `true` in MVP |
| `resourceQuota.enabled` | `false` | `true` |

Keeping one chart rather than two matters: a preview that is rendered from a different chart
than production is not a preview of production.

---

## 10. Ingress and DNS

Each environment needs a distinct hostname, and no DNS server is available locally.

Mayfly uses **wildcard DNS resolvers** of the `nip.io` / `sslip.io` family, which resolve any
hostname containing an embedded IP address back to that address. `pr-42.127.0.0.1.nip.io`
therefore resolves to the loopback address with no configuration, no `hosts` file editing and
no DNS server.

The Kind cluster is created with host port mappings for 80 and 443 so that ingress-nginx is
reachable from the host browser.

**TLS is not configured in the MVP.** Preview URLs are plain HTTP on loopback. On a shared
cluster this would be unacceptable; on loopback it is a reasonable trade and is recorded as
such.

---

## 11. Pull request cleanup process

Two independent mechanisms, deliberately not sharing a failure mode:

**Primary — Argo CD pruning.** When a pull request closes, the generator stops producing its
`Application`. Argo CD removes the `Application` and, with pruning enabled, the resources it
owned, including the namespace.

**Secondary — the reaper (phase 2).** A scheduled job inside the cluster that lists `pr-*`
namespaces, asks GitHub whether each corresponding pull request is still open, and deletes
those that are not, plus any namespace older than a maximum age. Dry-run by default.

The reaper is not redundancy for its own sake. It exists specifically for the case where Argo
CD was down at the moment a pull request closed — the exact circumstance in which the primary
mechanism cannot work.

---

## 12. Security boundaries

| Boundary | MVP position | Rationale and gap |
| --- | --- | --- |
| Registry credentials | GitHub Actions' own scoped token | No long-lived secret in the repository (NFR-07) |
| GitHub token in cluster | Kubernetes secret, read-only scope, used only by the generator | A Kubernetes secret is base64, not encryption; acceptable on a local single-user cluster, not acceptable on a shared one |
| Database credentials | Generated per namespace by the chart | Not managed by a secrets manager in the MVP; a known gap |
| Preview URL access | None — open on loopback | Acceptable only because the cluster is not network-reachable (FR-16 is Won't for MVP) |
| Image provenance | Tag equals commit SHA | Images are not signed; admission does not verify provenance. A phase-4 concern |
| Cross-environment access | Namespace separation only | No NetworkPolicy in MVP; a pod in `pr-41` could reach a service in `pr-42` by DNS. Recorded as a gap |

**The NetworkPolicy gap is the most significant one** and the honest statement is that MVP
isolation is organisational, not enforced at the network layer.

---

## 13. Failure handling

| Failure | Detection | Behaviour | MVP response |
| --- | --- | --- | --- |
| Image not yet published when Argo CD syncs | `ImagePullBackOff` | kubelet retries with backoff; resolves itself once the build completes | Accept; document the expected transient state |
| Build fails | Pipeline red | No image published; the environment stays on the previous commit or fails to start | Accept; the pull request shows the failure |
| Scan fails | Pipeline red | No image published | Intended behaviour, not a failure of the system |
| Chart renders invalid manifests | Argo CD `Application` shows an error condition | Nothing is applied | Reproduce locally with `helm template` |
| Quota exceeded | Pod rejected; event on the ReplicaSet | Environment does not start | Intended behaviour; the reason is readable in events |
| GitHub token expired | Generator stops producing Applications | No new environments, **silently** | Known gap — no alerting in MVP. Phase 2 |
| Argo CD down when a PR closes | None in MVP | Namespace orphaned | Reaper, phase 2 (FR-13) |
| Cluster lost | Obvious | Everything gone | Acceptable; rebuild from the repository (NFR-04) |

The two rows reading "Phase 2" are the MVP's real weaknesses, and both concern things failing
quietly rather than loudly.

---

## 14. Technology selection rationale

| Technology | Why this one | What was considered instead |
| --- | --- | --- |
| Kind | Free, disposable, rebuildable in a minute; the lifecycle problem is identical to a managed cluster | EKS — adds roughly $73/month for the control plane plus IAM and VPC debugging that teaches cloud, not platform engineering |
| Argo CD ApplicationSet | The pull request generator is a first-class feature; building it otherwise means writing a reconciler | A webhook-driven script — simpler at first, but a one-shot action cannot catch up after downtime |
| Helm | Three values differ per environment and the generator can pass them directly | Kustomize — needs a generated overlay per pull request, which reintroduces file generation |
| ingress-nginx | Well documented on Kind; host port mapping is a known pattern | Traefik, Gateway API — fine choices; ingress-nginx has the most beginner-accessible material |
| FastAPI + PostgreSQL | A small app with a real dependency, so the environment has something non-trivial to stand up | A static page — would make the platform meaningless |
| Trivy | Single binary, runs in CI, exits non-zero on findings so it can gate | Snyk, Grype — comparable; Trivy needs no account |
| Checkov | Policy scanning for the Terraform bootstrap configuration in CI | tfsec — comparable. Now has real configuration to scan following decision D1 |
| Terraform | **Resolved (D1): local bootstrap.** Terraform's Kubernetes and Helm providers create namespaces and install ingress-nginx and Argo CD into Kind. Real state, real providers, no cloud cost | AWS ECR provisioning — rejected for week one: adds IAM, credentials and a bill without changing the engineering problem |
| Wildcard DNS (`nip.io`) | Per-environment hostnames with zero DNS configuration | `/etc/hosts` editing — does not scale and breaks the "no setup" promise |

---

## 15. Document dependencies

| Depends on | For |
| --- | --- |
| `PRD.md` | Functional and non-functional requirements |

| Feeds | What it provides |
| --- | --- |
| `System-Design.md` | Component boundaries, lifecycle states |
| `MVP-Tech-Doc.md` | Technology choices and their rationale |
| `docs/04-system-architecture.md` | The entire structure, expanded |
| `docs/07-monorepo-structure.md` | Which components exist, hence which directories |
