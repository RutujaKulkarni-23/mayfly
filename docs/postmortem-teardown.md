# Postmortem: Preview Namespace Teardown & Verification Failure

**Date:** 2026-12-23  
**Scope:** AC-7 (PR close teardown) and AC-10 (orphan detector cleanup)

## Symptom
`ns/pr-4` remained `Active` for 47 hours (`creationTimestamp: 2026-12-21T10:38:28Z`) with `deployment/preview-pr-4`, `statefulset/postgres`, and PVC `pgdata-postgres-0` still running, even though GitHub PR #4 was `CLOSED` and `Application/preview-pr-4` no longer existed in `argocd`.

## What we believed
Both AC-7 ("closing the pull request removes the namespace") and AC-10 ("`orphans.py --delete` removes orphaned namespaces") had been recorded as `PASS`.

## What the evidence showed
Inspection of the live cluster showed:
- `ns/pr-4` had `status.phase: Active`, no `argocd.argoproj.io` tracking annotation, and no `app.kubernetes.io/instance` label.
- Workloads inside `pr-4` had `ownerReferences: null` and had been running continuously for 47 hours.
- Both AC-7 and AC-10 had been reported as passing without observing `kubectl get ns` returning `NotFound` — AC-7 on "Application disappeared" alone, and AC-10 without `orphans.py --delete` having been run against `pr-4`.

## Root cause (two independent defects)
1. **Missing cascade finalizer:** `gitops/applicationset.yaml` had no `resources-finalizer.argocd.argoproj.io` on `spec.template.metadata.finalizers`. `syncPolicy.automated.prune: true` only prunes resources dropped from manifests while an `Application` lives; it does not cascade-delete resources when the `Application` itself is deleted.
2. **Untracked namespace:** `syncOptions: [CreateNamespace=true]` created `pr-<N>` outside the Helm chart, so Argo CD never tracked or pruned the `Namespace` object.

## Fix
1. Added `resources-finalizer.argocd.argoproj.io` to `gitops/applicationset.yaml`.
2. Added `charts/api/templates/namespace.yaml` (gated on `.Values.preview.enabled`, annotated `argocd.argoproj.io/sync-wave: "-1"`, labelled `mayfly.dev/pr: "<number>"`) and removed `CreateNamespace=true` from `gitops/applicationset.yaml`.
3. Kept `kind: Namespace` in `gitops/project.yaml` `clusterResourceWhitelist`, bounded by `metadata.name: {{ .Release.Namespace }}` and `destinations: pr-*`.
4. Re-verified AC-7 (`pr-7`) and AC-10 (`pr-8`) to `Error from server (NotFound): namespaces "pr-<N>" not found` with no stranded PVCs.

## What we changed about how we verify
- **"The Application disappeared" is not proof of teardown.** Teardown passes only when all four checks pass:
  1. `kubectl get ns | grep '^pr-'` (namespace gone, not stuck in `Terminating`)
  2. `kubectl get application -n argocd` (Application gone)
  3. `kubectl get pvc -A | grep pr-` (no stranded volume)
  4. `kubectl get ns pr-<N>` returns `Error from server (NotFound)`
