# ADR 0001: Use Kind instead of managed Kubernetes for the MVP

**Status:** Accepted

## Context
Mayfly needs a Kubernetes cluster to demonstrate ephemeral namespace creation, Helm deployments, ingress routing, ResourceQuotas, and Argo CD reconciliation. A managed cluster (e.g., AWS EKS) incurs ~$73/month for the control plane plus IAM/VPC setup.

## Decision
Use a single-node local **Kind** cluster running in Docker Desktop via WSL2 (`kind-config.yaml` with `extraPortMappings` for ports 80 and 443).

## Consequences
- Zero cloud cost and sub-minute `make reset && make up` rebuilds.
- The GitOps lifecycle problem is identical to a managed cluster.
- Trade-off: limited to ~6 concurrent previews on one node, loopback-only (`127.0.0.1.nip.io`), no TLS, and no node-failure scenarios.
