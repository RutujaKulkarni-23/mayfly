# ADR 0004: Install Argo CD outside Argo CD (via Terraform) in the MVP

**Status:** Accepted

## Context
In mature setups, Argo CD often manages its own installation ("app-of-apps" or self-managed Helm release). For a first-week build, self-management makes bootstrap failures and CRD ordering issues harder to debug.

## Decision
Install Argo CD once via Terraform (`infra/main.tf`) rather than having Argo CD manage itself.

## Consequences
- Clear separation between platform bootstrap (`infra/`) and continuous environment delivery (`gitops/`).
- Easier debugging when bringing up a fresh cluster from scratch.
