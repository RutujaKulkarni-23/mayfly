# ADR 0002: Use Helm rather than Kustomize for environment packaging

**Status:** Accepted

## Context
Every preview environment differs from the long-lived deployment in three required values: `image.tag`, `ingress.host`, and `preview.prNumber` (plus `preview.enabled` and `resourceQuota.enabled`).

## Decision
Package the application and its PostgreSQL dependency as a single **Helm** chart (`charts/api`) so Argo CD's `ApplicationSet` can pass those parameters directly.

## Consequences
- No per-PR overlay files need to be generated or committed to Git.
- The same chart renders both `demo` and `pr-<N>` environments, guaranteeing previews match production shape.
- Trade-off: Helm templating errors must be caught locally with `helm template` and `helm lint`.
