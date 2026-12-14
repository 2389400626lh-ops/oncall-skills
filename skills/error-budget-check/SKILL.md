---
name: error-budget-check
description: Check the error budget before deciding whether deploys freeze — burn rate over 1h/6h/24h/72h windows, budget remaining in minutes, and a SHIP / SHIP WITH CAUTION / FREEZE call. Use when a burn-rate alert fires, a freeze is being considered, or someone asks "are we allowed to ship?". Pairs with prom-mcp for the underlying SLI queries.
---

# Error-budget check

How much budget is left, how fast it's burning, and what that means for
deploys. Percentages alone decide nothing: 99.9% over 30 days is **43.2
minutes** of budget — always state the absolute number.

## Workflow

1. **State the SLO.** Target, window, SLI definition. Get good/total
   events per window from Prometheus (prom-mcp `prom_query` on your SLI
   recording rules; discover series first, never invent metric names).
2. **Measure burn rate at four windows** — 1h (fast burn: something is
   wrong *now*), 6h (sustained), 24h, 72h (slow burn: a leak, not a fire).
   Burn rate = observed error ratio ÷ allowed error ratio; 1x spends the
   budget exactly as fast as the window allows.
3. **Run the check:**

   ```bash
   python3 scripts/burn_rate.py examples/input.json
   ```

4. **Apply the policy; don't improvise it.** The freeze rule must exist
   before the budget is gone. If it doesn't, this check's output is "we
   need a written rule" — the script's defaults (freeze below 25%
   remaining while still burning ≥1x; caution below 50%) are a starting
   policy to argue about in peacetime, configurable via `policy` input.

## Multi-window alert thresholds (Google SRE Workbook)

| Burn | Long window | Short window | Budget consumed | Severity |
|------|-------------|--------------|-----------------|----------|
| 14.4x | 1h | 5m | 2% | page |
| 6x | 6h | 30m | 5% | page |
| 3x | 24h | 2h | 10% | ticket |
| 1x | 72h | 6h | 10% | ticket |

The script classifies on the long windows supplied and says so; confirm
the paired short window before paging a human. Fast burn is incident
response (`alert-triage`), not a freeze debate — the script returns
`PAGE_INCIDENT` for it. Slow burn gets an owner and a date, and deploys
continue until the policy says otherwise.

## What "exhausted" means

- **Feature deploys freeze.** Bug fixes, security fixes, and
  rollback-enabling changes still ship. A freeze that blocks the fix for
  the thing burning the budget is a second incident.
- **Reliability work becomes the priority** until the budget recovers.
- Heroics don't count. If the budget is gone, it's gone.

## Red lines

- Never freeze on a 1h spike alone; the freeze decision uses the
  6h–72h picture plus remaining budget.
- Never report remaining budget as a percentage without minutes.
- Never claim SHIP when remaining budget is unknown — the script returns
  SHIP_WITH_CAUTION on missing data, deliberately.

## Output — the budget note

```
SLO: <service, target, window> — budget <total minutes>
Remaining: <minutes> (<X%>), zero in <days> at slow burn
Burn: 1h <X>x / 6h <X>x / 24h <X>x / 72h <X>x
Call: SHIP / SHIP WITH CAUTION / FREEZE FEATURE DEPLOYS / PAGE INCIDENT
Freeze rule applied: <the written rule>
```

## Example (real run)

`examples/input.json` (99.9%/30d, 18% of budget left, burning 2x over
72h) → `"call": "FREEZE_FEATURE_DEPLOYS"`, 7.8 minutes left, zero in
2.7 days. Full output: `examples/output.json`.
