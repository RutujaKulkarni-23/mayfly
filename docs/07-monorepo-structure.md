# 07 — Monorepo Structure

**Version:** 1.0
**Last updated:** 2026-12-15
**Depends on:** 04 (components), 05 (schema), 06 (API)
**Feeds:** 10 (what is created on which day), 11 (environment setup)

---

## 1. Why one repository

Mayfly has three kinds of artefact — application, environment definition, platform bootstrap —
and all three change together. A chart value added for a new application setting is useless
until the application reads it. Splitting them across repositories would turn a one-commit
change into a coordinated release, which for a project of this size buys nothing.

One repository also means the Argo CD source and the application source are the same commit,
so the pull request a reviewer reads contains everything that changed.

---

## 2. Complete directory tree

```text
mayfly/
├── README.md                          problem, diagram, quickstart, known limitations
├── Makefile                           the commands you actually type
├── .gitignore                         FIRST COMMIT — .env, *.tfstate, *.tfvars, __pycache__
├── .dockerignore
├── kind-config.yaml                   1 node, extraPortMappings 80/443, ingress-ready label
│
├── app/                               the demo application
│   ├── __init__.py
│   ├── main.py                        FastAPI app, routers, /healthz and /readyz
│   ├── config.py                      settings from environment; no literals
│   ├── db.py                          engine, session factory, select 1 for readiness
│   ├── models.py                      SQLAlchemy models — customer, orders, order_item
│   ├── schemas.py                     Pydantic request and response models
│   ├── routers/
│   │   ├── orders.py                  GET /api/orders, GET /api/orders/{id}
│   │   └── meta.py                    GET /api/meta
│   └── openapi.json                   committed; CI fails if it drifts from generated
│
├── migrations/                        Alembic
│   ├── env.py
│   ├── alembic.ini
│   ├── versions/
│   │   └── 0001_initial_schema.py
│   └── seed.sql                       fixtures from document 05 section 8
│
├── tests/
│   ├── conftest.py                    test database fixture
│   ├── test_orders.py                 total = 163.50 (TC-A2)
│   ├── test_health.py                 /healthz up, /readyz down when DB unreachable
│   └── test_openapi.py                committed spec matches generated
│
├── Dockerfile                         multi-stage, non-root, no secrets
├── docker-compose.yml                 app + PostgreSQL, the fast local loop
├── requirements.txt
├── requirements-dev.txt
│
├── console/                           read-only live web console (FastAPI + Jinja2)
│   ├── main.py                        FastAPI app, / and /api/environments
│   ├── k8s.py                         read-only Kubernetes client
│   ├── github.py                      read-only GitHub client
│   ├── models.py                      Pydantic response models
│   ├── templates/index.html           server-rendered table
│   ├── static/style.css               plain CSS
│   ├── requirements.txt
│   └── Dockerfile
│
├── charts/
│   ├── console/                       read-only console chart + least-privilege RBAC
│   └── api/
│       ├── Chart.yaml
│       ├── values.yaml                long-lived defaults
│       ├── values-preview.yaml        preview overrides
│       └── templates/
│           ├── _helpers.tpl
│           ├── deployment.yaml        probes per document 06 section 5
│           ├── service.yaml
│           ├── ingress.yaml           host from .Values.ingress.host
│           ├── postgres.yaml          StatefulSet + PVC + Service
│           ├── secret.yaml            DATABASE_URL, generated per release
│           ├── migrate-job.yaml       Helm pre-install/pre-upgrade hook
│           ├── resourcequota.yaml     only when preview.enabled
│           └── limitrange.yaml        only when preview.enabled
│
├── gitops/
│   ├── project.yaml                   AppProject 'previews' — restricts namespaces to pr-*
│   ├── application.yaml               the one long-lived environment
│   └── applicationset.yaml            THE pull request generator — the heart of the project
│
├── infra/                             Terraform, local providers only — no cloud
│   ├── providers.tf                   kubernetes + helm, context kind-mayfly
│   ├── main.tf                        namespaces, ingress-nginx, Argo CD, AppProject, secret
│   ├── variables.tf                   github_token (sensitive), base_domain
│   ├── outputs.tf
│   └── terraform.tfvars.example       committed; terraform.tfvars is NOT
│
├── scripts/
│   ├── orphans.py                     FR-13a — report, --delete to act
│   └── preview-url.sh                 derive the URL for a PR number
│
├── .github/
│   └── workflows/
│       ├── ci.yaml                    test, build, Trivy gate, push, comment URL
│       └── iac.yaml                   Checkov against infra/, helm lint, helm template
│
└── docs/
    ├── 01-product-requirements.md … 12-testing-strategy.md
    ├── consistency-report.md
    └── adr/
        ├── 0001-kind-not-managed-kubernetes.md
        ├── 0002-helm-over-kustomize.md
        ├── 0003-two-cleanup-mechanisms.md
        ├── 0004-argocd-installed-by-terraform.md
        ├── 0005-platform-stores-no-state.md
        ├── 0006-image-tag-is-commit-sha.md
        ├── 0007-postgres-per-preview.md
        ├── 0008-terraform-bootstraps-locally.md
        └── 0009-read-only-console.md
```

---

## 3. Purpose of each top-level directory

| Directory | Contains | The question it answers |
| --- | --- | --- |
| `app/` | The demo application | What runs inside an environment? |
| `migrations/` | Alembic revisions and fixtures | How does the schema get there? |
| `tests/` | Application tests | Does the application work? |
| `console/` | Read-only web console | What is the live Kubernetes + GitHub state of all previews? |
| `charts/` | Helm charts | What objects make up one environment or the console? |
| `gitops/` | Argo CD manifests | When is an environment created or destroyed? |
| `infra/` | Terraform | What must exist in the cluster before any environment can? |
| `scripts/` | Operational tools | What do I run when something is wrong? |
| `.github/` | Workflows | What happens on every commit? |
| `docs/` | This pack and the ADRs | Why is it built this way? |

**`charts/` and `gitops/` are deliberately separate.** The chart must stay installable by hand
with `helm upgrade --install` so it can be debugged without Argo CD in the way. Putting Argo
CD manifests inside the chart would make the chart depend on the tool that deploys it.

**`infra/` and `gitops/` are deliberately separate.** Terraform installs the platform once;
Argo CD manages environments continuously. Different lifecycles, different blast radius,
different failure modes.

---

## 4. Key files and their responsibilities

| File | Responsibility | Why it matters |
| --- | --- | --- |
| `gitops/applicationset.yaml` | Converts open labelled pull requests into Applications | **The single most important file.** Be able to explain every field |
| `gitops/project.yaml` | Restricts what generated Applications may create | Without it, a templating mistake could target `argocd` itself |
| `charts/api/templates/resourcequota.yaml` | Caps one environment | Prevents one pull request destabilising the cluster |
| `charts/api/templates/limitrange.yaml` | Default requests per container | **Without it the quota is not actually enforced** |
| `charts/api/templates/migrate-job.yaml` | Runs migrations before the app starts | Prevents a half-started environment |
| `.github/workflows/ci.yaml` | Build, gate, publish, comment | The build path in its entirety |
| `infra/main.tf` | Platform components | Makes "rebuild my cluster" one command |
| `scripts/orphans.py` | Finds environments Argo CD missed | The safety net (FR-13a) |
| `.gitignore` | Keeps secrets and state out of history | Must be the first commit, not the fourth |
| `kind-config.yaml` | Host port mappings | Without it, ingress is unreachable from the browser |

---

## 5. Environment variables

| Variable | Consumer | Source in MVP | Sensitive |
| --- | --- | --- | --- |
| `DATABASE_URL` | Application | Chart-rendered Kubernetes secret | Yes |
| `APP_ENV` | Application | Chart value — `preview` or `local` | No |
| `PR_NUMBER` | Application, for `/api/meta` | Chart value | No |
| `COMMIT_SHA` | Application, for `/api/meta` | Chart value, equals `image.tag` | No |
| `PREVIEW_BASE_DOMAIN` | Chart, scripts | Chart value, default `127.0.0.1.nip.io` | No |
| `GITHUB_TOKEN` | Actions | Provided automatically by GitHub | Yes, never stored |
| `MAYFLY_GITHUB_TOKEN` | Argo CD generator | Kubernetes secret, created by Terraform | Yes |
| `TF_VAR_github_token` | Terraform | Shell environment at apply time | Yes, never in `terraform.tfvars` |

**Nothing in this table is ever a literal in code or a committed file.** `terraform.tfvars` is
gitignored; `terraform.tfvars.example` carries placeholders and is committed.

---

## 6. Configuration files

| File | Format | Committed | Notes |
| --- | --- | --- | --- |
| `kind-config.yaml` | YAML | Yes | Cluster shape |
| `charts/api/values.yaml` | YAML | Yes | Long-lived defaults |
| `charts/api/values-preview.yaml` | YAML | Yes | Preview overrides |
| `infra/terraform.tfvars` | HCL | **No** | Holds the token |
| `infra/terraform.tfvars.example` | HCL | Yes | Placeholders |
| `infra/terraform.tfstate` | JSON | **No** | Contains secrets in plaintext |
| `alembic.ini` | INI | Yes | URL comes from the environment, not from here |
| `.env` | dotenv | **No** | Local development only |
| `app/openapi.json` | JSON | Yes | Contract governance (document 06 section 6) |

---

## 7. Makefile targets

The Makefile is the honest interface to the project. If a command is not here, it is not part
of the normal workflow.

| Target | What it does |
| --- | --- |
| `make dev` | `docker compose up` — app and PostgreSQL, no Kubernetes |
| `make test` | `pytest -q` |
| `make cluster` | Create the Kind cluster from `kind-config.yaml` |
| `make bootstrap` | `terraform -chdir=infra init && apply` |
| `make gitops` | Apply `gitops/project.yaml` and `gitops/applicationset.yaml` |
| `make up` | `cluster` then `bootstrap` then `gitops` — the whole platform from nothing |
| `make lint` | `helm lint`, `helm template`, `checkov -d infra/` |
| `make previews` | List `pr-*` namespaces |
| `make orphans` | `python scripts/orphans.py` — report only |
| `make reset` | `kind delete cluster --name mayfly` |

`make up` followed by `make reset` is the acceptance test for NFR-05, and the pair should be
run at least once before day 7 is called finished.

---

## 8. Naming conventions

| Thing | Convention | Example |
| --- | --- | --- |
| Python modules | `snake_case` | `order_service.py` |
| Helm templates | lowercase with hyphens | `migrate-job.yaml` |
| Helm values | `camelCase` nested | `preview.prNumber` |
| Kubernetes namespaces | `pr-<number>` | `pr-42` |
| Argo CD Applications | `preview-pr-<number>` | `preview-pr-42` |
| Image tags | full commit SHA, never `latest` | `9c1f0ab…` |
| Branches | `type/short-description` | `feat/order-totals` |
| ADRs | `NNNN-kebab-title.md` | `0003-two-cleanup-mechanisms.md` |

---

## 9. What is deliberately absent

| Not present | Why |
| --- | --- |
| `frontend/` | Mayfly has no UI (document 03 section 10) |
| `api/` for a platform control plane | The platform exposes no API (document 06 section 1) |
| A platform database or its migrations | The platform stores no state (document 05 section 1) |
| `terraform/aws/` | Terraform bootstraps locally; no cloud resources (ADR 0008) |
| `k8s/` raw manifests | Superseded by the chart after day 2; kept only transiently during learning |
| A second service | Phase 3 — proving the chart generalises |

Each absence is a decision recorded elsewhere in the pack, not an oversight.
