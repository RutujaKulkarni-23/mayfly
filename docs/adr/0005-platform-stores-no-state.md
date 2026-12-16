# ADR 0005: The Mayfly platform stores no state of its own

**Status:** Accepted

## Context
An ephemeral environment platform needs to know which environments should exist, which commit each runs, and which namespaces currently exist.

## Decision
Do not introduce a platform database or control-plane API. GitHub holds PR state and `head_sha`, GHCR holds images, Git holds the Helm chart, and Kubernetes holds `pr-*` namespaces and Argo CD `Application` objects.

## Consequences
- Eliminates a third source of truth that could disagree with GitHub and Kubernetes.
- Only the demo FastAPI application uses PostgreSQL (`customer`, `orders`, `order_item`).
