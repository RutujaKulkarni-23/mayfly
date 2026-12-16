# ADR 0006: Tag every container image with the full commit SHA; never use latest

**Status:** Accepted

## Context
Mutable tags like `latest` make it impossible to verify which commit is running in a preview and can cause two pods pulling the same tag to run different code.

## Decision
GitHub Actions builds and pushes `ghcr.io/<owner>/mayfly-api:<full-sha>` (using `pull_request.head.sha` on PRs), and `charts/api/templates/deployment.yaml` enforces `required` on `image.tag` so an unset tag fails template rendering.

## Consequences
- Every running container maps 1:1 to a single Git commit, verifiable via `GET /api/meta`.
- Trade-off: unreferenced SHA tags accumulate in GHCR until a registry retention policy is added.
