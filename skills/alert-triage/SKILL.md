---
name: alert-triage
description: Triage a firing production alert in the first 10 minutes — scope the blast radius, check whether it is known, flapping, or real, and decide PAGE, WATCH, or NOISE. Use when an alert fires, a page arrives, or someone asks "is this real?". Pairs with prom-mcp (github.com/aniketatgithub/prom-mcp) for Prometheus queries.
---

# Alert triage

First 10 minutes only: this skill scopes and decides, it does not fix.
The bar for paging (Google SRE practice): urgent, actionable, and
user-facing. An alert that fails any of the three is a ticket, not a page.

## Workflow

1. **Read the alert, don't skim it.** Name, severity, firing since, service,
   runbook link. No runbook link is a finding, not a reason to guess.
2. **Explain it with its rule.** With prom-mcp, `prom_alerts_explain` joins
   the firing alert to its rule expression and annotations — what the alert
   *thinks* it means, and who owns it.
3. **Scope the blast radius on the underlying signal, not the alert.**
   `prom_query` the metric the rule is built from: one host, one job, one
   region, or everything? 100%-down on one canary host is not an outage.
   Record `scope.affected` / `scope.total`.
4. **Classify the trend.** `prom_query_range` over 60m: **step** (points at
   a deploy/config push → `deploy-correlation`), **drift** (capacity or
   leak → `capacity-check`), or **flat**.
5. **Check whether it is known.** Same alert ≥3 fires in 7 days, mostly
   self-resolved, no user impact = flapping or a bad threshold. Say so.
6. **Run the check and take the verdict:**

   ```bash
   python3 scripts/triage_check.py examples/alert.json
   ```

   Feed it the facts from steps 1–5 as JSON (schema in the script header).
   Missing facts come back as findings — gather them, don't paper over them.

## Decision rules (encoded in the script)

- **PAGE** — critical + user-facing, or user-facing with ≥50% of scope affected.
- **NOISE** — flapping (≥3 fires/7d, self-resolving) or info-severity with
  no user impact. NOISE still gets a ticket; it never gets silently silenced.
- **WATCH** — everything else, including "critical but user impact unknown":
  that one check decides PAGE vs WATCH, so do it in minutes, then re-run.

## Red lines

- Never silence an alert without a ticket saying why and when it returns.
- The alerting metric is a symptom until proven otherwise; never assume
  the first metric you see is the cause.
- Never say "it resolved itself" without the trend showing it.
- Never invent a metric name. Discover what exists first
  (`prom_series_discover` / `prom_label_values` in prom-mcp).

## Output — the triage note

```
Alert: <name> — firing since <time>
Blast radius: <affected/total, who is actually affected>
Trend: <step at HH:MM / drift since HH:MM / flat>
Known? <fired N times in 7d / new>
Decision: PAGE / WATCH / NOISE — because <one sentence>
Next check: <the one concrete thing, and who owns it>
```

## Example (real run)

`examples/alert.json` (critical, user-facing, 18/20 scope, step change)
→ `"verdict": "PAGE"`, no findings, next check: declare scope and start
incident comms. Full output: `examples/output.json`.

Adapt the thresholds (flap count, scope fraction) to your service in
`triage_check.py` — but change them in the open, in code review, not at 3am.
