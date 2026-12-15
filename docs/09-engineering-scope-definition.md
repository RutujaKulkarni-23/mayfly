# 09 — Engineering Scope Definition

**Version:** 1.0
**Last updated:** 2026-12-15
**Depends on:** 01 (MoSCoW priorities), 04 (architecture), 07 (structure)
**Feeds:** 10 (roadmap), 12 (release checklist)

---

## 1. Scope statement

Mayfly's MVP is **one local Kind cluster that creates one isolated namespace per labelled
GitHub pull request, deploys a FastAPI service and PostgreSQL into it via Argo CD and Helm,
exposes it on a unique hostname, and removes it when the pull request closes.**

Anything that does not serve that sentence is out of scope for the seven days.

---

## 2. MoSCoW breakdown

### Must have — the MVP is not complete without these

| ID | Feature | Requirement | Estimate |
| --- | --- | --- | --- |
| M1 | FastAPI app with `/healthz`, `/readyz`, one real endpoint, PostgreSQL | FR-04 | 2.5 h |
| M2 | Dockerfile, multi-stage, non-root; docker-compose local loop | FR-06 | 1 h |
| M3 | Kind cluster config with host port mappings | NFR-07 | 0.5 h |
| M4 | Helm chart rendering both long-lived and preview deployments | FR-03, FR-04 | 3 h |
| M5 | Ingress with wildcard-DNS hostname per environment | FR-05 | 1 h |
| M6 | GitHub Actions: test, build, Trivy gate, push by SHA | FR-06, FR-07 | 2 h |
| M7 | PR comment carrying the predicted URL | FR-10 | 0.5 h |
| M8 | Terraform bootstrap: ingress-nginx, Argo CD, AppProject, secret | FR-12 | 2 h |
| M9 | Argo CD Application for the long-lived environment | — | 1 h |
| M10 | **ApplicationSet with the pull request generator** | FR-01, FR-02, FR-09, FR-11 | 3 h |
| M11 | ResourceQuota and LimitRange on preview namespaces | FR-08 | 1 h |
| M12 | Alembic migration run by a Helm hook | — | 1.5 h |
| M13 | Orphan-detection script, report-only by default | FR-13a | 1 h |
| M14 | Checkov against `infra/` in CI | — | 0.5 h |
| M15 | README, architecture diagram, 8 ADRs, demo recording | NFR-05 | 2.5 h |
| | **Total** | | **23 h** |

### Should have — week two

| ID | Feature | Requirement |
| --- | --- | --- |
| S1 | Automated reaper CronJob | FR-13b |
| S2 | Database seeding with fixtures | FR-14 |
| S3 | Webhook-driven reconciliation | NFR-01 |
| S4 | Default-deny NetworkPolicy per preview namespace | closes the FR-18 gap |
| S5 | Alerting on ApplicationSet controller errors | closes FS-04 |

### Could have — week three

| ID | Feature | Requirement |
| --- | --- | --- |
| C1 | Prometheus and Grafana: environment count, age, resource use | FR-15 |
| C2 | Fluent Bit and Loki: per-environment logs | FR-16 |
| C3 | Argo CD Notifications replacing the predicted-URL comment | improves FR-10 |
| C4 | Automated smoke test before the URL is published | — |

### Won't have — not in any planned phase

| Feature | Reason |
| --- | --- |
| Authentication on preview URLs | Loopback-only cluster; phase 4 if ever shared |
| Multi-cluster or multi-cloud | Explicitly excluded by the brief |
| A platform web UI | The pull request is the interface (document 03 section 10) |
| A platform control-plane API | No requirement calls for one (document 06 section 1) |
| A platform datastore | Would create a third source of truth (document 05 section 1) |
| A scoring engine | No decision in the product needs one (document 08) |
| Fork pull request support | Secrets are unavailable to fork workflows (EC-09) |
| AI features | No requirement calls for one |

---

## 3. The feasibility problem, stated plainly

**Must-have estimate: 23 hours. Available: 17–21 hours.** The MVP as specified does not fit,
by roughly 2–6 hours — and that is before any debugging, which for a beginner meeting
Kubernetes for the first time is the dominant cost rather than a contingency.

Three things make this survivable rather than fatal:

1. **The estimates assume no prior exposure.** M4 and M10 will take longer than estimated the
   first time and much less on any repeat.
2. **The documentation is already written.** Decision C1 moved the pack outside the sprint, so
   the 23 hours is implementation only, against a specification that already exists. This is
   worth more than it sounds: most beginner overruns come from deciding while building.
3. **There is a defined cut order** (section 7) that protects the demonstrable core.

**What must not happen** is arriving at day 7 with eleven of fifteen items half-done. A
smaller MVP that works end to end is worth far more than a larger one that does not.

---

## 4. Technical constraints

| Constraint | Consequence |
| --- | --- |
| Windows host | All work inside WSL2; the repository must live in the Linux filesystem, not `/mnt/c` |
| Single-node Kind cluster | Concurrency ceiling of roughly six previews; no node-failure scenarios possible |
| 2–3 hours per day | No task may require an unbroken block longer than that; each day must end committable |
| Beginner skill level | Favour the well-documented path over the elegant one every time |
| No cloud budget | Terraform uses local providers only; registry is GHCR |
| Loopback-only cluster | No inbound webhooks, so polling reconciliation in the MVP; no TLS |
| GitHub free tier | Public repository for free GHCR and Actions minutes |

---

## 5. Engineering assumptions

Assumptions about the *build*, distinct from the product assumptions in document 01 section 3.

| ID | Assumption | If wrong |
| --- | --- | --- |
| EA1 | Docker Desktop with the WSL2 backend works on the machine | Everything stops; no fallback within the plan |
| EA2 | The repository can be public | GHCR and Actions become billable; registry decision reopens |
| EA3 | A single Kind node can run Argo CD, ingress-nginx and 2–3 previews concurrently | Demonstrating concurrency becomes impossible; demo shows one at a time |
| EA4 | A read-only PAT suffices for the generator | Fall back to a GitHub App, costing roughly 2 hours |
| EA5 | `nip.io` resolves from the development machine | Some corporate DNS blocks it; fall back to `/etc/hosts`, losing the no-setup property |
| EA6 | Antigravity accelerates boilerplate without introducing code that cannot be explained | Review burden rises; the interview value falls |

**EA5 is the one most likely to surprise.** Test that `pr-1.127.0.0.1.nip.io` resolves on day
1, before building anything that depends on it.

---

## 6. Dependencies

### External, outside the project's control

| Dependency | Used for | Failure impact |
| --- | --- | --- |
| GitHub (repo, Actions, GHCR, API) | Everything | Total — no fallback |
| `nip.io` or `sslip.io` | Hostname resolution | High; `/etc/hosts` fallback (EA5) |
| Docker Hub / registry mirrors | Base images, Argo CD and ingress-nginx charts | Medium; rate limits can stall a day |
| Argo CD project | Generator behaviour | Low |

### Internal, between work items

```mermaid
flowchart LR
    M1["M1 app"] --> M2["M2 container"]
    M2 --> M4["M4 helm chart"]
    M3["M3 kind"] --> M8["M8 terraform bootstrap"]
    M4 --> M5["M5 ingress"]
    M2 --> M6["M6 pipeline"]
    M6 --> M7["M7 PR comment"]
    M8 --> M9["M9 argo application"]
    M4 --> M9
    M9 --> M10["M10 applicationset"]
    M6 --> M10
    M4 --> M11["M11 quota"]
    M4 --> M12["M12 migrations"]
    M10 --> M13["M13 orphan script"]
    M8 --> M14["M14 checkov"]
    M10 --> M15["M15 docs and demo"]
```

**M10 has the most upstream dependencies and is the only item whose absence makes the project
pointless.** Everything before it is foundation; everything after it is finishing. This is why
the day plan protects day 5.

---

## 7. Cut order under time pressure

Cut in this sequence, top first. Each cut is survivable; the reason is stated so the decision
can be made quickly on the day.

| Order | Cut | Why it is safe |
| --- | --- | --- |
| 1 | M14 Checkov | One CI step; add in week two |
| 2 | M12 migration hook | Create tables on startup instead; note the shortcut in the README |
| 3 | M7 PR comment | Derive the URL by hand in the demo; say automating it is next |
| 4 | M13 orphan script | Replace with a documented `kubectl` procedure only |
| 5 | M8 Terraform bootstrap | Install Argo CD and ingress-nginx with `kubectl`; Terraform moves to week two |

**Never cut:** M10 (the feature), M11 (the quota — it is the governance story), M15 (day 7).
An undocumented working system and a broken one look identical to anyone who was not there.

---

## 8. Trade-offs accepted

| Trade-off | Chosen | Given up | Recorded in |
| --- | --- | --- | --- |
| Kind over managed Kubernetes | Zero cost, fast reset | Cloud realism, real DNS, autoscaling | ADR 0001 |
| Polling over webhooks | No inbound exposure, works on loopback | Up to 60 seconds of latency | Document 04 section 7 |
| Predicted URL over verified URL | No coupling between build and deploy | The link is briefly dead | ADR 0003 context, decision D3 |
| PostgreSQL per preview | Complete data isolation, simple | Memory cost, low concurrency ceiling | ADR 0007 |
| Namespace isolation without NetworkPolicy | One less thing in week one | Previews can reach each other over the network | Document 04 section 15 |
| Argo CD installed by Terraform | Debuggable, reproducible | Not self-managed, which is the mature pattern | ADR 0004 |
| Manual orphan detection | Honest coverage at near-zero cost | Not automatic; a human must run it | Decision D5 |
| One application | Fits the time | Does not prove the chart generalises | Phase 3 |

Each row is a question an interviewer could ask. The value of recording them is that the
answer is already prepared and is a decision rather than an omission.

---

## 9. Risks specific to delivery

| ID | Risk | Likelihood | Response |
| --- | --- | --- | --- |
| DR1 | Day 2 overruns on Kubernetes fundamentals | High | Accept; take the time from day 6 |
| DR2 | Day 5 generator authentication fails | Medium | Budget a full session; the fallback is a GitHub App (EA4) |
| DR3 | Single node cannot run two previews at once | Medium | Demonstrate sequentially; state the ceiling with the arithmetic |
| DR4 | Docker Desktop or WSL2 breaks mid-week | Low | No in-plan mitigation; would end the sprint |
| DR5 | Generated code that cannot be explained | Medium | Read every file before committing; `applicationset.yaml` line by line |
| DR6 | Demo not recorded until day 7, by which time something has broken | Medium | **Record on day 5, when it first works** |

DR6 is the cheapest risk to eliminate and the most commonly realised.

---

## 10. Definition of Done

### For a single work item

- [ ] It works from a clean state, not only from the state it was built in
- [ ] Its configuration is committed; nothing exists only on the machine
- [ ] No secret is in the commit or in the history
- [ ] The author can explain every line to someone else
- [ ] It is reflected in the README if it changes how the project is run

### For the MVP

- [ ] All eleven acceptance criteria in document 01 section 13 demonstrated
- [ ] `make up` from a bare machine produces a working preview
- [ ] `make reset` then `make up` reproduces it
- [ ] Demo recorded, under four minutes
- [ ] README states the known limitations — no auth, no NetworkPolicy, ~6 preview ceiling, polling latency
- [ ] Eight ADRs written
- [ ] No `latest` tag anywhere
- [ ] `git log -p | grep -i -E 'password|token|secret'` returns nothing meaningful

---

## 11. Seven-day feasibility assessment

| Question | Answer |
| --- | --- |
| Does the Must list fit the budget? | **No** — 23 hours estimated against 17–21 available |
| Does a reduced MVP fit? | Yes — cutting items 1–3 from section 7 brings it to roughly 19 hours |
| What is the minimum that is still worth showing? | M1–M6, M9–M11, M15: app, chart, pipeline, GitOps, the generator, quota, documentation |
| What is the single point of failure in the plan? | M10. Without the generator there is no project, only a deployment tutorial |
| Is day 7 protected? | It must be. It is listed as never-cut |
| Most likely actual outcome | A working core by day 5–6, with Terraform and Checkov slipping to week two |

**Honest summary.** The seven days produce a working ephemeral-environment platform if the
scope is cut as planned and day 5 is protected. They do not produce every item on the Must
list. Planning for the reduced outcome from the start is the difference between finishing and
being caught out on day 6.
