# ADR 0003: Separate orphan detection from Argo CD pruning

**Status:** Accepted

## Context
Argo CD prunes `pr-<N>` namespaces when a pull request closes (`prune: true`). However, if Argo CD is unavailable at the moment a PR closes, the PR disappears from the open list and no event is replayed on restart.

## Decision
Maintain two independent cleanup mechanisms that do not share a failure mode: Argo CD pruning for normal teardown, and `scripts/orphans.py` (manual in MVP, scheduled CronJob in week 2) to detect and clean up `pr-*` namespaces whose PR is no longer open.

## Consequences
- Cleanup reliability no longer depends solely on Argo CD being healthy at close time.
- `scripts/orphans.py` is report-only by default and requires `--delete` to act, preventing accidental deletion.
