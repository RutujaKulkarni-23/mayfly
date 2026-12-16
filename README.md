# Mayfly

> **Status:** Specification and repository scaffold. Implementation follows [`docs/10-development-phases.md`](docs/10-development-phases.md).

Mayfly is a GitOps-driven platform that gives every eligible GitHub pull request its own isolated, short-lived Kubernetes environment with a unique URL, and removes that environment automatically when the pull request closes.

## The problem

Reviewers often approve code they have not seen running because teams share a single staging environment. A shared staging environment holds one branch at a time, forcing teams to queue, coordinate in chat, or merge first and verify afterwards. Mayfly removes that bottleneck by treating environments as disposable per-PR resources rather than scarce shared infrastructure.

## Architecture

Mayfly decouples the **build path** (GitHub Actions: test, build, Trivy scan, push to GHCR) from the **deploy path** (Argo CD `ApplicationSet` polling open `preview`-labelled PRs and syncing a Helm chart). They meet only at the immutable commit-SHA image tag, which gives the cluster **convergence**: it reconciles toward the current set of open labelled PRs regardless of failed, skipped, or out-of-order CI runs.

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
    NS --> ING["ingress-nginx<br/>pr-N.127.0.0.1.nip.io"]
    ING --> REV["Reviewer"]

    PR -->|closed, merged, or label removed| AS
    AS -->|Application removed| ARGO
    ARGO -->|prune namespace| NS

    TF["Terraform bootstrap"] -.->|installs once| ARGO
    TF -.->|installs once| ING
    SCRIPT["Orphan detector"] -.->|reports, MVP| NS
```

## Documentation

The full specification lives in [`docs/`](docs/):

- [`docs/01-product-requirements.md`](docs/01-product-requirements.md) — canonical requirements and acceptance criteria (supersedes `PRD.md`)
- [`docs/04-system-architecture.md`](docs/04-system-architecture.md) — canonical system architecture (supersedes `Architecture.md` and `System-Design.md`)
- [`docs/07-monorepo-structure.md`](docs/07-monorepo-structure.md) — directory layout and file responsibilities
- [`docs/09-engineering-scope-definition.md`](docs/09-engineering-scope-definition.md) — MoSCoW scope, cut order, and definition of done
- [`docs/10-development-phases.md`](docs/10-development-phases.md) — 7-day build plan
- [`docs/11-environment-and-devops.md`](docs/11-environment-and-devops.md) — WSL2/Kind setup and troubleshooting
- [`docs/12-testing-strategy.md`](docs/12-testing-strategy.md) — test cases and MVP release checklist
- [`docs/consistency-report.md`](docs/consistency-report.md) — cross-document verification and known weaknesses

## Target quickstart (planned)

Once implemented across Days 1–6, the local workflow uses WSL2 (`~/src/mayfly`, never `/mnt/c`), Docker Desktop, Kind, Terraform (local `kubernetes` and `helm` providers only), and Argo CD:

```bash
make cluster                     # kind create cluster --name mayfly --config kind-config.yaml
export TF_VAR_github_token=ghp_...
make bootstrap                   # terraform -chdir=infra init && apply (ingress-nginx, Argo CD, AppProject, secret)
make gitops                      # kubectl apply -f gitops/project.yaml -f gitops/applicationset.yaml
```

For local app development without Kubernetes:

```bash
make dev                         # docker compose up
make test                        # pytest -q
```

## Known limitations (by design in the MVP)

- **No authentication on preview URLs:** Acceptable only because the Kind cluster is local and loopback-only (`127.0.0.1.nip.io`).
- **Compute and data isolation only (no `NetworkPolicy`):** Each preview gets its own namespace, `ResourceQuota`/`LimitRange`, and PostgreSQL instance, but pods in `pr-41` can reach services in `pr-42` by DNS. Default-deny `NetworkPolicy` is deferred to week 2.
- **~6 concurrent preview ceiling:** Each preview requests `512Mi` of memory (`ResourceQuota`). On a single Kind node with ~4 GiB available to workloads (minus Argo CD and `ingress-nginx` overhead), roughly 6 previews fit before pods remain `Pending`.
- **Up to 60 seconds of reconciliation latency:** The `ApplicationSet` pull request generator polls GitHub every `60s` (`requeueAfterSeconds: 60`) so the cluster needs no inbound webhook endpoint.
- **Silent failure on generator token expiry:** If the read-only PAT in `mayfly-github-token` expires, existing previews keep running while new PRs silently stop generating environments.
- **Manual orphan cleanup in the MVP:** If Argo CD is down when a PR closes, `scripts/orphans.py` detects orphaned `pr-*` namespaces (`--delete` to remove); automated CronJob cleanup is deferred to week 2.

Mayfly preview environment update test - commit 2.
