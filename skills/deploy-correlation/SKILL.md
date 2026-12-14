---
name: deploy-correlation
description: When a regression starts, correlate it with deploys and config pushes in the window — pin the regression start from the metric, list what shipped, read the diffs, and judge LIKELY, POSSIBLE, or COINCIDENCE. Use when latency, errors, or a metric stepped around the time something shipped. Pairs with prom-mcp for pinning the step.
---

# Deploy correlation

One narrow question: *did this change cause this regression?* Timing
alone never convicts; a diff that cannot produce the signal acquits.

## Workflow

1. **Pin the regression start from the metric, not the deploy.**
   `prom_query_range` (prom-mcp) on the regressed signal; find the minute
   it stepped. That timestamp is the anchor for everything below.
2. **List what shipped in the 60m before the anchor** — deploys *and*
   config pushes, for the service and its direct dependencies. A config
   change is a deploy with a different name, and it is the cause more
   often than people expect. Use **serving times** (when the new
   version/config started taking traffic), never deploy start times.
3. **Read each candidate's diff.** Does it touch the code path, the
   dependency, or the config that produces this signal? Record
   `touches_signal_path` as true/false — or null if unread, honestly.
4. **Check canary vs prod.** Canary regressed the same way before prod is
   the strongest correlation short of a revert test. Canary clean + prod
   regressed argues against the deploy: look at traffic, dependencies,
   the platform.
5. **Run the check:**

   ```bash
   python3 scripts/correlate.py examples/input.json
   ```

## Verdict rules (encoded in the script)

- **LIKELY** — anomaly ≤15m after serving *and* the diff touches the
  signal path. Hand off to `rollback-call`; do not roll back on
  correlation alone.
- **POSSIBLE** — inside the 60m suspect window but the diff is unread or
  ambiguous. The output names the one check that settles it.
- **COINCIDENCE** — started serving after the anomaly (beyond 2m clock
  skew), diff off the signal path, or >60m before the step. Say so and
  move on; rolling back a healthy deploy keeps the incident and adds one.

## Red lines

- Correlation is not causation. LIKELY means "worth a rollback decision".
- Never roll back on timing alone.
- Never forget config pushes or dependency deploys — an unlisted change
  invalidates a COINCIDENCE verdict.
- A latency regression in service A caused by a deploy in service B looks
  exactly like a service A problem until you check B.

## Output — the correlation note

```
Regression: <signal> stepped at <HH:MM> (from X to Y)
Candidates: <change, serving time, delta, diff touches path? canary?>
Verdict: LIKELY / POSSIBLE / COINCIDENCE — because <one sentence>
Next check: <the one thing that settles it>
```

## Example (real run)

`examples/input.json`: checkout errors step at 14:07; the checkout deploy
(13:40, diff off-path) and a later search deploy are COINCIDENCE; the
payments timeout **config** push at 14:05, touching the path, is LIKELY.
Full output: `examples/output.json`.
