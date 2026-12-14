---
name: capacity-check
description: Check headroom before a launch, traffic shift, or seasonal peak — find the limiting resource, measure peak headroom, project days-to-saturation against capacity lead time, and name what breaks first. Use before a launch or migration, or when a resource trend is climbing and nobody has said the number out loud. Pairs with prom-mcp for utilization trends.
---

# Capacity check

One narrow question: *what breaks first, at what load, and how much
headroom do we actually have?* Headroom is a measurement with an expiry
date (the growth rate), not a property of the system.

## Workflow

1. **Name the limiting resource before measuring.** Usually not CPU.
   Check in order: downstream dependencies (their limits, not yours),
   connection pools, memory, disk/IO, queue depth, rate limits on
   anything you call. The service that breaks first is the one whose
   *dependency* runs out.
2. **Measure peak utilization and growth.** `prom_query_range` (prom-mcp)
   over 7–30 days: peak, not average — headroom at 3am is not headroom.
   Growth in percentage-points/week (linear) or %/week (exponential);
   say which, and whether the trend is accelerating.
3. **Project honestly.** Expected load multiplier for the event. For
   user-facing launches, planning at 2x the projection is cheap
   insurance: overshoots run 2–3x, not 10%.
4. **Run the check** for each candidate resource; the worst verdict wins:

   ```bash
   python3 scripts/headroom.py examples/input.json
   ```

5. **Write the shed-load plan.** When the limit hits, what degrades
   first, in what order, who decides? Levers: disable the expensive
   feature, shed non-critical traffic, queue instead of failing, serve
   stale. A plan written during the incident is not a plan.

## Thresholds (encoded in the script)

- **Saturation default 85%**, not 100%: queueing delay scales ~ρ/(1−ρ) —
  roughly 2x at 68% util, 6x at 85%, 10x at 90%. The script reports the
  delay factor now and projected; latency dies long before util hits 100.
- **AT_RISK** — projected peak ≥ saturation, or days-to-saturation <
  capacity lead time (already too late to react).
- **TIGHT** — projected within 10 points of saturation, saturation
  within 2x lead time, or within 90 days.
- **SAFE** — everything else, with the numbers stated.

## Red lines

- Never report average utilization as headroom. Peak is the number.
- Never assume a dependency can absorb your growth; check its limit and
  its own headroom.
- Never skip the shed-load plan because headroom looks fine today.
- Never load-test production without a rollback and a named human watching.
- The linear util-vs-load assumption breaks at caches, retries, and
  downstream limits — usually for the worse. Treat SAFE as "safe if the
  model holds", and load-test the bottleneck to replace the model with
  a measurement where it matters.

## Output — the capacity note

```
Limiting resource: <resource + why>
Peak utilization: <X% at peak, growing Y/week>
Projected load: <multiplier> → <Z%> peak; breaks at <W>x current load>
Days to saturation: <N> vs lead time <L> days
Shed-load plan: <lever 1, lever 2, who decides>
Verdict: SAFE / TIGHT / AT RISK — because <one sentence>
```

## Example (real run)

`examples/input.json` (payments-db pool at 68% peak, +2.5 pts/week,
1.4x projected load) → `"verdict": "AT_RISK"`: projected 95% peak,
saturation at 1.25x current load, queueing delay factor 2.1 → 19.8.
Full output: `examples/output.json`.
