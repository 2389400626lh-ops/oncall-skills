---
service: invoice-renderer
owner: billing-platform-team
last_reviewed: 2026-12-01
spec_version: "0.1"
tier: "2"
---

# ONCALL — invoice-renderer

> Fictional example service. Names, links, and numbers are illustrative
> only and do not describe a real system.

## Service

invoice-renderer is a background worker. It consumes `invoice.requested`
messages from the invoice-jobs queue, renders each invoice to PDF, stores
the file in the documents bucket, writes a row to the invoices table, and
publishes `invoice.ready` for the email sender. Nobody calls it over HTTP:
it has no request latency or availability to watch. When it is unhealthy,
nothing errors loudly. Invoices simply arrive late, twice, or not at all,
and customers notice before dashboards do. Tier 2: invoices must go out
the same business day, but a few hours of delay is recoverable.

## SLOs

| Indicator | Target | Window |
|---|---|---|
| Processing lag | Oldest unprocessed message < 10 min, 99% of the time | 30 days |
| Success rate | 99.5% of messages processed without reaching the dead-letter queue | 30 days |
| Output freshness | 99.9% of invoices have `invoice.ready` published within 1 h of the request | 30 days |

Lag is measured as the age of the oldest message still in the queue, not
queue depth: a deep queue that drains fast is fine; a shallow queue whose
oldest message is an hour old is not. Error-budget policy: if the success
rate budget is half spent in a week, deploys pause until the dead-letter
causes are fixed.

## Dashboards

- [Worker overview](https://grafana.acme.internal/d/invoice-renderer)
  — start here: oldest-message age, consume rate vs publish rate, active
  consumers, dead-letter depth.
- [Per-message outcomes](https://grafana.acme.internal/d/invoice-renderer-outcomes)
  — processed / retried / dead-lettered per minute, retries per message
  ID; use when the success rate drops or one message keeps reappearing.
- [Downstream stores](https://grafana.acme.internal/d/invoice-renderer-deps)
  — documents bucket write errors, invoices DB latency and locks.

## Alerts

| Alert | Meaning | Severity |
|---|---|---|
| InvoiceLagHigh | Oldest message age > 15 min for 10 min | page |
| InvoiceNoProgress | Consume rate = 0 for 5 min while the queue is non-empty | page |
| InvoiceDLQGrowing | Dead-letter queue depth > 50, or +20 in 15 min | page |
| InvoicePoisonLoop | Same message ID retried > 5 times in 10 min | ticket (next business day) |
| InvoiceConsumersLow | Active consumers < 2 for 10 min | ticket (next business day) |

Alert definitions: [alerts/invoice-renderer](https://alerts.acme.internal/services/invoice-renderer).
InvoiceNoProgress is the one that matters most: a consumer can be "up",
passing health checks and holding its connection, while processing
nothing. Liveness checks do not catch it; this alert does.

## Runbooks

- [Replaying the dead-letter queue](https://runbooks.acme.internal/invoice-renderer/dlq-replay)
  — fix or roll back the cause first, then replay in batches of 100 and
  watch the success rate; replaying into the same bug only refills the DLQ.
- [Pausing consumption safely](https://runbooks.acme.internal/invoice-renderer/pause)
  — scale consumers to zero instead of stopping the queue; messages wait,
  nothing is lost, and in-flight messages finish or return to the queue
  after the 5-minute visibility timeout.
- [Scaling consumers](https://runbooks.acme.internal/invoice-renderer/scale)
  — safe up to 20 consumers; beyond that the invoices DB, not the worker,
  becomes the bottleneck.
- [Bad deploy mid-batch](https://runbooks.acme.internal/invoice-renderer/bad-deploy)
  — roll back, then decide per message whether to replay (see Rollback).
- [Poison message](https://runbooks.acme.internal/invoice-renderer/poison)
  — move the message to the DLQ by hand so the rest of the queue flows,
  then investigate it there.

## Dependencies

| Dependency | Owner | If it's down |
|---|---|---|
| invoice-jobs queue | platform-team | nothing is consumed; producers buffer and publishes fail at their end; no data loss while the queue keeps messages (7-day retention) |
| Documents bucket | storage-team | rendering succeeds but the upload fails; messages are retried with backoff, lag grows, then they reach the DLQ after 8 attempts |
| invoices DB (Postgres) | data-team | the worker stops acknowledging messages, so the queue holds them (backpressure); lag grows but nothing is lost |
| Email sender (consumes `invoice.ready`) | messaging-team | invoices are rendered and stored, but not sent; not our alert, but customers report "no invoice" |

The worker never acknowledges a message until the file is stored, the
row is written, and `invoice.ready` is published. Any dependency outage
therefore shows up as lag, not as lost invoices.

## Rollback

Rolling back the binary is not the whole job for a worker, because
messages outlive deploys.

1. Scale consumers to zero (Pausing consumption runbook) so no more
   messages go through the bad version.
2. Roll back in the [deploy pipeline](https://deploy.acme.internal/invoice-renderer):
   select the previous successful release and confirm.
3. Scale consumers back up and watch the oldest-message age fall.
4. Messages the bad version already acknowledged are not retried. Use
   the per-message outcomes dashboard to list them by time range, and
   replay the affected requests from the request archive if their output
   was wrong.

Message format: producers and this worker change the message schema
only in a backwards-compatible way (new optional fields only), so the
previous release can read anything the new release's producers send.
If a release changed the format, roll back the producer first. Rendering
is idempotent by invoice ID, so replaying a message overwrites the same
file and row rather than creating a duplicate invoice; `invoice.ready`
may be published twice, and the email sender deduplicates on invoice ID.

## Escalation

- Primary on-call: [billing-platform rotation](https://paging.acme.internal/rotations/billing-platform)
  — page via the paging tool; do not message individuals directly.
- No ack in 15 minutes → page the secondary on the same rotation.
- Lag over 2 hours, or invoices sent with wrong amounts → escalate to the
  billing engineering manager via the paging tool's escalation policy.
- Team channel: `#billing-oncall`. Post status every 30 minutes during a
  page-worthy incident.

## Known failure modes

- **Up but not progressing:** a consumer holds a lock it never releases,
  or waits on a stuck DB connection. Health checks pass, the queue
  grows, InvoiceNoProgress fires. First check: consume rate on the
  overview dashboard; restarting consumers is safe because unacknowledged
  messages return to the queue.
- **Poison message:** one malformed request crashes the renderer, goes
  back to the queue, and crashes the next consumer, over and over. Other
  messages slow down behind it. First check: retries per message ID on
  the outcomes dashboard; then the Poison message runbook.
- **Duplicate delivery:** the queue delivers at least once, so after a
  consumer restart some messages are processed twice. That is expected
  and harmless because rendering is idempotent by invoice ID. It is only
  an incident if customers receive two different invoices for one order.
- **Month-end surge:** request volume is about 10x normal on the last
  business day of the month. Lag rises for an hour or two and recovers.
  Scale consumers before that day rather than paging on it.

## Capacity and limits

Each consumer renders about 5 invoices per second. The first limit is
invoices DB write throughput at about 20 consumers; the queue itself is
not a constraint at our volume.
