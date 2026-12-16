# 04 — System Architecture

**Status:** Canonical. Supersedes `Architecture.md` and `System-Design.md`.
**Version:** 1.0
**Last updated:** 2026-12-15
**Depends on:** 01 (requirements), 03 (logical structure)
**Feeds:** 05, 06, 07, 09, 11, 12

> Design intent. Nothing here has been built. Concrete values are proposed defaults chosen to
> be reasonable and revisable, not measured optima.

---

## 1. Architecture overview

Mayfly composes existing components. Almost nothing is custom code; the engineering content is
the composition — which component owns which decision, and what the boundaries between them
are.

Two paths begin at the same event and converge on one namespace. **The build path** turns a
commit into a scanned, immutably tagged image. **The deploy path** turns an open labelled pull
request into a running environment. They are deliberately decoupled and meet only at the image
tag, which both derive independently from the commit SHA.

```mermaid
flowchart TB
    DEV["Developer"] -->|opens PR, adds preview label| PR["GitHub pull request"]

    PR -->|push event| GHA["GitHub Actions<br/>test, build, Trivy gate"]
    GHA -->|publish image tagged with commit SHA| REG[("GitHub Container Registry")]
    GHA -->|comment predicted URL| PR

    PR -->|polled every 60s| AS["Argo CD ApplicationSet<br/>pull request generator"]
    AS -->|one Application per open labelled PR| ARGO["Argo CD"]
    ARGO -->|apply Helm chart| NS["Namespace pr-N<br/>app + PostgreSQL + quota"]

    REG -.->|image pull| NS
    NS --> ING["ingress-nginx<br/>pr-N.127-0-0-1.sslip.io"]
    ING --> REV["Reviewer"]

    PR -->|closed, merged, or label removed| AS
    AS -->|Application removed| ARGO
    ARGO -->|prune namespace| NS

    TF["Terraform bootstrap"] -.->|installs once| ARGO
    TF -.->|installs once| ING
    SCRIPT["Orphan detector"] -.->|reports, MVP| NS
```

**Why decoupled.** If the pipeline deployed directly, cluster state would be whatever the last
pipeline run happened to do. Because the ApplicationSet derives the desired set of
environments from the *current* list of open pull requests, the cluster converges on the
correct state even when individual runs fail, are skipped, or complete out of order. This
convergence property is the architectural justification for Argo CD and is the reason the
image-availability race in section 13 is acceptable rather than a defect.

---

## 2. Component responsibilities

Each component answers exactly one question. If two could answer the same question, the design
is wrong.

| Component | The one question it answers | Not responsible for |
| --- | --- | --- |
| GitHub pull request | Should an environment exist? | How it is deployed |
| GitHub Actions | Is this commit safe and buildable, and what is its image? | Whether or where it is deployed |
| Trivy | Does this image carry an unacceptable vulnerability? | Fixing it |
| GitHub Container Registry | Where is the artefact for commit X? | Environment lifecycle |
| ApplicationSet generator | Which environments should exist now? | What is inside them |
| Argo CD | Does the cluster match the declared state? | Deciding what that state is |
| Helm chart | What objects make up one environment? | When one is created |
| ResourceQuota / LimitRange | How much may one environment consume? | Anything else |
| ingress-nginx | Which hostname reaches which namespace? | TLS or authentication in the MVP |
| PostgreSQL per namespace | Where does this environment's data live? | Data shared across environments |
| Terraform | What platform components must exist in the cluster? | Anything per-environment |
| Orphan detector | Which namespaces should no longer exist? | Normal teardown, which Argo CD owns |

---

## 3. System boundaries

```mermaid
flowchart LR
    subgraph EXT["External — not operated by Mayfly"]
        GH["GitHub: repo, PRs, Actions runners"]
        REG[("ghcr.io")]
    end

    subgraph LOCAL["Developer machine — Windows + WSL2"]
        subgraph CLUSTER["Kind cluster — operated by Mayfly"]
            ARGOCD["argocd namespace"]
            INGRESS["ingress-nginx namespace"]
            PREVIEWS["pr-* namespaces"]
        end
    end

    GH -->|HTTPS, read PR list| ARGOCD
    GH -->|HTTPS, read manifests| ARGOCD
    REG -.->|image pull| PREVIEWS
    ARGOCD --> PREVIEWS
    INGRESS --> PREVIEWS
```

**Trust boundary.** The cluster reaches out to GitHub; GitHub never reaches in. The MVP needs
no inbound connectivity, no port forwarding and no public endpoint. This is also why the
generator polls, and why phase 2's webhook introduces an exposure question that does not exist
today.

Everything inside `CLUSTER` is disposable. Nothing of value lives only in the cluster.

---

## 4. GitHub integration

| Direction | What | Mechanism | Credential |
| --- | --- | --- | --- |
| Read | Open pull requests and their labels | Generator, GitHub REST API | Read-only PAT in a Kubernetes secret |
| Read | Manifests and the chart | Argo CD repository source | None — public repository |
| Read | Source to build | Actions checkout | Workflow token |
| Write | Preview URL comment | Actions | Workflow token, `pull-requests: write` |
| Write | Image | Actions | Workflow token, `packages: write` |

The `preview` label is the single control a developer has. Opt-in rather than automatic: a
cluster that builds an environment for every documentation typo exhausts itself.

---

## 5. GitHub Actions pipeline

```mermaid
flowchart LR
    A["Checkout"] --> B["Install deps"] --> C["pytest"]
    C --> D["Build image<br/>tag = full commit SHA"]
    D --> E["Trivy scan"]
    E -->|CRITICAL or HIGH| F["Fail — nothing published"]
    E -->|clean| G["Push to ghcr.io"]
    G --> H["Upsert PR comment with predicted URL"]
```

**The scan sits between build and push, not after.** An image that fails is never published,
so no pull of that tag can ever succeed. After publication, a failing scan would be advisory
rather than preventive.

**Step H posts the predicted URL** (decision D3). The URL is `pr-<number>.<base>`, derivable
from the pull request number alone, so no knowledge of Argo CD is required. The comment states
that the environment becomes available shortly. The step upserts a single comment rather than
appending one per push.

Workflow permissions: `contents: read`, `packages: write`, `pull-requests: write`. No other
scope, and no repository secret holding a registry credential.

---

## 6. Container image lifecycle

| Stage | Tag | Lifetime |
| --- | --- | --- |
| Built in CI | `ghcr.io/<owner>/mayfly-api:<full-sha>` | Until manually removed |
| Pulled by a preview namespace | same | Life of the environment |
| Superseded by a new commit | previous SHA remains, unreferenced | Untagged cleanup out of MVP scope |

`latest` is never produced. A mutable tag would break NFR-06 and would let two environments
pulling "the same" tag run different code.

---

## 7. Argo CD architecture

```mermaid
flowchart TB
    AS["ApplicationSet<br/>generator: pullRequest<br/>filter: label = preview<br/>requeueAfterSeconds: 60"]
    AS --> A1["Application preview-pr-41<br/>ns pr-41, tag abc123"]
    AS --> A2["Application preview-pr-42<br/>ns pr-42, tag def456"]
    A1 --> N1["Namespace pr-41"]
    A2 --> N2["Namespace pr-42"]
    PROJ["AppProject 'previews'<br/>restricts destinations and kinds"] -.-> A1
    PROJ -.-> A2
```

**The `ApplicationSet`** holds the generator and renders one `Application` per labelled open
pull request, substituting the number and head SHA into a template.

**Each `Application`** points at `charts/api` in the repository with values overridden for its
pull request. Sync policy: automated, with `prune: true` and `selfHeal: true`, and the sync
option `CreateNamespace=true`.

**An `AppProject`** named `previews` restricts what generated Applications may create — a
namespace allow-pattern of `pr-*` and a limited set of resource kinds. Without it, a
templating mistake could target any namespace in the cluster, including `argocd` itself.

**Bootstrap.** Argo CD is installed by Terraform (section 11), not by Argo CD. Self-management
is a legitimate pattern but makes the first failure of the week far harder to diagnose. ADR
0004 records the decision.

**Reconciliation interval.** The pull request generator polls GitHub on an interval set by
`requeueAfterSeconds`, which
[defaults to 1800 seconds](https://argo-cd.readthedocs.io/en/latest/operator-manual/applicationset/Generators-Pull-Request/).
Thirty minutes makes the system appear broken during a demo, so the MVP sets 60. The generator
exposes `number`, `branch`, `head_sha`, `head_short_sha` and `labels` as template variables,
and supports a labels filter so only labelled pull requests generate Applications. Phase 2
replaces polling with the ApplicationSet webhook receiver.

---

## 8. Kubernetes namespace lifecycle

```mermaid
stateDiagram-v2
    [*] --> Absent
    Absent --> Creating: PR opened with preview label
    Creating --> Running: Helm release healthy
    Creating --> Failing: image not yet published, or chart error
    Failing --> Running: retry succeeds once image appears
    Running --> Updating: new commit
    Updating --> Running
    Running --> Terminating: PR closed, merged, or label removed
    Failing --> Terminating: PR closed, merged, or label removed
    Terminating --> Absent
    Running --> Orphaned: Argo CD unavailable at close
    Orphaned --> Absent: orphan procedure (manual in MVP)
```

Because the Application name derives from the pull request number and not the commit, a new
commit mutates the existing Application rather than creating a second. FR-11 is satisfied by
construction rather than by logic.

---

## 9. Helm deployment process

One chart renders both a long-lived deployment and a preview. The difference is entirely in
values — a preview rendered from a different chart than production is not a preview of
production.

| Value | Type | Set by | Long-lived | Preview |
| --- | --- | --- | --- | --- |
| `image.repository` | string | chart default | `ghcr.io/<owner>/mayfly-api` | same |
| `image.tag` | string | generator, from `head_sha` | release tag | commit SHA |
| `ingress.host` | string | generator, from `number` | fixed | `pr-<n>.<base>` |
| `ingress.className` | string | chart default | `nginx` | `nginx` |
| `preview.enabled` | bool | generator | `false` | `true` |
| `preview.prNumber` | int | generator, from `number` | unset | `<n>` |
| `resourceQuota.enabled` | bool | follows `preview.enabled` | `false` | `true` |
| `postgres.enabled` | bool | chart default | `true` | `true` |
| `replicaCount` | int | chart default | `1` | `1` |

Three values are *required* from the generator: `image.tag`, `ingress.host`,
`preview.prNumber`. Adding a fourth is a breaking change to the ApplicationSet template.
Keeping this list short is a design goal.

---

## 10. Ingress and DNS

Each environment needs a distinct hostname and no DNS server is available locally.

Mayfly uses **wildcard DNS resolvers** of the `nip.io` / `sslip.io` family, which resolve any
hostname containing an embedded IP address back to that address. `pr-42.127-0-0-1.sslip.io`
therefore reaches loopback with no configuration, no `hosts` editing and no DNS server.

The Kind cluster is created with `extraPortMappings` for 80 and 443 so ingress-nginx is
reachable from the host browser, and with a node label matching ingress-nginx's Kind
deployment manifest.

**TLS is not configured.** Preview URLs are plain HTTP on loopback. Unacceptable on a shared
cluster; a reasonable trade on loopback, recorded as such.

---

## 11. Platform bootstrap with Terraform

Decision D1. Terraform provisions no cloud resources. It uses the `kubernetes` and `helm`
providers against the local `kind-mayfly` kubeconfig context to install the components the
cluster must have before any environment can exist.

| Resource | Provider | Purpose |
| --- | --- | --- |
| `kubernetes_namespace.argocd` | kubernetes | Namespace for Argo CD |
| `helm_release.argocd` | helm | Argo CD itself |
| `helm_release.ingress_nginx` | helm | Ingress controller, with Kind-specific values |
| `kubernetes_manifest.appproject` | kubernetes | The `previews` AppProject |
| `kubernetes_secret.github_token` | kubernetes | Generator credential, value supplied as a variable, never committed |

State is local (`terraform.tfstate`), gitignored, and disposable along with the cluster.

**Why this is worth doing rather than running `kubectl apply`.** It makes the platform layer
reproducible and reviewable, it gives Checkov real configuration to scan, and it means the
answer to "how do I rebuild your cluster?" is one command. It costs nothing, which was the
constraint that ruled out the cloud alternative.

---

## 12. Cleanup process

Two independent mechanisms that deliberately do not share a failure mode.

**Primary — Argo CD pruning.** When a pull request closes or loses its label, the generator
stops producing its Application. Argo CD removes the Application and, with `prune: true`, the
resources it owned, including the namespace.

**Secondary — the orphan detector.** A script that lists `pr-*` namespaces, asks GitHub
whether each corresponding pull request is still open, and reports those that are not. Deletes
only with an explicit `--delete` flag. In the MVP it is run by hand and the procedure is in the
README; phase 2 runs it as a CronJob.

The second mechanism exists specifically for the case where Argo CD was down when a pull
request closed — the exact circumstance in which the primary cannot work.

---

## 13. Failure handling

| Failure | Detection | Behaviour | MVP response |
| --- | --- | --- | --- |
| Image not yet published when Argo CD syncs | `ImagePullBackOff` | kubelet retries with backoff; resolves when the build finishes | Accept and document; do not couple the paths |
| Build fails | Pipeline red on the pull request | Nothing published | Accept |
| Scan fails | Pipeline red | Nothing published | Intended behaviour |
| Chart renders invalid manifests | Argo CD `ComparisonError` | Nothing applied; no partial state | Reproduce with `helm template` |
| Quota exceeded | Pod rejected; event on the ReplicaSet | Environment does not start | Intended; reason is readable |
| Node out of resources | Pods `Pending` | Later previews do not start | Documented ceiling; no enforcement (D4) |
| **GitHub token expires** | **None** | New environments silently stop | **Known gap — alerting in phase 2** |
| Argo CD down at close | None | Namespace orphaned | Orphan detector, run manually |
| Cluster lost | Obvious | Everything gone | Rebuild from the repository |

The two rows with no detection are the MVP's real weaknesses, and both concern quiet failure
rather than loud failure.

---

## 14. Resource governance

Proposed defaults for one preview namespace.

**ResourceQuota**

| Field | Value | Reasoning |
| --- | --- | --- |
| `requests.cpu` | `500m` | App and PostgreSQL idle well below this |
| `limits.cpu` | `1` | One environment cannot monopolise a core |
| `requests.memory` | `512Mi` | PostgreSQL dominates |
| `limits.memory` | `1Gi` | Hard ceiling |
| `pods` | `6` | App, database, job headroom |
| `persistentvolumeclaims` | `1` | One database volume |

**LimitRange (per container)**

| Field | Value |
| --- | --- |
| default request `cpu` | `50m` |
| default request `memory` | `128Mi` |
| default limit `cpu` | `500m` |
| default limit `memory` | `512Mi` |

**The LimitRange is not optional.** A quota that counts requests cannot constrain pods that
declare none. Quota without LimitRange looks enforced and is not.

**Concurrency ceiling.** At 512Mi requested per environment, a Kind node with roughly 4GiB
available to workloads supports about **six** concurrent previews, less Argo CD and
ingress-nginx overhead. Nothing enforces this (D4); it is documented in the README because
"what happens at scale?" is a near-certain question and the arithmetic is a better answer than
silence.

---

## 15. Security boundaries

| Boundary | MVP | Rationale and gap |
| --- | --- | --- |
| Registry credentials | Workflow-scoped token | No long-lived secret anywhere (NFR-08) |
| GitHub token in cluster | Kubernetes secret, read-only scope, generator only | Base64, not encryption. Acceptable on a local single-user cluster |
| Database credentials | Rendered per namespace by the chart | Not from a secrets manager — a stated gap |
| Preview URL access | None | Acceptable only because loopback-only (FR-17 is Won't) |
| Image provenance | Tag equals commit SHA | Images unsigned; no admission verification. Phase 4 |
| Cross-environment network | Namespace separation only | **No NetworkPolicy. A pod in `pr-41` can reach a service in `pr-42` by DNS** |
| Argo CD blast radius | `AppProject` restricts namespaces to `pr-*` and limits resource kinds | Mitigates a templating mistake targeting `argocd` |
| IaC policy | Checkov against `infra/` in CI | Has real configuration to scan following D1 |

**The honest statement:** MVP isolation is compute and data isolation. It is not network
isolation. A default-deny NetworkPolicy is roughly an hour of phase-2 work and closes the gap.

---

## 16. Technology selection rationale

| Technology | Why this one | Considered instead |
| --- | --- | --- |
| Kind | Free, disposable, rebuildable in a minute; the lifecycle problem is identical to a managed cluster | EKS — ~$73/month control plane plus IAM and VPC debugging that teaches cloud, not platform engineering |
| Argo CD ApplicationSet | The pull request generator is a first-class feature | A webhook script — simpler initially, but a one-shot action cannot catch up after downtime |
| Helm | Three values differ per environment; the generator passes them directly | Kustomize — needs a generated overlay per pull request, reintroducing file generation |
| ingress-nginx | Well documented on Kind; host port mapping is a known pattern | Traefik, Gateway API — fine; ingress-nginx has the most accessible material |
| FastAPI + PostgreSQL | A small app with a real stateful dependency | A static page — would make the platform meaningless |
| Trivy | Single binary, exits non-zero so it can gate | Grype, Snyk — comparable; Trivy needs no account |
| Checkov | Policy scanning for `infra/` | tfsec — comparable |
| Terraform (local providers) | Makes the platform layer reproducible at zero cost | Provisioning AWS — rejected for week one |
| GitHub Container Registry | Free for public repositories, uses the workflow's own token | ECR — realistic but adds IAM, OIDC and a bill |
| Wildcard DNS (`nip.io`) | Per-environment hostnames with no DNS configuration | `hosts` editing — does not scale, breaks the no-setup promise |

---

## 17. Architecture decision records

| ADR | Decision | Principal reason |
| --- | --- | --- |
| 0001 | Kind rather than a managed cluster | Same problem, no recurring cost |
| 0002 | Helm rather than Kustomize | The generator passes values directly |
| 0003 | Cleanup has two independent mechanisms | A safety net must not share a failure mode with what it protects |
| 0004 | Argo CD installed by Terraform, not by itself | Self-management makes the first failure much harder to debug |
| 0005 | The platform stores no state of its own | A third source of truth could disagree with the other two |
| 0006 | Image tag is the full commit SHA; `latest` never produced | Traceability |
| 0007 | PostgreSQL pod per preview now; schema-per-preview in production | Simplicity now, with the better design recorded |
| 0008 | Terraform bootstraps locally rather than provisioning cloud | Keeps Terraform and Checkov meaningful at zero cost |
