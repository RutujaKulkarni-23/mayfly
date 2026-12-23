# ADR 0003: Separate orphan detection from Argo CD pruning

**Status:** Accepted

## Context
Argo CD prunes `pr-<N>` namespaces when a pull request closes (`prune: true`). However, if Argo CD is unavailable at the moment a PR closes, the PR disappears from the open list and no event is replayed on restart.

## Decision
Maintain two independent cleanup mechanisms that do not share a failure mode: Argo CD pruning for normal teardown, and `scripts/orphans.py` (manual in MVP, scheduled CronJob in week 2) to detect and clean up `pr-*` namespaces whose PR is no longer open.

## Consequences
- Cleanup reliability no longer depends solely on Argo CD being healthy at close time.
- `scripts/orphans.py` is report-only by default and requires `--delete` to act, preventing accidental deletion.

## Implementation note (2026-12-23)
The reasoning in this ADR was right, and **neither** cleanup mechanism actually worked initially:
- Argo CD pruning did not cascade, because the `ApplicationSet` template had no `resources-finalizer.argocd.argoproj.io`, and `prune: true` does not govern `Application` deletion.
- The namespace was never a tracked resource, because it was created via `CreateNamespace=true`.
- `scripts/orphans.py` was correct, but had never genuinely been run against a real orphan (`pr-4` remained `Active` from `2026-12-21T10:38:28Z`).

Both defects were fixed in ADR 0011 and re-verified against `kubectl get ns ...` returning `NotFound`.
