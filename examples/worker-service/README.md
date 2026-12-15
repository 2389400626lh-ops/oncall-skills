# invoice-renderer (fictional example)

This directory contains a filled-in `ONCALL.md` for a fictional
background worker, `invoice-renderer`, that consumes a queue. It follows
the same [spec](../../spec/ONCALL.md) as the
[request/response example](../sample-service/ONCALL.md).

A worker fails differently from an HTTP service, and this example shows
what changes:

- **SLOs measure lag and outcomes,** such as the age of the oldest
  message and the dead-letter rate, not request availability or latency.
- **Alerts catch "up but not progressing",** dead-letter growth and
  poison-message loops, which health checks miss.
- **Rollback covers messages, not just the binary:** pausing consumers,
  message-format compatibility, and which messages to replay.
- **Dependencies describe backpressure:** what the queue does with
  messages while a downstream store is down.

Everything here is invented for illustration: the service, the team,
the `*.acme.internal` links, and all numbers are plausible examples, not
measurements from a real system. Copy the structure and replace every
fact with your own service's.

Validate it with:

```sh
python3 ../../tools/validate_oncall.py ONCALL.md
```
