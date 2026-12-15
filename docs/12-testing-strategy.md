# 12 — Testing Strategy

**Version:** 1.0
**Last updated:** 2026-12-15
**Depends on:** 01 (acceptance criteria), 02 (Given/When/Then), 04 (failure modes), 06 (API)
**Feeds:** nothing — this is the last document in the chain

---

## 1. Testing philosophy

Mayfly is mostly configuration, not code. Conventional unit testing covers the smallest part
of the risk; the things most likely to break are the **boundaries between components** —
the Helm values contract, the naming convention, the generator's filter.

So the strategy is weighted differently from a normal application project:

| Layer | Share of the risk | Share of the test effort |
| --- | --- | --- |
| Application logic | Low | Low — a handful of unit tests |
| Rendered manifests | Medium | Medium — `helm template` assertions, cheap and fast |
| Component boundaries | **High** | **High** — the end-to-end scenarios |
| Failure behaviour | **High** | **High** — deliberately induced |

**Failure tests are first-class here.** A platform whose selling point is automatic cleanup
must be tested by breaking the cleanup path, not only by watching it work.

---

## 2. Test levels

| Level | Tool | Where it runs | Speed |
| --- | --- | --- | --- |
| Unit | pytest | Local, CI | Seconds |
| API | pytest + FastAPI TestClient | Local, CI | Seconds |
| Integration | pytest + docker compose | Local, CI | ~30 s |
| Image | Trivy, `docker run` | CI | ~30 s |
| Manifest | `helm lint`, `helm template` | Local, CI | Seconds |
| Policy | Checkov | CI | Seconds |
| Deployment | `kubectl` assertions | Local cluster | Minutes |
| Reconciliation | Argo CD status checks | Local cluster | Minutes |
| End-to-end | Manual, scripted checklist | Local cluster | ~10 minutes |

**End-to-end is manual in the MVP, and that is a deliberate scope decision.** Automating a
flow that requires opening and closing real pull requests needs a test GitHub repository and
a harness that would cost more than the sprint has. The checklist in section 12 is the
substitute, and automating it is a week-three item.

---

## 3. Unit tests

| ID | Test | Expected |
| --- | --- | --- |
| TC-A1 | `/healthz` returns 200 without touching the database | `{"status":"ok"}`; passes with PostgreSQL stopped |
| TC-A2 | Order total for the fixture order | `"163.50"` — `129.00 + 3 × 11.50` |
| TC-A3 | Total returned as a string, not a JSON number | Type is `str` |
| TC-A4 | Order with no items | Total is `"0.00"`, not an error |
| TC-A5 | Unknown order id | 404 with a `detail` field |
| TC-A6 | `order_id = 0` | 422 |
| TC-A7 | `order_id = "abc"` | 422 |
| TC-A8 | `/api/meta` reflects injected environment variables | `pr_number` and `commit_sha` match the environment |

**TC-A1 and TC-A3 are the two that matter.** TC-A1 guards the liveness/readiness distinction
that document 06 section 5 depends on; a liveness probe that touches the database restarts a
healthy app during a database outage. TC-A3 guards decimal precision — a float total will be
wrong by a cent eventually and the test is the only thing that will catch the regression.

---

## 4. API tests

| ID | Test | Expected |
| --- | --- | --- |
| TC-B1 | `/readyz` with the database reachable | 200, `{"database":"ok"}` |
| TC-B2 | `/readyz` with the database stopped | 503, `{"database":"unreachable"}` |
| TC-B3 | `GET /api/orders?status=paid` | Only paid orders |
| TC-B4 | `GET /api/orders?status=invalid` | 422 |
| TC-B5 | `GET /api/orders?limit=101` | 422 — the cap holds |
| TC-B6 | `GET /api/orders?limit=20&offset=0` | `count`, `limit`, `offset` present and correct |
| TC-B7 | Committed `openapi.json` matches the generated specification | Identical; CI fails on drift |
| TC-B8 | No error body contains `DATABASE_URL`, SQL or a stack trace | Assert on the 500 handler's output |

TC-B7 is contract governance: it turns an accidental API change into a visible diff on the
pull request rather than a surprise for a consumer.

---

## 5. Integration tests

Against docker compose, with real PostgreSQL.

| ID | Test | Expected |
| --- | --- | --- |
| TC-C1 | Migrations apply to an empty database | All three tables exist with the documented constraints |
| TC-C2 | Migrations applied twice | Second run is a no-op, not an error — the hook may re-run |
| TC-C3 | Seed data loaded twice | No duplicates; `on conflict do nothing` holds |
| TC-C4 | `quantity = 0` insert | Rejected by the check constraint |
| TC-C5 | `unit_price = -1` insert | Rejected by the check constraint |
| TC-C6 | `status = 'unknown'` insert | Rejected by the check constraint |
| TC-C7 | Deleting a customer | Orders and items cascade |
| TC-C8 | App starts before PostgreSQL is accepting connections | `/readyz` returns 503 and then recovers; no crash loop |

**TC-C2 and TC-C8 are the ones that matter in a preview context.** The migration hook can
re-run on upgrade, and on a loaded single node the application regularly starts before the
database is ready.

---

## 6. Docker image tests

| ID | Test | Expected |
| --- | --- | --- |
| TC-D1 | Image builds from a clean checkout | Succeeds |
| TC-D2 | Container runs as a non-root user | `docker run --rm <img> id -u` is not `0` |
| TC-D3 | Trivy at CRITICAL/HIGH with `--ignore-unfixed` | Exit 0 on the normal build |
| TC-D4 | Deliberately vulnerable base image | Trivy exits 1 and **nothing is pushed** |
| TC-D5 | No secret material in any layer | `docker history` and a grep of the filesystem find no token |
| TC-D6 | Image tag equals the commit SHA | Tag matches `github.sha`; no `latest` exists in the registry |

TC-D4 is the proof that the gate is a gate. Run it once, screenshot it, revert, and put the
screenshot in the README.

---

## 7. Helm validation

| ID | Test | Expected |
| --- | --- | --- |
| TC-H1 | `helm lint ./charts/api` | No errors |
| TC-H2 | `helm template` with default values | Valid YAML; no quota or limit range rendered |
| TC-H3 | `helm template` with `preview.enabled=true` | Quota and limit range **are** rendered |
| TC-H4 | `helm template` with `image.tag` unset | Fails with a clear message, not a chart producing `:` as a tag |
| TC-H5 | Rendered ingress host matches `pr-<n>.<base>` | String equality against the naming contract |
| TC-H6 | Rendered probes match document 06 section 5 | Paths, periods and thresholds as specified |
| TC-H7 | Migration job carries the Helm pre-install hook annotation | Present |
| TC-H8 | Rendered output contains no plaintext password | Grep the output |

**TC-H4 and TC-H5 defend the two internal contracts** that no compiler enforces. TC-H5 in
particular: if the chart and the pipeline's predicted URL ever disagree, every preview link
posted on a pull request is wrong, and nothing else in the system would notice.

---

## 8. Kubernetes deployment tests

Against the local cluster.

| ID | Test | Expected |
| --- | --- | --- |
| TC-K1 | `helm upgrade --install` into a fresh namespace | All pods reach Ready |
| TC-K2 | Hostname returns the app | 200 from the app, not a 404 from ingress |
| TC-K3 | Readiness gating | Stopping PostgreSQL removes the pod from service endpoints |
| TC-K4 | Rolling update | Changing `image.tag` replaces pods with no 5xx observed |
| TC-K5 | Namespace deletion | All objects including the PVC are removed |
| TC-K6 | Two previews simultaneously | Both reachable at their own hostnames, neither affecting the other |

TC-K6 is the test of the product's central claim. If it cannot pass because of node capacity
(risk DR3), record that explicitly rather than quietly skipping it.

---

## 9. GitHub Actions tests

| ID | Test | Expected |
| --- | --- | --- |
| TC-S1 | Pipeline on a normal commit | Green; image in GHCR tagged with the SHA |
| TC-S2 | Pipeline with a failing unit test | Red at the test step; no image built |
| TC-S3 | Pipeline with a vulnerable base image | Red at the Trivy step; **nothing pushed** |
| TC-S4 | Comment step | Exactly one comment, carrying the correct URL |
| TC-S5 | Second push to the same pull request | Comment **updated**, not duplicated |
| TC-S6 | `iac.yaml` with a Checkov violation | Red |
| TC-S7 | Workflow permissions | Only `contents: read`, `packages: write`, `pull-requests: write` |

TC-S5 is a small thing that looks sloppy if it fails — a pull request with eleven identical
bot comments.

---

## 10. Argo CD reconciliation tests

| ID | Test | Expected |
| --- | --- | --- |
| TC-G1 | Change a value in Git | Cluster follows with no local command |
| TC-G2 | Change a replica count with `kubectl` | Argo CD reports `OutOfSync`, then self-heals |
| TC-G3 | Invalid chart committed | Application shows `ComparisonError`; **nothing applied**, no partial state |
| TC-G4 | AppProject restriction | An Application templated to a non-`pr-*` namespace is refused |
| TC-G5 | Label removed from an open pull request | Environment pruned, same as a close |
| TC-G6 | Pull request reopened | Environment recreated |

TC-G4 tests the blast-radius control. It is the difference between a templating mistake
costing a preview and costing the `argocd` namespace.

---

## 11. Failure recovery tests

The most valuable section in this document. Each test deliberately induces a failure from
document 04 section 13.

| ID | Induced failure | How | Expected | Documented as |
| --- | --- | --- | --- | --- |
| TC-R1 | **Orphaned namespace** | Scale the ApplicationSet controller to zero, close a pull request, scale it back | Namespace survives; the orphan script reports it; `--delete` removes it | The reason the second cleanup mechanism exists |
| TC-R2 | Image not yet published | Label a pull request before its build finishes | `ImagePullBackOff`, then automatic recovery with no intervention | Expected transient state, in the README |
| TC-R3 | Expired generator token | Replace the secret with an invalid value | No new environments; **no alert** | **Known gap FS-04**; the test proves it is silent |
| TC-R4 | Quota exhaustion | Apply a pod requesting more than the quota | Rejected; reason visible on the ReplicaSet event | TC-Q1 |
| TC-R5 | Node capacity exhausted | Open more labelled pull requests than the node can hold | Later pods `Pending`; earlier previews unaffected | The documented concurrency ceiling |
| TC-R6 | Database pod killed | `kubectl delete pod` the PostgreSQL pod | `/readyz` goes 503, pod removed from endpoints, recovers on restart | TC-C8 at cluster level |
| TC-R7 | Cluster destroyed | `make reset` | `make up` reconstructs everything | NFR-05 |

**TC-R1 and TC-R3 are the two that are genuinely worth running.** TC-R1 is the only test that
justifies the orphan detector's existence, and TC-R3 proves a weakness rather than a strength
— which is exactly why it belongs in the suite. A test that documents a known gap is more
honest than a gap nobody wrote down.

---

## 12. End-to-end checklist

Run manually, in order, from a freshly created cluster. This is the MVP acceptance run and it
is what the demo recording captures.

| Step | Action | Expected | Criterion |
| --- | --- | --- | --- |
| E1 | `make reset && make up` | Cluster, ingress-nginx, Argo CD all ready | AC-9 |
| E2 | Open a pull request, no label | No `pr-*` namespace after 2 minutes | AC-4 |
| E3 | Add the `preview` label | `pr-N` namespace appears | AC-1 |
| E4 | Watch the pull request | One comment carrying the URL | AC-8 |
| E5 | Open the URL | 200, branch's code, `/api/meta` shows the right SHA | AC-2 |
| E6 | Push a second commit | Same namespace, new tag, no `pr-N` duplicate | AC-3 |
| E7 | `kubectl describe quota -n pr-N` | Quota in force | AC-5 |
| E8 | Apply an oversized pod | Rejected, reason readable | AC-5 |
| E9 | Vulnerable base image on a branch | Pipeline red, nothing published | AC-6 |
| E10 | Scale the controller to zero, close the pull request, restore | Namespace orphaned; script reports it | AC-10 |
| E11 | Open and close a pull request normally | Namespace removed | AC-7 |
| E12 | `make reset && make up`, repeat E3–E5 | Identical behaviour | AC-11 |

---

## 13. Coverage against failure modes

| Failure mode (doc 04 §13) | Covered by | Automated? |
| --- | --- | --- |
| Image not yet published | TC-R2 | No |
| Build fails | TC-S2 | Yes |
| Scan fails | TC-S3, TC-D4 | Yes |
| Chart renders invalid manifests | TC-G3, TC-H4 | Partly |
| Quota exceeded | TC-R4 | No |
| Node out of resources | TC-R5 | No |
| **GitHub token expires** | TC-R3 | No — **and there is no detection, which is the finding** |
| Argo CD down at close | TC-R1 | No |
| Cluster lost | TC-R7 | No |

Every row marked "No" is a manual test. That is an accurate reflection of the MVP, not an
aspiration to fix within the seven days.

---

## 14. What is not tested, and why

| Not tested | Reason |
| --- | --- |
| Load or performance | No performance requirement exists; inventing a threshold would make the result meaningless |
| Security penetration | Out of scope for a loopback cluster; the gaps are documented rather than probed |
| Browser compatibility | There is no UI |
| Concurrency beyond two previews | Node capacity prevents it (DR3); the ceiling is stated with its arithmetic instead |
| Fork pull requests | Explicitly unsupported (EC-09) |
| Disaster recovery of preview data | Preview data is disposable by design (document 05 section 9) |

---

## 15. MVP release checklist

Sign-off. Every box must be ticked from a clean state, not from the state things were built in.

**Functional**
- [ ] All twelve end-to-end steps (section 12) pass
- [ ] All eleven acceptance criteria in document 01 section 13 demonstrated
- [ ] TC-R1 run and the orphan detector proven
- [ ] TC-D4 run, screenshotted, and reverted

**Quality**
- [ ] `pytest -q` green
- [ ] `helm lint` and `helm template` clean
- [ ] `checkov -d infra/` clean, or every skip annotated with a reason
- [ ] Committed `openapi.json` matches generated (TC-B7)

**Security**
- [ ] `git log -p | grep -iE 'password|token|secret|BEGIN .*PRIVATE'` returns nothing meaningful
- [ ] No `terraform.tfstate` or `.env` in history
- [ ] Container runs as non-root (TC-D2)
- [ ] No `latest` tag anywhere (TC-D6)

**Documentation**
- [ ] README: problem, diagram, quickstart, screenshots, limitations
- [ ] Eight ADRs written
- [ ] Known limitations stated plainly — no auth, no NetworkPolicy, ~6 preview ceiling, 60-second polling latency, silent token expiry
- [ ] Demo recording under four minutes

**Reproducibility**
- [ ] `make reset && make up` from a clean machine produces a working preview
- [ ] The rebuild was timed, and the number is in the README
- [ ] A second person, or you after a week away, can follow the README without asking a question
