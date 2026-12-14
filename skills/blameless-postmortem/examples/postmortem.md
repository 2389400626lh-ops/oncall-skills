# Postmortem: checkout errors, 2026-03-04

## Summary
Checkout returned 5xx for 38 minutes after a payments timeout config
change. Rolling the config back restored service.

## Impact
~30% of checkout requests failed for 38 minutes; roughly 12,000 failed
checkouts. Browsing and search were unaffected. No data loss.

## Timeline
- 14:05 — payments timeout config starts serving
- 14:07 — checkout error rate steps from 0.2% to 8.4%
- 14:12 — CheckoutErrorRateHigh pages the payments on-call
- 14:31 — config rollback starts
- 14:45 — error rate back at baseline; monitoring

## Root causes
The timeout was lowered below the payments p99 latency, so slow-but-healthy
calls were cut and retried, amplifying load. The config had no canary and
no guardrail comparing the new value against observed p99.

## What went well
The burn-rate alert fired in 5 minutes; the runbook named the rollback
command; comms went out on a 30-minute cadence.

## What went badly
Config pushes were not listed alongside deploys, so correlation took
15 minutes longer than it needed to. Detection relied on one alert.

## Action items
- Add a p99 guardrail check to the payments config pipeline — owner: @payments-oncall, due 2026-03-20
- List config pushes in the deploy timeline — owner: @platform, due 2026-03-27
- Canary timeout config changes at 5% for 15m — owner: @payments-oncall, due 2026-04-03
