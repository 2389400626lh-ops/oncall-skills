---
service: checkout-api
owner: payments-team
last_reviewed: 2026-12-01
spec_version: "0.1"
tier: "1"
---

# ONCALL — checkout-api

> Fictional example service. Names, links, and numbers are illustrative
> only and do not describe a real system.

## Service

checkout-api accepts a shopper's cart, reserves inventory, takes payment
through the payment gateway, and creates the order. It serves the web
and mobile storefronts. If it is down, shoppers cannot complete a
purchase; if it is degraded (slow or erroring intermittently), checkout
conversion drops and support tickets about duplicate charges rise. It is
a tier-1 (revenue-critical) service.

## SLOs

| Indicator | Target | Window |
|---|---|---|
| Availability | 99.9% of checkout requests succeed (non-5xx) | 30 days |
| Latency | p95 end-to-end checkout < 800 ms | 30 days |
| Payment success | 99.5% of authorised payments settle without manual repair | 30 days |

Error-budget policy: if more than half the 30-day availability budget is
burned in a week, feature deploys pause until the burn rate normalises.

## Dashboards

- [Checkout overview](https://grafana.acme.internal/d/checkout-overview)
  — start here for any page: request rate, error rate, p95 latency,
  payment-gateway status.
- [Payment funnel](https://grafana.acme.internal/d/checkout-funnel) —
  cart → payment → order conversion; use when availability looks fine
  but orders are down.
- [Database and queues](https://grafana.acme.internal/d/checkout-data)
  — Postgres connections/replication lag, order-events queue depth.

## Alerts

| Alert | Meaning | Severity |
|---|---|---|
| CheckoutHighErrorRate | >2% 5xx for 5 min | page |
| CheckoutLatencyP95 | p95 > 1.5 s for 10 min | page |
| CheckoutQueueBacklog | order-events queue > 5,000 messages for 15 min | page |
| CheckoutPaymentMismatch | settled payments ≠ orders created, >0.1% over 1 h | ticket (next business day) |

Alert definitions live with the service config:
[alerts/checkout-api](https://alerts.acme.internal/services/checkout-api).
Note: CheckoutLatencyP95 is known to flap during flash sales; check the
funnel dashboard before treating it as an incident on its own.

## Runbooks

- [Elevated 5xx on checkout](https://runbooks.acme.internal/checkout/5xx)
- [Payment gateway timeouts](https://runbooks.acme.internal/checkout/gateway-timeouts)
- [Order-events queue backing up](https://runbooks.acme.internal/checkout/queue-backlog)
- [Duplicate charges reported](https://runbooks.acme.internal/checkout/duplicate-charges)
- No runbook yet for inventory-reservation deadlocks — see Known
  failure modes; writing one is an open follow-up.

## Dependencies

| Dependency | Owner | If it's down |
|---|---|---|
| Postgres (orders DB) | data-team | checkout fails closed: no new orders; storefront browsing unaffected |
| Redis (cart/session cache) | platform-team | degraded: carts rebuild from DB, latency rises ~2x |
| inventory-service | fulfilment-team | reservations fail; checkout returns "try again" rather than overselling |
| Payment gateway (third party) | payments-team (vendor) | payments cannot be taken; see gateway-timeouts runbook for failover to the secondary processor |
| order-events queue | platform-team | orders are created but fulfilment is delayed; backlog alert fires |

## Rollback

Deploys are rolling and canaried (5% for 10 min, then full). To roll
back the most recent deploy:

1. Open the [deploy pipeline](https://deploy.acme.internal/checkout-api)
   and select the previous successful release.
2. Click **Rollback to this release** and confirm. Traffic shifts back
   over ~3 minutes; watch the overview dashboard error rate as it does.
3. If a feature flag shipped with the release, flip it off first in
   [flags](https://flags.acme.internal/checkout-api) — flag flips take
   effect in under a minute and are the fastest mitigation.

Caveats: database migrations run as expand-only steps, so the previous
release always runs against the current schema; never roll back a
migration by hand during an incident. Orders created by the bad release
are not undone by rollback — use the duplicate-charges runbook if
payment state is in question.

## Escalation

- Primary on-call: [payments-team rotation](https://paging.acme.internal/rotations/payments)
  — page via the paging tool; do not message individuals directly.
- No ack in 15 minutes → page the secondary on the same rotation.
- Still no response in 30 minutes, or revenue impact confirmed →
  escalate to the payments engineering manager via the paging tool's
  escalation policy.
- Team channel: `#payments-oncall`. Post status updates there every
  30 minutes during a page-worthy incident; customer-facing status goes
  through the incident commander, not this channel.

## Known failure modes

- **Payment gateway slow, not down:** p95 latency climbs, timeouts
  retry, and shoppers see duplicate-charge scares. First check: gateway
  status panel on the overview dashboard; then the gateway-timeouts
  runbook (failover decision lives there).
- **Connection pool exhaustion:** error rate spikes with `pool timeout`
  in logs after a traffic surge or a slow-query deploy. First check:
  database dashboard connection graph; mitigation is usually rollback
  or raising the pool cap via config (runbook: elevated 5xx, step 4).
- **Inventory reservation deadlocks:** rare, shows as a small steady
  rate of checkout timeouts on specific SKUs during flash sales. First
  check: inventory-service latency by SKU; no runbook yet — escalate to
  fulfilment-team if it exceeds 1% of checkouts.
- **Queue consumer stall:** orders succeed but fulfilment silently
  lags; only the backlog alert catches it. First check: consumer lag
  panel; restarting consumers is safe and idempotent.

## Deploying

Continuous deployment from `main`; every merge canaries automatically.
Deploys pause automatically when CheckoutHighErrorRate is firing.
Manual deploys and rollbacks: [deploy pipeline](https://deploy.acme.internal/checkout-api).

## Capacity and limits

Sustained load tested to 3x peak sale traffic. First saturation point
is the Postgres connection pool, then payment-gateway rate limits
(vendor quota, raised by request with 1 business day notice).

## Feature flags

- `checkout_new_payment_flow` — kill switch for the current payment
  flow; flipping off reverts to the legacy flow within a minute.
- `checkout_queue_orders` — degraded mode: accept orders into the queue
  without synchronous inventory reservation. Use only with incident
  commander approval; risks overselling.

## Recent changes

Recent deploys and config changes:
[deploy history](https://deploy.acme.internal/checkout-api/history).
Start there for "what changed?" before reading code.
