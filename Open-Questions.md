# Mayfly — Stage 1 Review: contradictions, gaps and unresolved decisions

**Status:** RESOLVED — all decisions taken, Stage 2 unblocked
**Version:** 0.2
**Last updated:** 2026-12-15

> **Decisions taken.** C1: documentation first, build second. D1: Terraform bootstraps the
> local cluster, zero cloud cost. D2: GitHub Container Registry. D3: the pipeline posts the
> predicted URL immediately. D4: concurrency ceiling by convention, documented. D5: manual
> runbook plus orphan script in the MVP, automated reaper in week two. D6: PostgreSQL pod per
> preview, with the production design recorded as ADR 0007.
>
> The analysis below is retained as the record of why each decision was taken.

This is the output of the Stage 1 instruction to *"show the proposed content and identify
contradictions or missing information before proceeding."*

Seven contradictions were found in the project definition as supplied, and six technical
decisions are unresolved. Writing the twelve numbered documents before resolving these would
produce a pack that contradicts itself, which is the specific outcome documentation quality
rule 2 forbids.

---

## Part A — Contradictions in the brief as supplied

### C1. The seven-day budget does not include writing sixteen documents

**The contradiction.** The brief asks for a seven-day MVP at 2–3 hours per day (17–21 hours
total) *and* sixteen documents. Writing twelve engineering documents to professional standard
is a 6–10 hour task on its own, even with AI assistance, because each one must be checked for
consistency against the others.

**Why it matters.** Nothing in the current plan says which of the two gets cut, so the answer
will be decided by exhaustion around day 4. The part that gets dropped will be day 7 — the
README, the diagram, the ADRs and the demo — which is precisely the part that makes the
project legible to a reviewer.

**Recommendation.** Documentation pack first, as a separate effort, then the seven-day sprint
against it. See `MVP-Tech-Doc.md` section 9 for the three options.

---

### C2. The pipeline cannot know when the preview is live, but is asked to post its URL

**The contradiction.** Workflow step 9 says *"a bot posts the URL as a PR comment."* In the
stated architecture, GitHub Actions and Argo CD are decoupled — Actions finishes when the
image is pushed, and Argo CD deploys independently, on its own interval, afterwards. Actions
has no way to know the environment is up.

**Why it matters.** A comment posted at the end of the pipeline points at a URL that will
return a connection error for the next one to several minutes. A reviewer who clicks it and
gets nothing will not click again.

**Resolution options** are decision **D3** below.

---

### C3. Terraform is in the MVP stack, but the MVP has nothing for it to provision

**The contradiction.** Terraform is listed as an MVP technology. The same brief says to prefer
local Kind and avoid cloud costs, and scopes the project to one local cluster. If no cloud
resources are created, Terraform has no subject.

**Knock-on effect.** Checkov is also in the MVP stack, and Checkov's job is scanning
infrastructure-as-code. With no meaningful Terraform, Checkov scans almost nothing and becomes
a pipeline step that always passes — which is worse than absent, because it looks like a
control and is not.

**Resolution options** are decision **D1** below.

---

### C4. Reliable cleanup is a non-functional requirement, but the mechanism is a future enhancement

**The contradiction.** The brief lists "automated environment lifecycle management" as a core
objective and the cleanup reaper as a *future* enhancement. Argo CD's pruning only runs while
Argo CD runs; if the controller is down when a pull request closes, nothing ever removes that
namespace, and no event is replayed afterwards.

**Why it matters.** "Environments are destroyed automatically" is the product's central claim.
As scoped, it is true only while the controller is healthy — and the reaper is the answer to
exactly the case where it is not.

**Resolution options** are decision **D5** below.

---

### C5. "Resource isolation" is claimed, but isolation is organisational only

**The contradiction.** Objective: "demonstrate resource isolation and governance." The MVP
provides namespace separation and resource quotas, which isolate *compute*. It provides no
NetworkPolicy, so a pod in `pr-41` can reach a service in `pr-42` by DNS, and no secrets
manager, so database credentials are rendered into Kubernetes secrets by the chart.

**Why it matters.** The claim is defensible for compute and not for network. An interviewer
who asks "are these environments actually isolated?" will find the gap in about thirty
seconds. Stating it first is far stronger than being caught by it.

**Recommendation.** Keep the MVP as scoped, but state the boundary precisely in the PRD and
README: *compute isolation is enforced; network isolation is not*. Add a default-deny
NetworkPolicy in phase 2 — it is roughly an hour of work and closes the gap cleanly.

---

### C6. A database schema document is requested for a platform that should hold no state

**The contradiction.** Document 05 asks for entities, relationships, indexes and a migration
strategy. Mayfly's platform deliberately stores nothing: the desired environment set comes
from GitHub, the actual set from Kubernetes, and Argo CD holds the mapping as Kubernetes
objects. Adding a datastore would create a third source of truth that could disagree with the
other two.

**Why it matters.** The brief also says "do not invent database requirements merely to make
the schema larger." Taken together, the only honest document 05 is: *the platform is stateless
by design, here is why, and here is the demo application's small schema.*

**Recommendation.** Write it that way. The reasoning about why the platform has no database is
more impressive than a schema would be, because it demonstrates understanding of where state
belongs in a GitOps system.

---

### C7. An API contracts document is requested for a platform that exposes no API

**The contradiction.** Document 06 asks for endpoints, authentication and OpenAPI
expectations. In the MVP, Mayfly exposes no API of its own. The only HTTP surface is the demo
FastAPI application's, and the only webhook is Argo CD's own ApplicationSet receiver — a
component we configure rather than write, and one that is phase 2 in any case.

**Recommendation.** Document 06 should cover the demo application's contract honestly, state
plainly that the platform has no control-plane API in the MVP, and specify the Argo CD webhook
contract as a *future* interface. Inventing a platform API would contradict `System-Design.md`
section 8.

---

### Also noted, not contradictions

- **Document 08 (scoring engine)** is not applicable. The brief anticipated this and asked for
  it to be stated rather than invented. Nothing in Mayfly ranks, scores or prioritises
  anything. Document 08 will say so in a few paragraphs and propose no artificial substitute.
- **The administrator persona** has no role in the MVP. There is no second user role and no
  permissions model, so document 02 will note the absence rather than fabricate stories.
- **The image-publish race** (generator sees a commit before its image exists) is inherent to
  the decoupled design, not a defect. It self-heals via kubelet backoff. It needs to be in the
  README so it is not mistaken for a bug during a demo.

---

## Part B — Unresolved decisions

Each of these changes the content of more than one Stage 2 document. They are blocking.

### D1 — What does Terraform manage?

| Option | What it means | Cost | Honest assessment |
| --- | --- | --- | --- |
| **(a) Local bootstrap** | Terraform's Kubernetes and Helm providers create the Kind cluster's namespaces and install ingress-nginx and Argo CD | Zero | Real Terraform with real state, no cloud bill. Checkov then has genuine Kubernetes-provider configuration to scan. Keeps the stack honest |
| **(b) AWS ECR plus budget alarm** | Terraform provisions a container registry, tags and a budget | Small — ECR storage, a few dollars | Adds AWS credentials, IAM and a real bill to a beginner's first week |
| **(c) Drop from MVP** | No Terraform, no Checkov in the seven days | Zero | Simplest and most honest, but loses two listed technologies |

**Recommendation: (a).** It is the only option that makes Terraform *and* Checkov meaningful
without adding cloud cost or AWS debugging to a seven-day beginner sprint.

---

### D2 — Which container registry?

| Option | Setup cost | Credentials | Note |
| --- | --- | --- | --- |
| **GitHub Container Registry** | None | The workflow's own token | Free for public repositories; no extra account; satisfies "no long-lived credentials" |
| **AWS ECR** | IAM, OIDC federation, Terraform | OIDC role | Realistic for a cloud role, but an extra half-day and a dependency on D1(b) |

**Recommendation: GHCR.** The engineering content is identical and it removes a whole class of
first-week failure.

---

### D3 — How is the preview URL communicated?

| Option | Behaviour | Trade-off |
| --- | --- | --- |
| **(a) Post the predicted URL immediately** | The pipeline comments `pr-42.<base>` as soon as the image is pushed, with a line saying it becomes live shortly | Simple, no coupling. The link is briefly dead |
| **(b) Poll, then post** | A workflow step polls the URL until it responds, then comments | Accurate, but couples the pipeline to Argo CD's timing and burns runner minutes waiting |
| **(c) Argo CD notifications** | Argo CD posts the comment when the Application becomes healthy | Correct component owns it; an extra tool to learn |
| **(d) No comment in MVP** | URL derived by hand during the demo | Honest, drops FR-10 |

**Recommendation: (a) for the MVP, (c) in phase 2.** The URL is deterministic from the pull
request number, so prediction is reliable; the only cost is a short window where the link is
not yet live, and the comment can say so.

---

### D4 — Is there a cap on concurrent previews?

At the proposed 512Mi request per environment, a Kind node with roughly 4GiB available to
workloads supports about six concurrent previews before scheduling fails. Nothing in the
design enforces that ceiling — the generator creates an Application for every labelled pull
request.

| Option | Mechanism | Assessment |
| --- | --- | --- |
| **(a) Convention only** | Document the ceiling; rely on discipline | Fine for a solo portfolio project |
| **(b) Cluster-wide quota** | A quota on total preview resource consumption | Later previews fail to schedule — a confusing failure |
| **(c) Generator filter** | Limit which pull requests generate environments | Not a natural fit for the generator's model |

**Recommendation: (a), documented.** But the number should appear in the README, because
"what happens at scale?" is a near-certain interview question and "about six on this node,
and here is the arithmetic" is a much better answer than silence.

---

### D5 — Is the reaper Must or Should?

NFR-09 states that cleanup must not depend solely on the GitOps controller. FR-13, the only
mechanism that satisfies it, is priority Should. One of the two is wrong.

| Option | Effect on the seven days |
| --- | --- |
| **(a) Promote to Must** | Roughly two hours: a CronJob, a Python script, dry-run mode. Something else leaves day 6 |
| **(b) Keep as Should, downgrade NFR-09** | Honest, and the MVP then does not claim reliable teardown under failure |
| **(c) Manual runbook in MVP** | A documented `kubectl` command plus a scripted orphan check; zero controller work |

**Recommendation: (c) for the seven days, (a) in week two.** It closes the honesty gap at
almost no cost, and the reasoning — *why a second mechanism is needed at all* — is what
carries the interview value, not the CronJob itself.

---

### D6 — Database per preview, or shared instance with a schema per preview?

| Option | Memory per preview | Isolation | Assessment |
| --- | --- | --- | --- |
| **(a) PostgreSQL pod per namespace** | ~256–512Mi | Complete | Simple; the main constraint on concurrency |
| **(b) Shared instance, schema per preview** | ~0 | Logical only | What a real deployment would do; needs provisioning and teardown logic |

**Recommendation: (a) for the MVP, and write the ADR explaining that (b) is the correct
production design.** Knowing the better design you deliberately did not build is a stronger
signal than having built it.

---

## Part C — Missing from the brief

| Gap | Why it matters | Proposed default |
| --- | --- | --- |
| No decision on who may apply the `preview` label | On a real repository this is the cost control | Anyone with write access; noted as a real-world consideration |
| No TTL value for environments | The reaper needs one | 24 hours, matching the project's name |
| No statement of what the demo application actually does | It affects the schema, the endpoint and the seeded fixtures | A small orders service: one endpoint computing an order total from the database |
| No log retention or storage policy | Phase 2 Loki needs one | Out of MVP scope; note it |
| No position on `main`-branch deployment | The chart supports a long-lived environment; nothing says whether to run one | Run one; it is what proves preview and production render from the same chart |

---

## Part D — What is needed to start Stage 2

1. Decisions on **D1–D6**
2. A decision on the documentation-versus-build sequencing in **C1**
3. Confirmation that **documents 05, 06 and 08** should be written as honest statements of
   non-applicability rather than as invented specifications

With those settled, the twelve numbered documents can be written without contradicting each
other or the four foundation documents.
