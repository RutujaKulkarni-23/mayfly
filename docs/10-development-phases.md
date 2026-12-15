# 10 — Development Phases

**Version:** 1.0
**Last updated:** 2026-12-15
**Depends on:** 07 (files to create), 09 (scope, estimates, cut order)
**Feeds:** 11 (setup detail), 12 (testing checkpoints)

---

## 1. How to read this plan

Seven days, 2–3 hours each. Each day has a **definition of done** that is a thing you can
observe, not a feeling of progress. If a day's definition of done is unmet, carry it into the
next day rather than moving on — every later day depends on the earlier ones (document 09
section 6).

Document 09 section 3 is clear that the full Must list does not fit the budget. This plan is
written against the **reduced** scope, with the cut items (Checkov, migration hook, Terraform)
marked as stretch inside the days they belong to.

**Day 0 is unavoidable and is not one of the seven.** Do it the evening before.

---

## Day 0 — Setup, 1–2 hours, before the sprint

Not development. If this is skipped, it consumes day 1 instead.

| Task | Verification |
| --- | --- |
| Install WSL2 with Ubuntu | `wsl -l -v` shows Ubuntu at version 2 |
| Install Docker Desktop, enable the WSL2 backend | `docker run hello-world` works **inside** WSL2 |
| Install `kubectl`, `kind`, `helm`, `python3`, `git` inside WSL2 | Each responds to `version` |
| Create the GitHub repository, public | Exists |
| Clone into the Linux filesystem (`~/src/mayfly`), **not** `/mnt/c` | `pwd` shows a path under `/home` |
| Commit `.gitignore` as the **first** commit | `git log` has exactly one commit |
| Create the `preview` label in the repository | Visible in the labels list |
| Create a read-only PAT with pull request read scope | Stored outside the repository |
| **Verify `nip.io` resolves** (assumption EA5) | `nslookup pr-1.127.0.0.1.nip.io` returns `127.0.0.1` |

The last row is the one that silently ruins day 2 if skipped.

---

## Day 1 — The application

**Objective:** a containerised FastAPI service talking to PostgreSQL.

**Concepts:** image versus container; why configuration comes from the environment; what a
health endpoint is for; why liveness and readiness differ.

| Task | Files |
| --- | --- |
| FastAPI app: `/healthz`, `/readyz`, `GET /api/orders/{id}`, `/api/meta` | `app/main.py`, `app/routers/*` |
| SQLAlchemy models for the three tables in document 05 | `app/models.py`, `app/db.py` |
| Settings read from the environment, no literals | `app/config.py` |
| One pytest asserting the order total is `163.50` | `tests/test_orders.py` |
| Multi-stage Dockerfile, non-root user | `Dockerfile` |
| Compose file running app plus PostgreSQL | `docker-compose.yml` |

**Commands**
```bash
uvicorn app.main:app --reload
pytest -q
docker build -t mayfly-api:dev .
docker compose up
curl localhost:8000/healthz
curl localhost:8000/api/orders/1
```

**Expected output:** `/healthz` returns 200 from inside the container; `/api/orders/1` returns
a total of `"163.50"`.

**Debugging:** if the app cannot reach PostgreSQL, the host is the compose *service name*, not
`localhost` — inside a container `localhost` is the container itself. This is the most common
first-day mistake.

**Commit:** `feat: containerised FastAPI service with health endpoints`

**Done when:** every container can be deleted and one command brings back a working API.

---

## Day 2 — Kubernetes by hand, then Helm

**Objective:** the app running on Kind, reachable at a wildcard-DNS hostname, deployed by Helm.

**Concepts:** pod, deployment, service, namespace, ingress; desired versus actual state; why
anyone templates YAML.

| Task | Files |
| --- | --- |
| Kind config with `extraPortMappings` for 80 and 443 | `kind-config.yaml` |
| Install ingress-nginx (by `kubectl` today; Terraform on day 6) | — |
| Deploy with hand-written manifests **first** | `k8s/` (transient) |
| Convert to a chart parametrising namespace, tag and host | `charts/api/**` |

**Commands**
```bash
kind create cluster --name mayfly --config kind-config.yaml
kind load docker-image mayfly-api:dev --name mayfly
kubectl apply -f k8s/
kubectl get pods -w
helm template ./charts/api        # read the output before installing anything
helm upgrade --install api ./charts/api -n demo --create-namespace
```

**Expected output:** `http://api.127.0.0.1.nip.io/healthz` returns 200 in a browser.

**Debugging:** `kubectl describe pod` before `kubectl logs` — describe shows scheduling and
image-pull failures that logs cannot, because a pod that never started has no logs.
`ImagePullBackOff` on Kind almost always means a forgotten `kind load docker-image`.

**Commit:** `feat: helm chart deploying the api to kind with ingress`

**Done when:** you can explain what `helm template` rendered, and why the hostname resolves
with no DNS configuration.

> Writing the manifests by hand before the chart is deliberate. It is what makes the chart
> comprehensible an hour later, and it is the difference between using Helm and copying it.

---

## Day 3 — The pipeline

**Objective:** every commit produces a tested, scanned, immutably tagged image.

**Concepts:** CI; why a commit SHA and never `latest`; a gate versus a report; exit codes.

| Task | Files |
| --- | --- |
| Workflow: checkout, install, pytest | `.github/workflows/ci.yaml` |
| Build tagged `${{ github.sha }}`, push to GHCR | same |
| Trivy **between** build and push, blocking | same |
| Prove the gate by pinning a vulnerable base image, then revert | `Dockerfile` |

**Commands**
```bash
# in the workflow
docker build -t ghcr.io/<owner>/mayfly-api:${{ github.sha }} .
trivy image --severity CRITICAL,HIGH --exit-code 1 ghcr.io/<owner>/mayfly-api:${{ github.sha }}
```

**Expected output:** a green run and an image in GHCR tagged with the commit SHA; and, on the
deliberate test, a red run with nothing published.

**Debugging:** push permission errors usually mean the workflow's `permissions:` block is
missing `packages: write`. Read a failing step from the bottom up; the real error is rarely
the last line.

**Commit:** `ci: test, build, scan and publish image tagged by commit`

**Done when:** you have a screenshot of the scan blocking a build. That screenshot goes in
the README.

---

## Day 4 — GitOps for one environment

**Objective:** a commit changes the cluster with no local command.

**Concepts:** imperative versus declarative; reconciliation; drift; `Synced` versus `Healthy`,
and why something can be both and still broken.

| Task | Files |
| --- | --- |
| Install Argo CD into the cluster | — |
| `AppProject` restricting previews to `pr-*` namespaces | `gitops/project.yaml` |
| One `Application` pointing at `charts/api` | `gitops/application.yaml` |
| Change `replicaCount` in Git; watch it apply | — |
| Change it with `kubectl`; watch Argo CD report drift | — |

**Commands**
```bash
kubectl create namespace argocd
# apply the Argo CD install manifest per its getting-started guide
kubectl -n argocd port-forward svc/argocd-server 8080:443
kubectl apply -f gitops/project.yaml -f gitops/application.yaml
kubectl get applications -n argocd
```

**Expected output:** editing `values.yaml` and pushing changes the running deployment, with no
local command.

**Debugging:** if the Application syncs but no pods appear, read its status conditions — the
error is usually a chart rendering failure that `helm template` reproduces locally.

**Commit:** `feat: argo cd managing the api deployment from git`

**Done when:** you can say out loud what Argo CD does when someone edits the cluster by hand.

---

## Day 5 — The feature

**This is the project. Protect this day.** If days 1–4 overran, do day 5 before anything else.

**Objective:** a labelled pull request produces an environment; closing it removes one.

**Concepts:** ApplicationSet and generators; templating from pull request metadata; namespace
creation and pruning.

| Task | Files |
| --- | --- |
| Store the PAT as a Kubernetes secret | — |
| `ApplicationSet` with the pull request generator, filtered to the `preview` label | `gitops/applicationset.yaml` |
| Template: name `preview-pr-{{number}}`, namespace `pr-{{number}}`, tag `{{head_sha}}`, host `pr-{{number}}.127.0.0.1.nip.io` | same |
| Sync policy: automated, `prune: true`, `CreateNamespace=true` | same |
| `requeueAfterSeconds: 60` | same |
| Open a test pull request with the label; close it | — |

**Template variables available:** `number`, `branch`, `head_sha`, `head_short_sha`, `labels`.

**Commands**
```bash
kubectl -n argocd create secret generic mayfly-github-token --from-literal=token=<pat>
kubectl apply -f gitops/applicationset.yaml
kubectl get applications -n argocd -w
kubectl get ns | grep '^pr-'
```

**Expected output:** `pr-1.127.0.0.1.nip.io` serves the branch's code; closing the pull
request removes the namespace.

**Debugging:** nothing happening is the usual first result, and it is usually the polling
interval rather than a bug — the default is 30 minutes. Confirm `requeueAfterSeconds: 60`. If
the Application appears but will not sync, `CreateNamespace=true` is missing from the sync
options.

**Commit:** `feat: ephemeral preview environment per labelled pull request`

**Done when:** you have **recorded the full loop on screen today**. Not on day 7. This is the
moment it works, and risk DR6 says something will have broken by Sunday.

---

## Day 6 — Guardrails

**Objective:** bounded environments, a URL on the pull request, and the platform installed
from code.

| Task | Files | Stretch? |
| --- | --- | --- |
| `ResourceQuota` and `LimitRange` on preview namespaces | `charts/api/templates/{resourcequota,limitrange}.yaml` | No — never cut |
| Prove the quota by applying an oversized pod | — | No |
| Workflow step upserting the predicted URL comment | `.github/workflows/ci.yaml` | Cut order 3 |
| Orphan-detection script, report-only | `scripts/orphans.py` | Cut order 4 |
| Terraform bootstrap of ingress-nginx and Argo CD | `infra/**` | Cut order 5 |
| Checkov against `infra/` in CI | `.github/workflows/iac.yaml` | Cut order 1 |

**Commands**
```bash
kubectl describe quota -n pr-1
kubectl apply -f tests/fixtures/oversized-pod.yaml -n pr-1   # expect rejection
python scripts/orphans.py
terraform -chdir=infra init && terraform -chdir=infra plan
checkov -d infra/
```

**Expected output:** the oversized pod is rejected with a readable reason; a pull request
comment carries the URL.

**Debugging:** if pods stop scheduling in preview namespaces after adding the `LimitRange`,
the default requests are larger than the quota allows. The rejection event appears on the
**ReplicaSet**, not the Deployment — the place people forget to look.

**Commit:** `feat: resource quotas, url comment and terraform bootstrap`

**Done when:** you can show the quota rejecting a pod. That screenshot is worth more than the
quota itself.

---

## Day 7 — Make it legible

**Never cut.** An undocumented working system and a broken one are indistinguishable to anyone
who was not there.

| Task | Files |
| --- | --- |
| README to the structure in document 07 | `README.md` |
| Architecture diagram (the Mermaid from document 04) | `README.md`, `docs/` |
| Eight ADRs | `docs/adr/0001…0008` |
| Known limitations stated plainly | `README.md` |
| **Delete the cluster and rebuild from your own README**, timed | — |
| Final demo cut, under four minutes | — |

**Commands**
```bash
kind delete cluster --name mayfly
# then follow README.md from line one, timing it
```

**Done when:** a stranger could go from `git clone` to a working preview using only the README.

The limitations section is not an apology. "No auth because loopback-only; no NetworkPolicy,
so isolation is compute and data but not network; roughly six concurrent previews on one node,
and here is the arithmetic; up to 60 seconds of polling latency" is the most credible page in
the repository.

---

## 2. Dependencies between days

```mermaid
flowchart LR
    D0["Day 0 setup"] --> D1["Day 1 app"]
    D1 --> D2["Day 2 helm on kind"]
    D1 --> D3["Day 3 pipeline"]
    D2 --> D4["Day 4 argo cd"]
    D3 --> D5["Day 5 applicationset"]
    D4 --> D5
    D5 --> D6["Day 6 guardrails"]
    D5 --> D7["Day 7 documentation"]
    D6 --> D7
```

Day 5 needs both day 3 and day 4. It is the only convergence point, and the reason a slip
anywhere before it threatens the whole sprint.

---

## 3. Testing checkpoints

| Checkpoint | Day | Passing looks like | Test case |
| --- | --- | --- | --- |
| Unit tests | 1 | `pytest -q` green; total is `163.50` | TC-A2 |
| Chart renders | 2 | `helm template` output valid and readable | TC-H1 |
| Ingress routing | 2 | Hostname returns the app, not a 404 from ingress | TC-K2 |
| Scan gate | 3 | Vulnerable base image gives a red pipeline, nothing published | TC-S1 |
| Reconciliation | 4 | Git change propagates with no local command; drift reported | TC-G1 |
| Preview create | 5 | `pr-N` exists, URL returns 200 | TC-P1 |
| Preview update | 5 | Second commit updates the same namespace | TC-P2 |
| Preview destroy | 5 | Namespace gone after close | TC-P3 |
| Quota enforcement | 6 | Oversized pod rejected, reason visible | TC-Q1 |
| Orphan detection | 6 | Script reports a namespace whose PR is closed | TC-R1 |
| Clean rebuild | 7 | Cluster reconstructed from the README alone | TC-E2 |

---

## 4. Weeks 2–3

| Week | Theme | Items | Why this order |
| --- | --- | --- | --- |
| 2 | Close the honesty gaps | S1 reaper, S4 NetworkPolicy, S5 controller alerting, plus any day-6 cuts | Each one closes a limitation the README currently admits |
| 3 | Make it observable and prove it generalises | C1 Prometheus and Grafana, C2 Loki, S2 seeding, a second workload with no HTTP endpoint | Observability needs something to observe; generality needs a second service |

**Week 2 before week 3 is deliberate.** Dashboards over a platform with a known cleanup gap
are decoration. Fixing the gap first means the dashboard shows something trustworthy.

**The highest-value week-two work is not on this list:** deliberately break something — kill
a node, fill a disk, close a pull request while Argo CD is stopped — and write a one-page
postmortem. It is the rarest artefact in a portfolio project and the one that produces the
best interview answers.

---

## 5. Production roadmap

| Phase | Change | Prerequisite |
| --- | --- | --- |
| Shared cluster | Identity-aware proxy in front of previews; real DNS; TLS via cert-manager | A reachable cluster |
| Data | Shared PostgreSQL with schema-per-preview, replacing the pod-per-preview design | ADR 0007 revisited |
| Supply chain | Image signing with admission verification | A policy engine |
| Scale | Eviction policy when capacity is contended | The condition in document 08 section 4.1 |
| Multi-service | Backstage scaffolder templates, once a catalog would have real entries | Several services on the platform |

Backstage appears here and nowhere earlier. A catalog with one service in it is a web page,
not a developer portal.
