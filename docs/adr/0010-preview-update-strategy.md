# ADR 0010: Use maxSurge 0 / maxUnavailable 1 for preview Deployments

**Status:** Accepted

## Context
Each preview namespace enforces `preview-quota` with `limits.cpu: "1"` and `limits.memory: "1Gi"`. At steady state, two pods run in the namespace:
- `api`: `limits.cpu: 500m`, `limits.memory: 256Mi`
- `postgres-0`: `limits.cpu: 500m`, `limits.memory: 512Mi`

CPU is the binding constraint, not memory: the `api` container limit is `500m` and `postgres-0` takes the remaining `500m` of the `1` CPU cap (100% consumed), while memory totals `768Mi` and still has `256Mi` of headroom against the `1Gi` cap.

Under Kubernetes' default `RollingUpdate` strategy (`maxSurge: 25%`, rounded up to 1 pod for `replicas: 1`), updating a preview Deployment creates a surge `api` pod before terminating the old one. That surge pod has no CPU headroom (`500m` requested against `1/1` CPU limit used), so `preview-quota` rejects it. The Deployment's image tag updates, but the rollout never completes.

## Decision
When `.Values.preview.enabled` is `true`, set the `api` Deployment strategy in `charts/api/templates/deployment.yaml` to:

```yaml
strategy:
  type: RollingUpdate
  rollingUpdate:
    maxSurge: 0
    maxUnavailable: 1
```

Leave the non-preview (long-lived `demo`) path on the default `RollingUpdate` strategy.

## Consequences
- **Why it is acceptable here:** A preview serves one reviewer, and a two-second gap during an update costs less than CPU headroom we would have to carve out of every preview namespace.
- **Why it would be wrong in production:** It gives up zero-downtime deploys—the existing pod is terminated before its replacement is `Ready`, causing brief unavailability on every rollout.
- **Known remaining constraint:** At these quota values, two steady-state pods consume 100% of `limits.cpu`, so there is no room for a third pod. If we add the Alembic migration hook (M12, currently cut) or any other job that runs alongside the app, this deadlocks again. Revisit the quota at that point, not before.
