# 05 — Database Schema

**Version:** 1.0
**Last updated:** 2026-12-15
**Depends on:** 03 (where each fact lives), 04 (architecture)
**Feeds:** 06 (API contracts), 12 (testing)

---

## 1. The platform has no database, and that is a design decision

Before designing any schema, the first question is which component needs one. For Mayfly's
**platform**, the answer is none.

Document 03 section 2 establishes that every fact the platform needs already has exactly one
home:

| Fact | Source of truth |
| --- | --- |
| Should environment N exist? | GitHub — is pull request N open and labelled? |
| What code should it run? | GitHub — the head SHA |
| Where is the artefact? | The registry — image tagged with that SHA |
| What does an environment contain? | The Helm chart in Git |
| Does environment N exist now? | Kubernetes — namespace `pr-N` |
| The mapping between desired and actual | Kubernetes — the Argo CD `Application` object |

Adding a Mayfly datastore would create a **third source of truth**. If it said environment 42
should exist, GitHub said the pull request was closed, and Kubernetes said the namespace was
gone, there would be no principled way to decide which was right — and the platform would
need reconciliation logic for its own records on top of the reconciliation it already does.

This is the normal shape of a GitOps system: **Git is the database.** A platform that adds its
own store usually does so because it needs to record something Git cannot express — audit
history, per-user quotas, cost attribution. Mayfly needs none of those in the MVP.

**Consequence for this document:** the only schema designed here belongs to the *demo
application*, not to the platform. The brief asked not to invent database requirements to make
a schema larger, and this section is the application of that instruction.

---

## 2. What the demo application is for

The FastAPI service exists so environments have a realistic workload: something that needs a
database, runs migrations on startup, has a readiness probe that can meaningfully fail, and
takes a few seconds to become healthy. A static page would make the platform meaningless to
demonstrate.

It is deliberately small. Three tables, chosen because each one is needed for the endpoint to
be non-trivial.

---

## 3. Entity identification

| Entity | Why it is necessary | What breaks without it |
| --- | --- | --- |
| **customer** | An order must belong to someone; gives the endpoint a join | Without it, `order` has no foreign key and the schema demonstrates nothing relational |
| **order** | The subject of the one real endpoint | There is no endpoint |
| **order_item** | An order total must be computed from lines, not stored as a single column | Without it the "total" is a stored number and the endpoint is a trivial select |

**Entities deliberately not created:** product catalogue, payment, shipment, user accounts,
audit log. None is needed to make the endpoint realistic, and each would be schema added for
the sake of size.

---

## 4. Entity relationship diagram

```mermaid
erDiagram
    CUSTOMER ||--o{ ORDER : places
    ORDER ||--|{ ORDER_ITEM : contains

    CUSTOMER {
        int id PK
        text name
        text email UK
        timestamptz created_at
    }
    ORDER {
        int id PK
        int customer_id FK
        text status
        timestamptz created_at
    }
    ORDER_ITEM {
        int id PK
        int order_id FK
        text description
        int quantity
        numeric unit_price
    }
```

An order has at least one item (identifying relationship); a customer may have zero orders.

---

## 5. Table definitions

### `customer`

| Column | Type | Constraints | Purpose |
| --- | --- | --- | --- |
| `id` | `integer` | PK, generated always as identity | Surrogate key |
| `name` | `text` | `not null` | Display |
| `email` | `text` | `not null`, unique | Natural key; makes fixtures idempotent |
| `created_at` | `timestamptz` | `not null`, default `now()` | Audit |

### `order`

| Column | Type | Constraints | Purpose |
| --- | --- | --- | --- |
| `id` | `integer` | PK, identity | Surrogate key |
| `customer_id` | `integer` | FK → `customer(id)`, `on delete cascade`, `not null` | Ownership |
| `status` | `text` | `not null`, check in (`pending`, `paid`, `shipped`, `cancelled`) | Lets the endpoint filter meaningfully |
| `created_at` | `timestamptz` | `not null`, default `now()` | Ordering |

`order` is a reserved word in SQL, so the table is named `orders` in the DDL below.

### `order_item`

| Column | Type | Constraints | Purpose |
| --- | --- | --- | --- |
| `id` | `integer` | PK, identity | Surrogate key |
| `order_id` | `integer` | FK → `orders(id)`, `on delete cascade`, `not null` | Parent |
| `description` | `text` | `not null` | Line label |
| `quantity` | `integer` | `not null`, check `> 0` | Multiplier |
| `unit_price` | `numeric(12,2)` | `not null`, check `>= 0` | Money — never a float |

`numeric`, not `double precision`: binary floating point cannot represent decimal currency
exactly, and a total computed from floats will eventually be wrong by a cent.

---

## 6. Indexes

| Index | Table | Columns | Why |
| --- | --- | --- | --- |
| PK | all three | `id` | Implicit |
| `customer_email_key` | `customer` | `email` | Unique constraint; makes seeding idempotent |
| `idx_orders_customer_id` | `orders` | `customer_id` | Foreign keys are not indexed automatically in PostgreSQL, and the endpoint joins on this |
| `idx_order_item_order_id` | `order_item` | `order_id` | Same reasoning; this is the hot path for computing a total |

No other indexes. At fixture scale the planner would ignore them, and adding speculative
indexes is the same mistake as adding speculative tables.

---

## 7. SQL schema

```sql
create table if not exists customer (
    id         integer generated always as identity primary key,
    name       text        not null,
    email      text        not null unique,
    created_at timestamptz not null default now()
);

create table if not exists orders (
    id          integer generated always as identity primary key,
    customer_id integer     not null references customer (id) on delete cascade,
    status      text        not null default 'pending'
                check (status in ('pending', 'paid', 'shipped', 'cancelled')),
    created_at  timestamptz not null default now()
);

create table if not exists order_item (
    id          integer generated always as identity primary key,
    order_id    integer       not null references orders (id) on delete cascade,
    description text          not null,
    quantity    integer       not null check (quantity > 0),
    unit_price  numeric(12,2) not null check (unit_price >= 0)
);

create index if not exists idx_orders_customer_id   on orders (customer_id);
create index if not exists idx_order_item_order_id  on order_item (order_id);
```

The order total is **computed, never stored**:

```sql
select o.id,
       o.status,
       coalesce(sum(oi.quantity * oi.unit_price), 0) as total
  from orders o
  left join order_item oi on oi.order_id = o.id
 where o.id = :order_id
 group by o.id, o.status;
```

A stored total would be a denormalisation requiring maintenance, and it would make the
endpoint a single-row select — removing the only interesting thing the application does.

---

## 8. Sample records

```sql
insert into customer (name, email) values
  ('Priya Raman',  'priya@example.test'),
  ('Dev Anand',    'dev@example.test')
on conflict (email) do nothing;

insert into orders (customer_id, status)
select id, 'paid' from customer where email = 'priya@example.test';

insert into order_item (order_id, description, quantity, unit_price)
select o.id, x.description, x.quantity, x.unit_price
  from orders o
  cross join (values
      ('Mechanical keyboard', 1, 129.00),
      ('USB-C cable',         3,  11.50)
  ) as x(description, quantity, unit_price)
 where o.customer_id = (select id from customer where email = 'priya@example.test');
```

Expected total for that order: `129.00 + (3 × 11.50) = 163.50`. This exact value is the
expected result in the application unit test (document 12, TC-A2), so the fixture and the test
cannot drift apart.

---

## 9. Data lifecycle

| Stage | What happens | When |
| --- | --- | --- |
| Create | The chart creates a PostgreSQL pod with an empty PVC | On environment creation |
| Migrate | A Helm pre-install/pre-upgrade hook Job applies migrations | Before the app starts |
| Seed | The same hook loads the fixtures above (FR-14, Should) | After migration |
| Use | The reviewer exercises the endpoint and may modify data | Life of the environment |
| Destroy | PVC and pod deleted with the namespace | On pull request close |

**Preview data is disposable and is never backed up.** It is fixture data by construction.
Stating this is the point: a reviewer must not treat a preview as somewhere to keep anything.

No production data is ever copied into a preview environment, and the MVP has no mechanism
that could do so. On a real deployment this would be the single most important data-protection
rule for this pattern.

---

## 10. Migration strategy

**Tool: Alembic**, the standard choice for SQLAlchemy.

| Aspect | Decision | Reasoning |
| --- | --- | --- |
| When migrations run | Helm hook Job, before the application deployment | The app must never start against an unmigrated schema |
| Failure behaviour | The hook fails, the release fails, Argo CD reports unhealthy | A failed migration must not produce a half-working environment |
| Rollback | None automatic | For previews, deleting the environment is cheaper and safer than a down-migration |
| Down-migrations | Written but not executed in previews | Needed for the eventual production path |
| Idempotence | Required — the hook may re-run on upgrade | `create ... if not exists` and `on conflict do nothing` above |

**Why a hook Job and not an init container:** with several application replicas, an init
container would run the migration once per replica, concurrently. A Helm hook runs once per
release. The MVP uses one replica, so this would not bite today — but the shape should be
right from the start.

---

## 11. Summary

| Question | Answer |
| --- | --- |
| Does the Mayfly platform have a database? | No, by design — Git and Kubernetes are the state |
| Does the demo application have one? | Yes — three tables |
| Why three? | Fewest needed for a non-trivial endpoint with a join and a computed aggregate |
| Is preview data durable? | No, and must never be treated as such |
| How do migrations run? | Alembic in a Helm pre-install hook, before the app starts |
