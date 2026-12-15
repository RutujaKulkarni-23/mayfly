# 08 — Scoring Engine Specification

**Version:** 1.0
**Last updated:** 2026-12-15
**Depends on:** 01 (requirements)
**Feeds:** nothing — no other document depends on this one

---

## 1. Conclusion

**A scoring engine is not part of the Mayfly MVP, and no scoring engine is specified in this
document.**

The brief asked for this document *only if a scoring engine has a real role in the product*,
and asked that non-applicability be stated explicitly rather than filled with an invented
system. This section is that statement.

---

## 2. Why it is not required

A scoring engine ranks, rates or prioritises items against criteria so that a decision can be
made between them. For that to be useful, a product needs a set of comparable things and a
decision to make about them.

Mayfly has neither.

| Candidate for scoring | Why scoring does not apply |
| --- | --- |
| Pull requests | Mayfly does not choose between pull requests. Every labelled open pull request gets an environment; the decision is binary and is made by the developer applying the label, not by the platform |
| Environments | Environments are not ranked against each other. They exist or they do not |
| Images | An image passes or fails the Trivy gate. That is a threshold test with a binary outcome, not a score. A CVSS number exists inside Trivy, but Mayfly consumes the pass/fail result, not a ranking |
| Resource allocation | Every environment receives the same quota. There is no prioritisation to compute |
| Reviewers or reviews | Mayfly is not involved in assigning or assessing reviews |

Every decision Mayfly makes is **binary and already determined by an external fact**: is the
pull request open, is it labelled, did the scan pass. Introducing a score would mean inventing
a decision the product does not have to make.

---

## 3. What building one anyway would cost

Recorded because "we could add it" is rarely a complete answer.

- **It would need a datastore.** Scores must be recorded and compared over time, which
  contradicts document 05's finding that the platform stores no state. Adding one for scoring
  alone would introduce the third source of truth that architecture explicitly avoids.
- **It would need criteria nobody has asked for.** Any weighting would be invented, and
  document 01 section 3 already marks the product's real assumptions as unvalidated. Adding
  invented criteria on top would produce confident-looking output with nothing underneath.
- **It would consume MVP time that the seven-day budget does not have.** Document 09's
  feasibility assessment is already tight.
- **It would weaken the project in review.** An interviewer who asks "what does this score
  mean and how did you choose the weights?" would get no good answer, because there is none.
  A component that cannot be defended is worse than an absent one.

---

## 4. Legitimate future use cases

Two cases could justify a scoring or prioritisation component later. Neither is in any planned
phase, and both are recorded here only so that a future reader can see the conditions under
which this document would be rewritten.

### 4.1 Environment eviction ranking

**Condition:** the platform runs on a shared cluster with more demand for previews than
capacity, so something must decide which environment to evict when resources run short.

At that point a ranking becomes a real decision with real inputs — last access time,
environment age, whether the pull request has an active review, whether its checks are
passing. Today, with a single-node local cluster and a documented ceiling of roughly six
concurrent previews (document 04 section 14), the correct response to exhaustion is to close a
pull request, and no algorithm is needed for that.

**Prerequisite:** a shared multi-team cluster. Phase 4 at the earliest.

### 4.2 Preview health or readiness summary

**Condition:** enough services deployed per environment that "is this preview usable?" stops
being obvious from a single pod's status.

With one application and one database, the answer is `/readyz`. With a dozen services, a
reviewer would want a single summary rather than twelve statuses — and that summary would be
an aggregation, which is closer to a rollup than to a score. Even then, a weighted score would
probably be the wrong design, because a reviewer needs to know *what is broken*, not how
broken it is on a scale.

**Prerequisite:** multi-service environments. Phase 3 at the earliest, and likely still not a
scoring engine.

---

## 5. Decision record

| Question | Answer |
| --- | --- |
| Is a scoring engine in the MVP? | No |
| Is one in phases 2, 3 or 4 as currently planned? | No |
| Under what condition would this be revisited? | A shared cluster with contended capacity (4.1) |
| What is the placeholder in the meantime? | None. No stub, no interface, no table |

**No stub is created.** A placeholder module for a component with no requirement is dead code
that later reads as an abandoned feature.
