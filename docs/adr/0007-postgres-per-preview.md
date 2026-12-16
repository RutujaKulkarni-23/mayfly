# ADR 0007: Run a PostgreSQL pod per preview in the MVP; schema-per-preview in production

**Status:** Accepted

## Context
Each preview environment needs a relational database so readiness probes and schema migrations are exercised realistically.

## Decision
Run one `postgres:16-alpine` `StatefulSet` (`150m` CPU / `256Mi` memory request) inside each `pr-<N>` namespace for the MVP, rather than provisioning schemas on a shared PostgreSQL instance.

## Consequences
- Complete data isolation and zero custom provisioning/teardown SQL logic.
- Trade-off: PostgreSQL dominates per-preview memory, capping a single ~4 GiB Kind node at ~6 concurrent previews. In production, a shared PostgreSQL cluster with a schema per preview would remove this ceiling.
