---
name: incident-comms
description: Tell people what is happening during an incident — quantified impact, status, known vs unknown, workaround, and the next update time, never speculation or promised ETAs. Use when an incident is declared, when users or leadership ask for status, or when comms have gone quiet. Includes a pre-send checker with cadence math.
---

# Incident comms

Comms is a job, not an afterthought. If nobody is doing it, you are.
Silence is the failure mode: "still investigating, next update 15:30"
on schedule beats a perfect update an hour late.

## Who needs to know

- **Responders** — incident channel, full detail, hypotheses labeled.
- **Leadership** — impact and trajectory, not technical detail.
- **Users** — status page, facts only: what's affected, what they
  experience, when the next update lands. No internal names, no speculation.
- **Adjacent teams** — anyone depending on you, or you on them. Tell
  them before their own alerts do.

## Cadence

- **First update within 15 minutes of declaration**, even if short.
- **Then on a fixed interval**: sev-1 every 30m, sev-2 hourly, sev-3
  every 2h — including when nothing changed. No news is news; say so.
- **Immediately when facts change**: impact grows, new service affected,
  mitigation working, resolved.
- **Close with a resolution note**: what happened, what fixed it, when
  the postmortem lands.

## Say / never say

Say: impact in user terms with a quantity ("checkout failing for ~30%
of requests"); known and unknown, labeled separately; what's being done
now (one line); workaround or "none known"; **next update time**.

Never say: a cause before it's proven (hypotheses stay in the responder
channel — "we believe the deploy did it" becomes "the deploy did it" in
every retelling); a resolution ETA (promise the next *update*, a missed
ETA destroys trust faster than none); "no impact" when impact is merely
unknown; blame, anywhere.

## Check before sending

```bash
python3 scripts/comms_check.py examples/update.json   # exit 1 if not ready
```

Validates: status from the fixed set (investigating / identified /
mitigating / monitoring / resolved), quantified impact, known vs
unknown separated, workaround stated, next update in the future
(required until resolved), draft text scanned for ETA promises and —
for non-responder audiences — unproven-cause claims, plus cadence
math: first-update lateness and minutes overdue against the severity
cadence, with a suggested next-update time.

## Output — the status update

```
Update <n> — <time>
Impact: <what users experience, how many / how much>
Status: investigating / identified / mitigating / monitoring / resolved
Known: <facts>   Unknown: <open questions>
Workaround: <workaround, or none known>
Next update: <time>
```

## Example (real run)

`examples/update.json` (sev-1, mitigating, on cadence) → `"ready": true`,
no findings. Full output: `examples/output.json`.
