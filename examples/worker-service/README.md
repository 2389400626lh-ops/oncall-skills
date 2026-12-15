# invoice-worker (fictional example)

This directory contains a complete, filled-in `ONCALL.md` for a
fictional background worker, `invoice-worker` — a queue consumer that
renders invoices — following the [spec](../../spec/ONCALL.md).

It exists because the [sample-service example](../sample-service/)
is a request/response API, and worker on-call fails differently:

- **SLOs are lag and completion, not availability.** A worker can be
  "up" and still failing by not making progress, so the indicators
  are oldest-message age, completion within a window, and
  dead-letter rate.
- **Alerts watch progress, not errors alone:** lag growing, zero
  throughput with a non-empty queue, DLQ depth, poison-message loops.
- **Rollback is about in-flight messages:** pausing consumption
  loses nothing, acked messages are not un-processed, and
  idempotency is what makes DLQ replay safe.
- **Dependencies degrade into backpressure,** not user-facing 5xx:
  retries, redelivery, and the DLQ are the failure surface.

Everything here is invented for illustration: the service, the team,
the `*.acme.internal` links, and all numbers (SLOs, thresholds,
timings) are plausible examples, not measurements from a real
system. Copy the structure, replace every fact with your own
service's.

Validate it with:

```sh
python3 ../../tools/validate_oncall.py ONCALL.md
```
