# ADR 0008: Terraform bootstraps the local Kind cluster with zero cloud resources

**Status:** Accepted

## Context
The MVP has zero cloud budget and runs locally on Kind, yet declarative platform bootstrap and IaC policy scanning (Checkov) are part of the target architecture.

## Decision
Use Terraform with only the `kubernetes` and `helm` providers (`infra/providers.tf`) targeting the `kind-mayfly` context to install `ingress-nginx`, `argocd`, `mayfly-github-token`, and the `previews` `AppProject`.

## Consequences
- Real Terraform state, real providers, and real Checkov policy checks in CI at zero cloud cost.
- `terraform.tfstate` and `terraform.tfvars` are local and gitignored because they contain secrets in plaintext.
