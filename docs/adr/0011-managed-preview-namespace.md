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
