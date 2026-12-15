# Mayfly — MVP Technical Document

**Status:** Draft, Stage 1 foundation
**Version:** 0.1
**Last updated:** 2026-12-15
**Depends on:** `PRD.md`, `Architecture.md`, `System-Design.md`

> Implementation intent. No code has been written. Commands shown are the commands the build
> is expected to use, not a record of commands that have been run.

---

## 1. What the MVP is

A single local Kind cluster that creates one isolated namespace per labelled GitHub pull
request, deploys a FastAPI service and its PostgreSQL database into it via Argo CD and Helm,
exposes it on a unique hostname, and removes it when the pull request closes.

**What "done" means for the MVP** is the eight acceptance criteria in `PRD.md` section 13,
demonstrated on one recorded run from a freshly created cluster.

---

## 2. Scope boundary, restated for implementation

| Build in the seven days | Do not build in the seven days |
| --- | --- |
| FastAPI app, one real endpoint, `/healthz`, PostgreSQL | A second application |
| One Helm chart serving both normal and preview deployments | Separate charts |
| GitHub Actions: test, build, Trivy gate, publish by SHA | Deployment from the pipeline |
| Argo CD on Kind, installed once by hand | Argo CD managing its own installation |
| ApplicationSet with the pull request generator, label-filtered | Webhook receiver |
| ResourceQuota and LimitRange per preview namespace | Admission-level concurrency cap |
| ingress-nginx with wildcard-DNS hostnames | TLS, authentication, NetworkPolicy |
| README, architecture diagram, 6 ADRs | The full 12-document pack (see section 9) |

---

## 3. Toolchain

All development happens **inside WSL2**, not in Windows directly. The repository is cloned
into the Linux filesystem (for example `~/src/mayfly`), **not** under `/mnt/c`. File watching
and permission behaviour differ across that boundary and the resulting failures look like tool
bugs rather than environment problems.

| Tool | Where it runs | Purpose |
| --- | --- | --- |
| WSL2 + Ubuntu | Windows host | The actual development environment |
| Docker Desktop, WSL2 backend | Windows host | Container runtime for builds and for Kind |
| Python 3.11+ | WSL2 | The application |
| `git` | WSL2 | Version control |
| `kind` | WSL2 | The cluster |
| `kubectl` | WSL2 | Cluster interaction |
| `helm` | WSL2 | Chart rendering and manual installs |
| `trivy` | GitHub Actions | Image scanning; optionally local |
| `checkov` | GitHub Actions | Policy scanning of the Terraform bootstrap configuration in `infra/` |
| `terraform` | WSL2 | Bootstraps the local cluster: namespaces, ingress-nginx, Argo CD (decision D1) |
| Antigravity | Windows host | AI-assisted editing |

**On Antigravity.** Use it to produce boilerplate and to explain error output. Read every
generated file before committing it. The single file most worth understanding line by line is
`gitops/applicationset.yaml`; it is both the heart of the system and the thing an interviewer
will ask about.

---

## 4. Proposed repository layout

```text
mayfly/
  README.md
  .gitignore                    .env, *.tfstate, *.tfvars — committed before anything else
  Makefile                      make cluster | deploy | preview | reset
  app/
    main.py                     FastAPI routes, /healthz
    db.py                       engine and session; reads DATABASE_URL
    models.py
  tests/
    test_orders.py
  Dockerfile                    multi-stage, non-root user
  docker-compose.yml            local loop: app + PostgreSQL, no Kubernetes
  requirements.txt
  charts/api/
    Chart.yaml
    values.yaml
    values-preview.yaml
    templates/
      deployment.yaml
      service.yaml
      ingress.yaml
      postgres.yaml
      resourcequota.yaml
      limitrange.yaml
  gitops/
    application.yaml            the long-lived environment
    applicationset.yaml         the pull request generator
    project.yaml                Argo CD project scoping what previews may create
  infra/
    main.tf                     kubernetes + helm providers: namespaces, ingress-nginx, Argo CD
    providers.tf                points at the kind-mayfly kubeconfig context
    variables.tf
    outputs.tf
  scripts/
    reaper.py                   phase 2; dry-run by default
  kind-config.yaml              host port mappings for 80 and 443
  .github/workflows/
    ci.yaml
  docs/
    01-product-requirements.md … 12-testing-strategy.md
    adr/0001 … 0006
```

Rationale for the split: `charts/` is what gets deployed, `gitops/` decides when, `infra/` is
what lives outside the cluster. Argo CD manifests stay out of the chart so the chart remains
installable by hand for debugging, without Argo CD in the way.

---

## 5. Configuration and environment variables

| Variable | Consumed by | Source in MVP | Notes |
| --- | --- | --- | --- |
| `DATABASE_URL` | The app | Chart-rendered secret | Never a literal in code |
| `APP_ENV` | The app | Chart value | `preview` or `local` |
| `PR_NUMBER` | The app, display only | Chart value | Lets the UI show which preview it is |
| `GITHUB_TOKEN` | Actions | Provided by GitHub | Workflow-scoped, never stored |
| `MAYFLY_GITHUB_TOKEN` | ApplicationSet generator | Kubernetes secret in `argocd` | Read-only scope; expiry is a silent failure mode |
| `PREVIEW_BASE_DOMAIN` | Chart | Chart value | Default `127.0.0.1.nip.io` |

---

## 6. Expected command sequence

Setup, performed once:

```bash
kind create cluster --name mayfly --config kind-config.yaml
kubectl apply -f https://kind.sigs.k8s.io/examples/ingress/deploy-ingress-nginx.yaml
kubectl create namespace argocd
# Argo CD install manifest, per the Argo CD getting-started guide
kubectl -n argocd create secret generic mayfly-github-token --from-literal=token=<pat>
```

Day-to-day:

```bash
docker compose up                                   # local loop, no Kubernetes
pytest -q
helm template ./charts/api                          # always read before installing
kind load docker-image mayfly-api:dev --name mayfly
kubectl apply -f gitops/applicationset.yaml
kubectl get ns | grep '^pr-'
kubectl describe quota -n pr-42
kind delete cluster --name mayfly                   # reset
```

---

## 7. Seven-day plan against the real time budget

**Budget: 7 days × 2–3 hours = 17–21 hours.** Days 1–5 are the critical path. If anything
slips, it slips out of day 6, never day 7.

| Day | Objective | Definition of done |
| --- | --- | --- |
| 1 | App in a container | `curl localhost:8000/healthz` returns 200 from the container; the app reads `DATABASE_URL` from the environment |
| 2 | Kubernetes by hand, then Helm | The app answers at a wildcard-DNS hostname through ingress, installed with `helm upgrade --install` |
| 3 | Pipeline | A push produces a scanned image tagged with the commit SHA; a deliberately vulnerable base image makes the job fail |
| 4 | GitOps, one environment | A commit to `values.yaml` changes the running deployment with no local command; drift introduced by `kubectl` is reported |
| 5 | **The feature** | A labelled pull request produces `pr-N` and a working URL; closing it removes the namespace. Record the screen today |
| 6 | Guardrails | An oversized pod is rejected by the quota with a readable reason; the URL is posted on the pull request |
| 7 | Legibility | README, diagram, 6 ADRs, demo recording, and a verified clean-machine rebuild |

**Day 5 is the project.** Protect it. If days 1–4 overran, do day 5 before anything else.

---

## 8. Testing checkpoints

| Checkpoint | Day | Passing looks like |
| --- | --- | --- |
| App unit tests | 1 | `pytest -q` green |
| Chart renders | 2 | `helm template` output is valid and readable |
| Ingress routing | 2 | Hostname resolves and returns the app, not a 404 from ingress |
| Scan gate | 3 | A vulnerable base image produces a red pipeline and no published image |
| Reconciliation | 4 | A Git change propagates with no local command; hand edits are reported as drift |
| Preview create | 5 | `pr-N` namespace exists, URL returns 200 |
| Preview update | 5 | A second commit updates the same namespace; no `pr-N-2` appears |
| Preview destroy | 5 | Namespace gone after close |
| Quota enforcement | 6 | Oversized pod rejected; reason visible in events |
| Rebuild | 7 | Cluster deleted and reconstructed from the README alone |

---

## 9. Documentation effort — resolved

**Decision taken: documentation first, build second.** The twelve-document pack is written as
a separate effort before the seven-day sprint begins, and becomes the specification the sprint
builds against. The seven-day budget in section 7 therefore covers implementation only.

The original analysis is retained below because the trade-off is worth remembering.

### Original analysis

This is the largest planning problem in the project as specified, and it is stated here rather
than discovered on day 4.

The request is for **16 documents** — four foundation documents plus twelve numbered ones —
alongside a seven-day MVP that already consumes the entire 17–21 hour budget. Writing twelve
engineering documents to a professional standard is not a rounding error; a realistic estimate
is 6–10 hours even with AI assistance, because every document must be read and corrected for
consistency against the others.

Three ways to resolve it, in order of preference:

1. **Write the documentation pack first, build second.** The documents become the
   specification, and the seven-day sprint starts afterwards with a clear target. This is the
   most honest reading of "do not start coding yet" and the sequence the request implies.
2. **Build the MVP first, generate the pack from what exists.** Produces more accurate
   documents, but they can no longer guide the build.
3. **Reduce the pack.** For an MVP of this size, documents 01, 04, 07, 09, 10 and 12 carry
   almost all the value. 05 and 06 will be mostly statements that the platform has no
   database and no API of its own, and 08 will be a statement that a scoring engine is not
   applicable.

**No option lets both happen inside the same seven days.** A plan that assumes otherwise will
fail on about day 4, and the part that gets dropped will be day 7 — which is the part that
makes the project legible to anyone else.

---

## 10. Handoff checklist before development starts

Nothing below involves writing application code.

- [x] Resolve decisions D1–D6 in `Open-Questions.md` — all six settled
- [x] Decide the documentation sequencing question in section 9 — documentation first
- [ ] Read the twelve-document pack in `docs/` end to end before writing any code
- [ ] WSL2 with Ubuntu installed and working
- [ ] Docker Desktop installed with the WSL2 backend enabled
- [ ] Repository created on GitHub, cloned **inside** the WSL2 filesystem
- [ ] `.gitignore` committed as the first commit, excluding `.env`, `*.tfstate`, `*.tfvars`
- [ ] `preview` label created in the GitHub repository
- [ ] A GitHub personal access token with read access to pull requests, stored somewhere safe and never committed
- [ ] Registry chosen (decision D2) and push access confirmed
- [ ] `kind`, `kubectl`, `helm` installed inside WSL2 and on `PATH`
- [ ] If AWS is in scope after D1: budget alarm created before any resource

---

## 11. Document dependencies

| Depends on | For |
| --- | --- |
| `PRD.md` | Scope and acceptance criteria |
| `Architecture.md` | Component responsibilities |
| `System-Design.md` | Naming contract, concrete values, failure modes |

| Feeds | What it provides |
| --- | --- |
| `docs/07-monorepo-structure.md` | The directory tree |
| `docs/10-development-phases.md` | The day plan |
| `docs/11-environment-and-devops.md` | Toolchain and setup commands |
