---
service: invoice-worker
owner: billing-team
last_reviewed: 2026-12-14
spec_version: "0.1"
tier: "2"
---

# ONCALL — invoice-worker

> Fictional example service. Names, links, and numbers are illustrative
> only and do not describe a real system.

## Service

invoice-worker consumes `invoice.requested` events from the billing
queue, renders the invoice PDF, stores it, and emits
`invoice.issued` for the notification service. Nobody calls it
directly: if it is down, invoices are delayed, not lost — the queue
holds events until consumers return. If it is degraded (slow,
erroring, or stuck on one message), customers see late invoices and
support tickets about missing PDFs. It is a tier-2 service: an hour
of lag is a ticket, a day of lag is an incident.

## SLOs

| Indicator | Target | Window |
|---|---|---|
| Processing lag | p95 oldest unprocessed message < 5 min | 30 days |
| Completion | 99.5% of events reach `invoice.issued` or the DLQ within 1 h | 30 days |
| Dead-letter rate | < 0.1% of events land in the DLQ | 30 days |
| Freshness | No event waits > 24 h without a human-visible ticket | 30 days |

There is no request-availability SLO: the worker can be "up" and
still failing its users by not making progress. Lag and completion
are the availability numbers that matter here.

## Dashboards

- [Worker overview](https://grafana.acme.internal/d/invoice-worker)
  — start here for any page: consumer lag (oldest-message age),
  throughput, error rate, DLQ depth.
- [Queue health](https://grafana.acme.internal/d/billing-queue)
  — queue depth, age of oldest message, redelivery rate; use when
  lag grows but consumers look healthy.
- [Downstream stores](https://grafana.acme.internal/d/invoice-data)
  — Postgres connections, object-store write latency/errors.

## Alerts

| Alert | Meaning | Severity |
|---|---|---|
| InvoiceWorkerLagGrowing | Oldest message age > 15 min and rising for 10 min | page |
| InvoiceWorkerNoProgress | Throughput = 0 for 10 min while queue depth > 0 | page |
| InvoiceWorkerDLQDepth | DLQ depth > 50 messages for 15 min | page |
| InvoiceWorkerPoisonLoop | Same message redelivered > 10 times in 1 h | ticket (next business day) |
| InvoiceWorkerErrorRate | > 5% of events erroring for 15 min | ticket (next business day) |

Alert definitions live with the service config:
[alerts/invoice-worker](https://alerts.acme.internal/services/invoice-worker).
Note: lag grows briefly during the monthly billing run (first
business day, ~02:00 UTC); check the queue dashboard for the
expected volume spike before treating lag alone as an incident.

## Runbooks

- [Consumer lag growing](https://runbooks.acme.internal/invoice-worker/lag)
- [Replaying from the dead-letter queue](https://runbooks.acme.internal/invoice-worker/dlq-replay)
- [Pausing consumption safely](https://runbooks.acme.internal/invoice-worker/pause)
- [Scaling consumers up or down](https://runbooks.acme.internal/invoice-worker/scaling)
- [Poison message loop](https://runbooks.acme.internal/invoice-worker/poison-message)
- No runbook yet for a corrupt PDF template shipping to production —
  see Known failure modes; writing one is an open follow-up.

## Dependencies

| Dependency | Owner | If it's down |
|---|---|---|
| Billing queue (`invoice.requested`) | platform-team | No new work arrives; in-flight messages finish, then consumers idle. Events accumulate upstream — nothing is lost, lag SLO burns. |
| Postgres (invoice records) | data-team | Processing fails and messages are redelivered with backoff; after the retry budget they land in the DLQ for replay. |
| Object store (PDFs) | platform-team | Same as Postgres: retry with backoff, then DLQ. Do not ack messages whose PDF was not stored. |
| Template service | billing-team | Rendering fails for new template versions only; pin the previous template version via config to keep processing. |
| Notification service (downstream) | comms-team | `invoice.issued` events queue up downstream; invoice-worker itself is unaffected. |

Backpressure behaviour: consumers pull, never push. When a dependency
is down, visibility timeouts expire and messages return to the queue;
the worker never drops an event to keep up.

## Rollback

Deploys are rolling; consumers drain in-flight messages before
stopping. To roll back the most recent deploy:

1. Pause consumption first if the bad release is corrupting output
   ([pause runbook](https://runbooks.acme.internal/invoice-worker/pause)) —
   a paused queue loses nothing, a bad renderer creates repair work.
2. Open the [deploy pipeline](https://deploy.acme.internal/invoice-worker)
   and select the previous successful release; click
   **Rollback to this release** and confirm.
3. Resume consumption and watch lag drain on the overview dashboard.
   Expect a throughput spike while the backlog clears; that is normal.

Caveats: rollback does not un-process messages. Events the bad
release already acked stay acked — find them via the
`invoice.issued` audit log and repair or re-issue as needed.
Message-format changes ship expand-only (new fields optional, old
fields kept for one release), so the previous release can always
consume events produced during the bad deploy; never roll back a
message schema by hand during an incident. Processing is idempotent
on `invoice_id`: replaying an event re-renders the same PDF and
does not double-issue, which is what makes DLQ replay safe.

## Escalation

- Primary on-call: [billing-team rotation](https://paging.acme.internal/rotations/billing)
  — page via the paging tool; do not message individuals directly.
- No ack in 15 minutes → page the secondary on the same rotation.
- Still no response in 30 minutes, or lag > 4 h and rising →
  escalate to the billing engineering manager via the paging tool's
  escalation policy.
- Team channel: `#billing-oncall`. Post status updates there every
  30 minutes during a page-worthy incident.

## Known failure modes

- **Poison message:** one malformed event crashes or errors every
  consumer that picks it up; lag grows while throughput looks almost
  normal. First check: redelivery panel on the queue dashboard;
  mitigation is the poison-message runbook (quarantine to DLQ, then
  fix the producer).
- **Up but not progressing:** consumers heartbeat fine but throughput
  is zero — usually a downstream connection pool exhausted silently.
  First check: downstream stores dashboard; mitigation is usually
  restarting consumers after the dependency recovers.
- **Duplicate delivery after a deploy:** visibility timeout shorter
  than render time under load causes redelivery mid-processing.
  Idempotency on `invoice_id` makes this harmless but wasteful;
  first check render-time p95 vs. the visibility timeout.
- **Bad PDF template:** every invoice renders with broken layout but
  processing "succeeds", so no alert fires on errors. First check:
  template version in recent config changes; pin the previous
  version, then re-issue affected invoices from the audit log.
- **Monthly billing spike:** lag grows 10x for ~1 h on the first
  business day. Expected; scale consumers per the scaling runbook
  if lag passes 30 min.

## Deploying

Continuous deployment from `main`; every merge rolls out to
consumers automatically, draining in-flight messages first. Deploys
pause automatically when InvoiceWorkerNoProgress is firing. Manual
deploys and rollbacks:
[deploy pipeline](https://deploy.acme.internal/invoice-worker).

## Capacity and limits

Sustained load tested to 5x the monthly billing spike. First
saturation point is Postgres write throughput, then object-store
request rate. Consumer count is capped by queue partition count —
scaling past it adds idle consumers, not throughput.

## Feature flags

- `invoice_worker_pause` — stops consumption without a deploy; the
  queue holds events. Fastest mitigation for corrupting output.
- `invoice_template_v2` — kill switch for the new PDF template;
  flipping off reverts rendering within a minute.

## Recent changes

Recent deploys and config changes:
[deploy history](https://deploy.acme.internal/invoice-worker/history).
Start there for "what changed?" before reading code.
