---
name: blameless-postmortem
description: Write a blameless postmortem after an incident — timeline from facts, quantified impact, root causes that go past "human error", and at most five action items with owners and dates. Use after any sev-1/sev-2, or any incident that taught something worth keeping. Includes a linter that catches the omissions that make postmortems useless.
---

# Blameless postmortem

Write it within a week, while memories are fresh; not during the
incident. Blameless means: assume everyone acted reasonably given the
information, tools, and incentives they had — then fix the system that
made the wrong action easy and the right action hard.

## Structure

1. **Summary** (5 lines max) — what happened, user impact, duration, what
   fixed it. For someone who wasn't there.
2. **Impact, in numbers** — who, how bad (error rate, latency, minutes,
   data), and what was *not* affected. Adjectives are not impact.
3. **Timeline, facts only** — timestamp + what happened. "14:02 — alert
   fired" is a fact; "we were slow to notice" is interpretation and
   belongs in section 6. Conflicting memories: write both, mark uncertainty.
4. **Root causes, plural** — ask why five times. "Human error" is never a
   root cause; it labels a system that let a human make an unrecoverable
   mistake. Real causes: missing guardrails, misleading signals, untested
   rollback paths, alerts that fired late or never, runbooks describing a
   different system than the one running. Per cause: what was true, what
   should have been true, what would have caught it.
5. **What went well** — write this before the causes. Detection that
   worked, an accurate runbook, a rollback that worked. This is what the
   team repeats next time.
6. **What went badly** — systemic, not personal. Slow detection, wrong
   first hypothesis, a tool that lied, comms gaps. If a person's name
   only appears in this section, the postmortem is wrong.
7. **Action items, max five** — each with owner, date, and how you'll
   know it's done. "Improve alerting" is not an action item; "add a
   burn-rate alert for checkout, owner @x, due Mar 1, verified by firing
   it in staging" is. Fifteen actions means zero get done.

## Lint before circulating

```bash
python3 scripts/postmortem_lint.py postmortem.md   # exit 1 on errors
```

Checks: required sections present and non-thin, impact contains numbers,
timeline has ≥3 timestamps, every action item has an owner (`@name` or
`owner:`) and a date, >5 action items warns, blame language warns,
"human error" in root causes errors, placeholders warn. The linter
cannot judge honesty — it catches omissions, you supply the candor.

## Red lines

- No blame sentences. If a sentence needs a person's name as the problem,
  rewrite it as a system problem.
- No action item without owner + date. It will not happen.
- No postmortem nobody reads: send it to the team, link it from the
  incident ticket, revisit action items in a month.

## Example (real run)

`examples/postmortem.md` (a worked checkout-incident postmortem) lints
clean: `"pass": true`, 7/7 sections, 3 action items. Full output:
`examples/output.json`. Use it as the template; keep the headings.
