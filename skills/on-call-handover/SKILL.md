---
name: on-call-handover
description: Hand over a shift or an in-flight incident so the next person is not blind — open incidents, watch items with thresholds, recent deploys, known-flaky alerts, and pending actions with owners and times. Use at end of shift, when handing an incident to another responder, or when going offline mid-incident. Includes a completeness linter.
---

# On-call handover

A handover is a document, not a conversation — write it even if you also
talked. The next person may be woken at 3am by this note; write for them.
Post it where they'll actually see it (on-call channel, incident ticket,
handover doc), not a DM that scrolls away.

## The note

```markdown
# Handover — <date, from → to>

## Open incidents
- <sev, service, since when, current state, what was tried, what is next>
  (or "none" — explicitly)

## Watch items
- <signal, current value, check at HH:MM, page <whom> if above <threshold>>

## Recent deploys (last 24h)
- <service, version/config, time, anomalies since>

## Known-flaky alerts
- <alert, why it flakes, tracking ticket, safe to ignore tonight?>

## Pending actions
- <action> — owner: @name, due <date time>

## Context
- <anything weird: dependency acting up, region degraded, teammate out>
```

## Rules

1. **Every section present, "none" stated explicitly.** An omitted
   section and an empty one look identical at 3am; "none" is information.
2. **Never hand over an in-flight sev-1 by note alone.** Live call,
   walk the state together, confirm they have context, *then* write it.
3. **Name the next check and its threshold.** "Watch the error rate" is
   not a handover item. "Check checkout errors at 22:00; page payments
   if above 2%" is.
4. **Include what you tried and what didn't work.** Failed hypotheses are
   the most valuable part of the note; without them the next person
   repeats your dead ends.
5. **Say what you don't know.** "Couldn't tell deploy from traffic
   spike" is useful. Pretending is how an hour gets wasted.
6. **No "everything is fine" when watch items exist.** They are the headline.

## Lint before sending

```bash
python3 scripts/handover_lint.py handover.md   # exit 1 on errors
```

Checks: all six sections present and non-empty, pending actions carry
owner + due time, watch items carry a check time and an escalation
threshold, sev-1 without a live-call mention errors, "everything is
fine" alongside watch items warns, placeholders warn.

## Example (real run)

`examples/handover.md` lints clean: `"pass": true`, 6/6 sections, 1
watch item with threshold, 1 pending action with owner + due. Full
output: `examples/output.json`.
