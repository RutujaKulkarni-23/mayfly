<p align="center">
  <img src="console/static/img/mayfly-logo.png" alt="Mayfly" width="420">
</p>

# Mayfly

Mayfly is a GitOps-driven platform that gives every eligible GitHub pull request its own isolated, short-lived Kubernetes environment with a unique URL, and removes that environment automatically when the pull request closes.

## The problem

Reviewers often approve code they have not seen running because teams share a single staging environment. A shared staging environment holds one branch at a time, forcing teams to queue, coordinate in chat, or merge first and verify afterwards. Mayfly removes that bottleneck by treating environments as disposable per-PR resources rather than scarce shared infrastructure.

## Architecture

Mayfly decouples the **build path** (GitHub Actions: `pytest`, `docker build`, Trivy scan, push to GHCR by commit SHA, PR comment) from the **deploy path** (Argo CD `ApplicationSet` polling open `preview`-labelled PRs and syncing a Helm chart). They meet only at the immutable commit-SHA image tag, which gives the cluster **convergence**: it reconciles toward the current set of open labelled PRs regardless of failed, skipped, or out-of-order CI runs.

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

The read-only web console (`console/`, reachable at `http://mayfly.<PREVIEW_BASE_DOMAIN>`) reads live cluster and GitHub state on every request and stores nothing.

## Quickstart (from `git clone` to working preview)

### Prerequisites (Windows + WSL2)
- Windows 10/11 with **WSL2 Ubuntu** (`wsl -l -v` shows `Ubuntu` at version `2`), `~/.wslconfig` with `memory=6GB`.
- **Docker Desktop** with **Use the WSL 2 based engine** and **WSL Integration → Ubuntu** enabled.
- Inside Ubuntu WSL2: `git` (`git config --global core.autocrlf false`), `make`, `python3` (`venv`), `kubectl`, `kind`, `helm`, `terraform`.
- Public GitHub repository with a `preview` label, Actions **Read and write permissions**, and a read-only GitHub PAT (pull requests read scope) stored outside the repo.

### 1. Local app loop (no Kubernetes)
```bash
git clone https://github.com/RutujaKulkarni-23/mayfly.git
cd mayfly
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
make test                        # pytest -q

# Create a local .env (gitignored) with POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB
make dev                         # docker compose up
```

### 2. Bootstrap the Kind cluster and GitOps platform
```bash
export TF_VAR_github_token=<your-read-only-pat>
make up                          # cluster -> terraform bootstrap -> gitops manifests
```
Verify the long-lived `demo` environment:
```bash
curl -fsS http://api.127-0-0-1.sslip.io/healthz
curl -fsS http://api.127-0-0-1.sslip.io/readyz
curl -fsS http://api.127-0-0-1.sslip.io/api/meta
```

### 3. Trigger an ephemeral PR preview
1. Open a pull request and add the **`preview`** label.
2. Within ~60s (`requeueAfterSeconds: 60`), Argo CD creates `Application/preview-pr-<N>` and namespace `pr-<N>`.
3. Watch progress and check orphans:
   ```bash
   make previews                 # kubectl get ns | grep '^pr-'
   kubectl describe quota -n pr-<N>
   make orphans                  # report-only; python3 scripts/orphans.py --delete to remove
   ```
4. Tear down everything cleanly:
   ```bash
   make reset                    # kind delete cluster --name mayfly
   ```

## Resource governance & concurrency ceiling

Each preview namespace enforces a `ResourceQuota` (`500m` CPU / `512Mi` memory requests, `1` CPU / `1Gi` memory limits, `6` pods, `1` PVC) paired with a `LimitRange` (`50m`/`128Mi` default request). Both `api` (`100m`/`128Mi`) and `postgres` (`150m`/`256Mi`) declare explicit requests totaling `250m`/`384Mi`, leaving headroom inside the quota while rejecting oversized pods. On a single Kind node with ~4 GiB available to workloads (minus Argo CD and `ingress-nginx`), roughly **6 concurrent previews** fit before pods remain `Pending`.

## Troubleshooting (real issues hit during the build)

| Symptom | Root cause | Fix |
| --- | --- | --- |
| `docker` inside Ubuntu WSL2 crashes with `SIGBUS: bus error` | Stale `/mnt/wsl/docker-desktop` mount during initial WSL/Docker setup | Run `wsl --shutdown` in PowerShell, restart Docker Desktop, reopen Ubuntu |
| `git clone` in WSL2 hangs or fails | Repository was Private; Argo CD and free GHCR also require Public | Make the GitHub repo Public (`docs/11` §7) |
| `pip install` fails for `psycopg[binary]==3.2.6` on Python 3.14 | No `psycopg-binary` 3.2.6 wheel for `cp314` | Pin `psycopg[binary]==3.3.10` |
| `pytest -q` fails with `ModuleNotFoundError: No module named 'app'` | `tests/` had no `__init__.py`, so `pytest` did not add repo root to `sys.path` | Add empty `tests/__init__.py` |
| `kubectl apply -f https://kind.sigs.io/...` fails with `tls: unrecognized name` | `kind.sigs.io` TLS SNI issue on local network | Apply upstream `raw.githubusercontent.com/kubernetes/ingress-nginx/.../deploy.yaml` |
| `aquasecurity/trivy-action@0.28.0` fails to resolve | Action tags use a `v` prefix | Use `aquasecurity/trivy-action@v0.36.0` |
| Trivy blocks build with `starlette 0.46.2` (`CVE-2025-62727`) | `fastapi==0.115.12` capped `starlette<0.47.0` | Upgrade to `fastapi==0.168.1` and run `apt-get upgrade -y` in `Dockerfile` |
| GHCR `docker push` fails with `denied` despite `packages: write` | Repo Actions **Workflow permissions** was read-only | Enable **Read and write permissions** in Repo → Settings → Actions → General |
| `kubectl apply` on Argo CD `install.yaml` fails on CRD annotation > 262144 bytes | Client-side `last-applied-configuration` annotation limit | Use `kubectl apply --server-side --force-conflicts` |
| `argocd-redis` stalls in `PodInitializing` pulling `public.ecr.aws/.../redis` | `public.ecr.aws` stalled inside Kind, blocking kubelet's serialized pull queue | Switch `argocd-redis` to `redis:7-alpine` (`docker.io`) and restart `containerd` in Kind |
| Second `mayfly-api` replica crashes with `FATAL: password authentication failed` | Argo CD runs `helm template` without cluster `lookup`, so `randAlphaNum` rotated the DB password | Derive a stable per-namespace password in `secret.yaml` (External Secrets Operator in production) |
| `ApplicationSet` rejected with `unknown field ...filters[0].labelMatch` | `labels` belongs under `pullRequest.github.labels` in Argo CD CRD | Move `labels: [preview]` under `pullRequest.github` |
| `pr-<N>.127-0-0-1.sslip.io` resolves to `<N>.127.0.0` on some DNS resolvers | `nip.io` / `sslip.io` regex matches `<N>.127.0.0` as four dot-separated octets | Test locally with `curl --resolve pr-<N>.127-0-0-1.sslip.io:80:127.0.0.1 ...` |

## Known limitations (by design in the MVP)

- **No authentication on preview URLs:** Acceptable only because the Kind cluster is local and loopback-only.
- **Compute and data isolation only (no `NetworkPolicy`):** Pods in `pr-41` can reach services in `pr-42` by DNS; default-deny `NetworkPolicy` is week-2 work.
- **~6 concurrent preview ceiling:** Convention and documentation only; not enforced at admission.
- **Up to 60 seconds of reconciliation latency:** Polling via `requeueAfterSeconds: 60` avoids inbound webhooks.
- **Silent failure on generator token expiry:** If `mayfly-github-token` expires, new PRs silently stop generating environments.
- **Manual orphan cleanup & startup table creation:** `scripts/orphans.py` runs manually (`FR-13a`); tables are created on startup instead of via Alembic (`docs/09` §7 cut order #2).
- **Brief downtime on preview updates (`maxSurge: 0`):** Each preview's `api` (`500m`) and `postgres-0` (`500m`) pods consume 100% of the `1` CPU `ResourceQuota` limit, so preview Deployments terminate the old `api` pod before starting the new one ([ADR 0010](docs/adr/0010-preview-update-strategy.md)); adding a third concurrent pod (e.g., an Alembic migration hook) will require revisiting the quota.

## Documentation & ADRs

- Specification pack: [`docs/`](docs/) (`01` and `04` are canonical)
- Architecture Decision Records: [`docs/adr/`](docs/adr/) (`0001`–`0010`)
