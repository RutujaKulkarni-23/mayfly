# ADR 0009: Read-only stateless web console for live Kubernetes-to-GitHub join

**Status:** Accepted

## Context
`kubectl get ns` only shows `pr-*` namespace existence and age; it cannot join Kubernetes state (pod readiness, Argo CD Application sync/health, ResourceQuota usage, Ingress URL, deployed commit SHA) with GitHub pull request state (PR title, author, open/closed status, and whether the namespace is orphaned). Previously, Mayfly avoided a UI (`docs/03 §10`) and committed to storing no platform state (`docs/05 §1`).

## Decision
Add a read-only, stateless web console (`console/` and `charts/console/`) deployed in `mayfly-system`:
- **Why it exists:** To perform the live Kubernetes-to-GitHub join that `kubectl` cannot do, reusing `scripts/orphans.py`'s definition of an orphaned namespace (`state != "open"`).
- **Why it is read-only and stateless:** Every request queries Kubernetes and GitHub live and stores nothing (no database, no cache, no state file), keeping it a projection rather than a third source of truth (`docs/05 §1`). It exposes no mutating actions.
- **Why it has its own least-privilege ServiceAccount:** It runs under `mayfly-console` in `mayfly-system`, bound to a `ClusterRole` granting `get`/`list`/`watch` on only `namespaces`, `pods`, `ingresses`, `resourcequotas`, and `applications.argoproj.io` — never `cluster-admin` and never reusing Argo CD's ServiceAccount.

## Consequences
- Operators can inspect all live preview environments, filter `all` / `healthy` / `orphaned`, and see upstream errors explicitly without mock or cached data.
- `charts/api/`, `gitops/`, `infra/`, `.github/workflows/`, and `app/` remain untouched.
