# 03 — Information Architecture

**Version:** 1.0
**Last updated:** 2026-12-15
**Depends on:** 01 (requirements), 04 (components — read alongside)
**Feeds:** 06 (interfaces), 07 (directory structure)

> This document describes the *logical* structure of Mayfly: what the parts are, how
> information moves between them, and where each fact lives. Physical architecture is
> document 04.

---

## 1. Main platform components

Mayfly is composed of five logical modules. Only two contain code written for this project.

| Module | Purpose | Written for Mayfly? | Lives in |
| --- | --- | --- | --- |
| **Trigger** | Decides whether an environment should exist | No — GitHub pull requests plus a label | GitHub |
| **Build** | Turns a commit into a scanned, immutably tagged image | Partly — workflow definition | `.github/workflows/` |
| **Reconciler** | Converts the set of open labelled pull requests into a set of running environments | No — Argo CD ApplicationSet | `gitops/` |
| **Environment template** | Defines what one environment contains | Yes — Helm chart | `charts/api/` |
| **Platform bootstrap** | Installs the cluster's platform components | Yes — Terraform | `infra/` |

Two supporting pieces sit outside the five:

| Piece | Purpose | Phase |
| --- | --- | --- |
| **Demo application** | A realistic workload for environments to run | MVP — `app/` |
| **Orphan detector** | Finds environments the reconciler failed to remove | MVP (script), automated in phase 2 — `scripts/` |

---

## 2. Where each fact lives

This is the most important table in the pack. Every fact has exactly one home, and nothing
duplicates it.

| Fact | Single source of truth | How it is read |
| --- | --- | --- |
| Should environment N exist? | GitHub — is pull request N open and labelled? | GitHub REST API, by the generator |
| What code should it run? | GitHub — the pull request head SHA | Same API call |
| Where is the artefact for that commit? | Registry — image tagged with the SHA | Image pull |
| What does an environment contain? | The Helm chart in Git | Argo CD reads the repository |
| Does environment N exist right now? | Kubernetes — namespace `pr-N` | `kubectl`, Argo CD |
| What is the mapping between the two? | Kubernetes — the Argo CD `Application` object | `kubectl get applications -n argocd` |

**There is no sixth row.** Mayfly stores no state of its own. Adding a datastore would create
a source of truth that could disagree with GitHub or with Kubernetes, and there would be no
principled way to decide which was right. This is the reasoning behind document 05.

---

## 3. Information hierarchy

```mermaid
flowchart TB
    REPO["Repository"]
    REPO --> PRS["Pull requests"]
    REPO --> CHART["Helm chart — environment definition"]
    REPO --> GITOPS["Argo CD manifests"]
    REPO --> INFRA["Terraform bootstrap"]

    PRS --> PR42["Pull request 42 (labelled preview)"]
    PR42 --> SHA["head SHA"]
    PR42 --> NUM["number = 42"]

    SHA --> IMG["Image tag"]
    NUM --> NS["Namespace pr-42"]
    NUM --> HOST["Hostname pr-42.base"]
    NUM --> APPNAME["Application preview-pr-42"]

    CHART --> OBJS["Environment objects"]
    OBJS --> NS
```

**Everything derives from two values: the pull request number and its head SHA.** The number
determines identity — namespace, hostname, Application name. The SHA determines content — the
image tag. Nothing is generated randomly, so any object can be traced back to its pull request
and vice versa.

---

## 4. User interaction flow

Mayfly has no interface of its own. Each actor interacts through a surface they already use.

| Actor | Surface | Actions available |
| --- | --- | --- |
| Author | GitHub pull request page | Add or remove the `preview` label; push commits; close |
| Reviewer | GitHub pull request page, then a browser | Click the URL in the comment |
| Platform engineer | Terminal (`kubectl`, `helm`, `terraform`) and the Argo CD UI | Inspect, intervene, clean up |

```mermaid
flowchart LR
    A["Author: add label"] --> B["GitHub PR"]
    B --> C["Comment with URL"]
    C --> D["Reviewer: click"]
    D --> E["Running environment"]
    F["Platform engineer: kubectl"] --> E
```

---

## 5. Pull request lifecycle

```mermaid
stateDiagram-v2
    [*] --> Open
    Open --> Labelled: preview label added
    Labelled --> Open: label removed
    Labelled --> Labelled: new commit pushed
    Labelled --> Closed: merged or closed
    Open --> Closed: merged or closed
    Closed --> [*]
```

Only the `Labelled` state produces an environment. Every transition out of `Labelled` —
whether by removing the label or by closing — removes it. The generator makes no distinction
between the two, which is why EC-02 and GWT-07 have identical expected behaviour.

---

## 6. Environment lifecycle

```mermaid
stateDiagram-v2
    [*] --> Absent
    Absent --> Provisioning: Application generated
    Provisioning --> Starting: namespace and objects applied
    Starting --> Healthy: readiness passes
    Starting --> Degraded: image missing or PostgreSQL not ready
    Degraded --> Healthy: retry succeeds
    Healthy --> Updating: new head SHA
    Updating --> Healthy
    Healthy --> Terminating: Application no longer generated
    Degraded --> Terminating: Application no longer generated
    Terminating --> Absent
    Healthy --> Orphaned: reconciler unavailable at close
    Degraded --> Orphaned: reconciler unavailable at close
    Orphaned --> Absent: orphan procedure (manual, MVP)
```

`Degraded` is expected, not exceptional — it is where an environment sits while waiting for
its image to finish building. `Orphaned` is the state the orphan detector exists to find.

---

## 7. GitHub integration flow

```mermaid
sequenceDiagram
    participant AS as ApplicationSet controller
    participant GH as GitHub API
    participant K8S as Kubernetes

    loop every requeueAfterSeconds
        AS->>GH: list open PRs, filter label=preview
        GH-->>AS: [{number, head_sha, labels}]
        AS->>AS: render template per result
        AS->>K8S: create or update Applications
        AS->>K8S: delete Applications with no matching PR
    end
```

Four pieces of information cross this boundary, and no more: pull request number, head SHA,
branch name, labels. The generator needs nothing else, which is why a read-only token
suffices.

**Direction matters.** The cluster calls GitHub; GitHub never calls the cluster. The MVP
therefore needs no inbound connectivity. Moving to webhooks in phase 2 reverses one arrow and
introduces an exposure question that does not exist today.

---

## 8. Deployment workflow

```mermaid
flowchart TB
    subgraph BUILD["Build path — GitHub Actions"]
        B1["Checkout"] --> B2["Test"] --> B3["Build, tag = SHA"] --> B4["Trivy gate"] --> B5["Push"] --> B6["Comment predicted URL"]
    end

    subgraph DEPLOY["Deploy path — Argo CD"]
        D1["Generator lists labelled PRs"] --> D2["Render Application"] --> D3["Apply chart to pr-N"] --> D4["Pull image by tag"]
    end

    B5 -.->|artefact available| D4
    B6 -.->|same derived URL| D3
```

The dotted lines are the only couplings, and neither is a control dependency. Both paths
compute the same values independently from the same two inputs. If either path runs late, the
other is unaffected and the system converges.

---

## 9. Logical modules and their contracts

| Module | Inputs | Outputs | Contract with |
| --- | --- | --- | --- |
| Trigger | Developer action | PR state visible via API | Reconciler |
| Build | Commit, Dockerfile | Image at `<registry>/mayfly-api:<sha>`; a PR comment | Registry, Trigger |
| Reconciler | PR list, chart location | Argo CD Applications | Environment template |
| Environment template | `image.tag`, `ingress.host`, `preview.prNumber` | Kubernetes objects | Reconciler |
| Platform bootstrap | kubeconfig context | ingress-nginx, Argo CD, namespaces | Cluster |
| Orphan detector | PR list, namespace list | A report; deletions only with an explicit flag | Trigger, Cluster |

The Helm values contract is the narrowest interface in the system and is deliberately kept to
three required values. Document 04 section 9 lists it in full.

---

## 10. Proposed UI structure

**None. Mayfly has no user interface.**

The brief asked for a UI structure *only if genuinely required*. It is not, for three reasons:

1. **The pull request is already the interface.** Every author action (label, push, close) and
   every reviewer action (click the link) happens on a page they already have open. A separate
   interface would ask them to go somewhere else to do the same thing.
2. **There is nothing a dashboard would show that `kubectl` does not.** The inventory of
   environments is the list of `pr-*` namespaces. Building a page to render that list is work
   without a user — the only person who would open it is the platform engineer, who has a
   terminal.
3. **Argo CD already ships a UI** showing Applications, sync status and health. Duplicating it
   would be strictly worse than using it.

Two interfaces are used and neither is built here: the GitHub pull request page, and the Argo
CD web UI (reached by port-forward; not exposed).

If a UI ever becomes justified, the trigger would be a real one: more than one team using the
platform, at which point "whose environment is this and what is it costing" becomes a question
`kubectl` answers poorly. That is phase 4 at the earliest, and document 01 does not plan it.
