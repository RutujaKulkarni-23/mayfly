# ADR 0011: Manage preview Namespaces in Helm with Application cascade finalizer

**Status:** Accepted

## Context
Two defects prevented PR closure from removing preview environments:
1. `ApplicationSet/mayfly-previews` lacked `resources-finalizer.argocd.argoproj.io` on its `Application` template metadata, so deleting the `Application` removed only the Argo CD CR without cascade-deleting the workloads inside `pr-<N>`.
2. `syncOptions: [CreateNamespace=true]` created `pr-<N>` outside the Helm manifest set, so Argo CD did not track the `Namespace` object and never pruned it.

## Decision
1. Add `resources-finalizer.argocd.argoproj.io` to `gitops/applicationset.yaml` under `spec.template.metadata.finalizers`.
2. Add `charts/api/templates/namespace.yaml` gated on `.Values.preview.enabled`, with `argocd.argoproj.io/sync-wave: "-1"` and label `mayfly.dev/pr: "<number>"`, and remove `CreateNamespace=true` from `gitops/applicationset.yaml`.
3. Permit `kind: Namespace` (group `""`) in `gitops/project.yaml` under `clusterResourceWhitelist`.

## Consequences
- **Widened `AppProject` permissions:** Allowing `kind: Namespace` in `clusterResourceWhitelist` widens `previews` so it can create cluster-scoped `Namespace` objects. The practical bound is that `namespace.yaml` sets `metadata.name: {{ .Release.Namespace }}`, which Argo CD derives from the `Application` destination, and `gitops/project.yaml` still restricts `destinations` to `pr-*`.
- **Clean teardown:** Closing a PR or removing the `preview` label deletes the `Application`, which cascade-deletes all managed resources including `Namespace/pr-<N>`.
- **Bootstrap ordering verified:** `charts/api/templates/namespace.yaml` with `argocd.argoproj.io/sync-wave: "-1"` worked on a brand-new namespace (`pr-7`) **without** `CreateNamespace=true`. The pre-sync dry-run ordering risk was real to consider and did not materialise.
- **Controller recovery behaviour (`pr-8`, AC-10):** After `orphans.py --delete` removed `ns/pr-8` while both controllers were scaled to `0`, scaling both controllers back to `1` produced:
  - `+6s`: `argocd-application-controller` (`selfHeal: true`) recreated `ns/pr-8`.
  - `+13s`: `argocd-applicationset-controller` detected PR #8 was closed and removed `Application/preview-pr-8`, triggering cascade deletion via `resources-finalizer.argocd.argoproj.io`.
  - `+25s`: Both `ns/pr-8` and `Application/preview-pr-8` were completely gone, and remained absent through a 3-minute watch.
  - Therefore `scripts/orphans.py` deliberately does **not** delete the `Application`; it deletes only the `Namespace` when controllers are down, and when controllers recover, `ApplicationSet` reconciles the closed PR and cascades cleanly.
