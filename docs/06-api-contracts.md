# 06 — API Contracts

**Version:** 1.0
**Last updated:** 2026-12-15
**Depends on:** 04 (architecture), 05 (schema)
**Feeds:** 12 (API tests)

---

## 1. API overview, and what Mayfly does not expose

There are three HTTP surfaces in this system. Only one of them is written for Mayfly, and it
belongs to the demo application rather than to the platform.

| Surface | Owner | Written here? | In the MVP? |
| --- | --- | --- | --- |
| Demo application REST API | This project | Yes | Yes |
| Argo CD API and web UI | Argo CD | No | Yes, port-forwarded, not exposed |
| ApplicationSet webhook receiver | Argo CD | No | **No** — phase 2 |

**The Mayfly platform has no control-plane API.** There is no `POST /environments`, no
`DELETE /environments/42`, no listing endpoint. This follows directly from the architecture:
environments are created by labelling a pull request and destroyed by closing it, and the
inventory is the set of `pr-*` namespaces. An API would be a second way to do something that
already has a way, and it would create exactly the third source of truth that document 05
rejects.

Specifying a platform API here would contradict documents 03, 04 and 05. It is therefore
deliberately absent, and the rest of this document covers the demo application's contract and
the external interfaces Mayfly consumes.

---

## 2. Demo application API

**Base URL in a preview:** `http://pr-<number>.127-0-0-1.sslip.io`
**Base URL locally:** `http://localhost:8000`
**Content type:** `application/json` throughout
**Authentication:** none. The MVP runs on loopback only (FR-17 is Won't). Every endpoint is
unauthenticated, and this is acceptable only because of that constraint.

### 2.1 Endpoint summary

| Method | Path | Purpose | Auth |
| --- | --- | --- | --- |
| `GET` | `/healthz` | Liveness — is the process up? | None |
| `GET` | `/readyz` | Readiness — is the database reachable? | None |
| `GET` | `/api/orders/{order_id}` | One order with its computed total | None |
| `GET` | `/api/orders` | List orders, optionally filtered by status | None |
| `GET` | `/api/meta` | Which commit and which preview this is | None |

Five endpoints. `/api/meta` exists because a reviewer needs to confirm they are looking at the
right preview, which is a real requirement (US-R2) rather than decoration.

---

### 2.2 `GET /healthz`

Liveness. Must not touch the database — a liveness probe that fails when the database is down
causes Kubernetes to restart a healthy application, which makes an outage worse.

**200**
```json
{ "status": "ok" }
```

Never returns a non-200 while the process is running.

---

### 2.3 `GET /readyz`

Readiness. Executes `select 1` against PostgreSQL. Used by the Kubernetes readiness probe, so
the pod is removed from the service endpoints while the database is unreachable.

**200**
```json
{ "status": "ready", "database": "ok" }
```

**503**
```json
{ "status": "not_ready", "database": "unreachable" }
```

**The distinction between `/healthz` and `/readyz` is load-bearing.** Document 02 US-R3 and
the interview material both depend on it: "Argo CD says Healthy but the app returns 500" is
usually a probe that checks the wrong thing.

---

### 2.4 `GET /api/orders/{order_id}`

| Parameter | In | Type | Rules |
| --- | --- | --- | --- |
| `order_id` | path | integer | Required, `>= 1` |

**200**
```json
{
  "id": 1,
  "status": "paid",
  "customer": { "id": 1, "name": "Priya Raman" },
  "items": [
    { "description": "Mechanical keyboard", "quantity": 1, "unit_price": "129.00" },
    { "description": "USB-C cable",         "quantity": 3, "unit_price": "11.50" }
  ],
  "total": "163.50"
}
```

`unit_price` and `total` are **strings**, not JSON numbers. JSON numbers are IEEE 754 doubles
in most parsers, which cannot represent decimal currency exactly. The database column is
`numeric(12,2)` (document 05) and the API preserves that precision as a decimal string.

**404** — order does not exist
```json
{ "detail": "Order 999 not found" }
```

**422** — `order_id` not a positive integer (FastAPI's default validation shape)
```json
{ "detail": [ { "loc": ["path", "order_id"], "msg": "Input should be a valid integer", "type": "int_parsing" } ] }
```

---

### 2.5 `GET /api/orders`

| Parameter | In | Type | Rules | Default |
| --- | --- | --- | --- | --- |
| `status` | query | enum | One of `pending`, `paid`, `shipped`, `cancelled` | unset — all |
| `limit` | query | integer | `1..100` | `20` |
| `offset` | query | integer | `>= 0` | `0` |

**200**
```json
{
  "items": [ { "id": 1, "status": "paid", "customer_id": 1, "total": "163.50" } ],
  "limit": 20,
  "offset": 0,
  "count": 1
}
```

**422** — `status` outside the enum, or `limit` out of range.

`limit` is capped at 100 so an unbounded query cannot be issued against a preview database
sharing a node with five other previews.

---

### 2.6 `GET /api/meta`

Lets a reviewer confirm which preview and which commit they are looking at.

**200**
```json
{
  "app": "mayfly-api",
  "environment": "preview",
  "pr_number": 42,
  "commit_sha": "9c1f0abf3d2e5a7b1c4d6e8f0a2b4c6d8e0f2a4b",
  "image_tag": "9c1f0abf3d2e5a7b1c4d6e8f0a2b4c6d8e0f2a4b"
}
```

Values come from environment variables injected by the chart (document 04 section 9). In a
local run, `environment` is `local` and `pr_number` is `null`.

---

## 3. Error model

One shape for every error the application raises.

| Status | Meaning | When |
| --- | --- | --- |
| `404` | Resource not found | Unknown order id |
| `422` | Validation failed | Bad path or query parameter |
| `500` | Unhandled server error | A bug; the body carries no stack trace |
| `503` | Dependency unavailable | `/readyz` only, when PostgreSQL is unreachable |

`400` is not used — FastAPI returns `422` for validation, and inventing a second validation
status would be inconsistent with the framework.

Error bodies never include SQL, connection strings or stack traces. Even on a loopback-only
cluster, a response that leaks a `DATABASE_URL` establishes a habit that becomes a real
vulnerability the first time the pattern is deployed anywhere else.

---

## 4. Validation rules

| Rule | Where enforced | Why not only in one place |
| --- | --- | --- |
| `order_id >= 1` | Pydantic path type | Rejects before touching the database |
| `status` in enum | Pydantic enum, and a database check constraint | API validation protects the request; the constraint protects the data from any other writer |
| `quantity > 0` | Database check constraint | Nothing in the MVP writes order items over HTTP; the constraint is the only guard needed |
| `unit_price >= 0` | Database check constraint | Same |
| `limit <= 100` | Pydantic query constraint | Protects a shared node from an unbounded scan |

---

## 5. Health check contract with Kubernetes

| Probe | Path | Period | Failure threshold | Effect of failure |
| --- | --- | --- | --- | --- |
| `livenessProbe` | `/healthz` | 10 s | 3 | Container restarted |
| `readinessProbe` | `/readyz` | 5 s | 3 | Pod removed from service endpoints |
| `startupProbe` | `/healthz` | 5 s | 30 | Protects a slow first start from the liveness probe |

The `startupProbe` matters in previews specifically: the first start waits on the migration
hook and on PostgreSQL accepting connections, which can exceed the liveness threshold on a
loaded single-node cluster. Without it, the pod restart-loops during normal startup and looks
broken.

---

## 6. OpenAPI expectations

FastAPI generates the specification automatically.

| Aspect | Expectation |
| --- | --- |
| Served at | `/openapi.json`, with Swagger UI at `/docs` |
| Exposed in previews | Yes — useful for a reviewer |
| Exposed in production | Would be disabled; noted for the eventual production path |
| Committed to the repository | Yes — `app/openapi.json`, regenerated and diffed in CI |
| Breaking change policy | A CI step fails if the committed file differs from the generated one, so a contract change must be an explicit commit |

Committing the generated specification is the cheapest possible API governance: it turns an
accidental contract change into a visible diff on the pull request.

---

## 7. External interfaces Mayfly consumes

These are contracts Mayfly depends on but does not define.

### 7.1 GitHub REST — pull request listing

Consumed by the Argo CD pull request generator. Mayfly provides the credential and the filter;
Argo CD makes the call.

| Property | Value |
| --- | --- |
| Operation | List open pull requests for the repository |
| Filter | Label equals `preview` |
| Fields used | `number`, `branch`, `head_sha`, `head_short_sha`, `labels` |
| Credential | Read-only personal access token, Kubernetes secret `mayfly-github-token` |
| Frequency | Every `requeueAfterSeconds`, set to 60 in the MVP |
| Failure mode | Silent — the generator stops producing Applications and nothing alerts |

### 7.2 GitHub REST — pull request comment

Consumed by the pipeline to publish the preview URL (FR-10).

| Property | Value |
| --- | --- |
| Operation | Create or update an issue comment on the pull request |
| Credential | Workflow token with `pull-requests: write` |
| Idempotence | The step finds an existing comment carrying a marker string and updates it, rather than appending one per push |
| Body | The predicted URL plus a line stating the environment becomes available shortly |

### 7.3 ApplicationSet webhook receiver — **phase 2, not MVP**

Documented so the phase-2 interface is specified rather than improvised.

| Property | Value |
| --- | --- |
| Direction | **Inbound** — GitHub calls the cluster. This reverses the MVP trust boundary |
| Endpoint | The Argo CD ApplicationSet webhook path, exposed through ingress |
| Events | `pull_request` |
| Authentication | A shared secret configured on both the GitHub webhook and the receiver |
| Purpose | Removes the polling delay; reconciliation becomes near-immediate |
| Prerequisite | A publicly reachable endpoint, which a local Kind cluster does not have |

**This is why it is phase 2 rather than a quick win.** It is not extra configuration; it is a
change to the system's exposure, and it cannot be done on loopback at all.

---

## 8. Contract summary

| Contract | Defined by | Stability | Consumer |
| --- | --- | --- | --- |
| Demo application REST | This project | Versioned via committed OpenAPI | Reviewers, tests |
| Helm values | This project (document 04 section 9) | Breaking change if extended | The ApplicationSet template |
| Namespace and host naming | This project (document 04) | Breaking change if altered | Pipeline comment, orphan detector, reviewers |
| GitHub PR listing | GitHub | External | Argo CD generator |
| GitHub comment | GitHub | External | The pipeline |

The Helm values contract and the naming contract are the two internal interfaces most likely
to be broken by accident, because neither has a compiler enforcing it. Document 12 covers both
with tests.
