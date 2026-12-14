---
name: rollback-call
description: Decide ROLL BACK, ROLL FORWARD, HOLD, or ESCALATE when a change is the likely cause of a regression, with the reasoning stated rule by rule. Use when deploy-correlation says LIKELY, when an incident commander asks "do we roll back?", or when a deploy is mid-incident and someone needs a call. Recommends only — a human approves and executes.
---

# The rollback call

Speed vs certainty, decided explicitly. The script applies the rules
below in order and prints a trace of every rule, fired or not, so the
call can be argued with on evidence instead of vibes.

## Verify before recommending anything

1. **Previous version known-good?** Same metric, flat, no errors — "the
   version before" may have been silently broken.
2. **Rollback path tested?** One command, exercised before? If nobody has
   rolled this service back in months, that is a risk factor, not a detail.
3. **What does rollback cost?** Dropped in-flight work, state the old
   version can't read, a **forward-only migration** — that last one turns
   rollback into a data decision and escalates it.
4. **The watch metric.** Exact metric + threshold proving recovery,
   checked 10 minutes after the rollback completes.

Unknown answers stay `null` in the input. Unknown is never treated as safe.

## The decision (encoded in `scripts/rollback_decision.py`)

- **ROLL BACK** — data-corruption risk or security exposure (hard
  triggers, certainty be damned); or SLO breaching now / blast radius
  growing with correlation LIKELY. Untested rollback path is a named
  risk you proceed despite, not a veto.
- **ROLL FORWARD** — only when *all* hold: fix already written, pipeline
  healthy, fix ETA beats rollback ETA, SLO not breaching now. An unwritten
  fix is not a plan; it's delaying the rollback.
- **HOLD** — correlation COINCIDENCE (rolling back breaks a healthy
  service and keeps the incident), or likely-but-stable within SLO:
  you have time to be right. HOLD always carries a decision deadline
  and a re-trigger.
- **ESCALATE** — hard trigger plus forward-only migration: incident
  commander + data owner, now; default to stopping the bleeding
  (shed load / disable the path) if no decision lands in 15m.

```bash
python3 scripts/rollback_decision.py examples/input.json
```

## Red lines

- Never recommend a rollback whose path you haven't checked.
- Never roll forward on a fix that isn't written yet.
- Never roll back a change deploy-correlation called COINCIDENCE.
- Never skip the migration question.

## Output — the call

```
Call: ROLL BACK / ROLL FORWARD / HOLD / ESCALATE
Reason: <one sentence, naming the trigger rule>
Previous version: <version> — known-good? <evidence>
Rollback path: <command> — last used <when>
Cost of rollback: <what breaks or drops>
Watch metric: <metric + threshold, check at +10m>
If this is wrong: <what we'll see, and the next call>
```

## Example (real run)

`examples/input.json` (likely cause, SLO breaching, blast radius
growing, rollback path untested, no fix written) → `"call": "ROLL_BACK"`,
with the untested path carried as an explicit risk. Full output:
`examples/output.json`.
