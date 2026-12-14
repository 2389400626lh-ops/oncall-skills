# oncall-skills

[![skills.sh](https://skills.sh/b/aniketatgithub/oncall-skills)](https://skills.sh/aniketatgithub/oncall-skills)
[![CI](https://github.com/aniketatgithub/oncall-skills/actions/workflows/ci.yml/badge.svg)](https://github.com/aniketatgithub/oncall-skills/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Production-engineering judgment for AI coding agents — with executable checks, not just prose.**

Your agent can write the deploy. Can it tell you the deploy scales production to zero, deletes the PodDisruptionBudget, and widens RBAC to wildcard — before it ships? This pack teaches it to check first, correlate before it blames, and write the note before it closes the incident.

![change-safety demo](docs/demo.gif)

Ask your agent things like:

- *"Review this manifest change before I merge it — is it safe to ship?"*
- *"This alert is firing. Page, watch, or noise?"*
- *"Errors started at 14:03. Was it the deploy?"*
- *"Should we roll back or roll forward?"*
- *"Write the postmortem from these notes."*

## Why executable checks

Most skill packs are prose. Prose is advice an agent may or may not follow at 3 a.m. Every skill here ships a deterministic, stdlib-only Python check the agent actually runs — JSON in, JSON out, no dependencies — and the repo publishes [eval results](evals/EVALS.md) against planted-danger scenarios:

- **Change-safety checker: 14/14 core dangers detected, 0/4 false positives** on safe controls (replicas→0, `:latest`, probes removed, plaintext secret, privileged container, PDB weakened, PVC shrink, cluster-admin, …). Reproduce: `python3 evals/run_evals.py`.
- Known limits are published too, not hidden: app-config semantics (retry storms) are out of scope for the manifest checker today. See [EVALS.md](evals/EVALS.md).

## Install

| Harness | Command |
|---|---|
| Any (skills.sh) | `npx skills add aniketatgithub/oncall-skills --skill change-safety -a claude-code` |
| All skills, global | `npx skills add aniketatgithub/oncall-skills --skill '*' -g -a claude-code -y` |
| Claude Code plugin | `/plugin marketplace add aniketatgithub/oncall-skills` then `/plugin install oncall-skills@oncall-skills` |
| Manual | `cp -r skills/* ~/.claude/skills/` |

Verify: start a new session and ask *"which on-call skills do you have?"* — or run the checker directly:

```bash
python3 skills/change-safety/scripts/risk_check.py \
  --before skills/change-safety/examples/b-dangerous-change/before.yaml \
  --after  skills/change-safety/examples/b-dangerous-change/after.yaml \
  --fail-on high; echo "exit=$?"
```

Real output (abridged — full JSON has evidence, message, and remediation per finding):

```json
{
  "risk_level": "critical",
  "gate": "stop-human-approval-required",
  "findings": [
    {"rule": "rbac-wildcard-added", "severity": "critical",
     "evidence": "Role/prod/payments rules gain '*' in: ['verbs']"},
    {"rule": "replicas-to-zero", "severity": "critical",
     "evidence": "Deployment/prod/payments spec.replicas: 6 -> 0"},
    {"rule": "configmap-key-removed", "severity": "high",
     "evidence": "ConfigMap/prod/payments-config data key 'retry_budget' removed"},
    {"rule": "image-latest-or-untagged", "severity": "high", "...": "..."},
    {"rule": "pdb-deleted", "severity": "high", "...": "..."},
    {"rule": "probe-removed", "severity": "high", "...": "..."}
  ],
  "blast_radius": {"resources_touched": 5, "namespaces": ["prod"],
                   "replicas_before": 6, "replicas_after": 0}
}
exit=2
```

## Skills

| Skill | Use when | Executable check |
|---|---|---|
| [`change-safety`](skills/change-safety/SKILL.md) | Before any prod change ships | `risk_check.py` (~45 rules, blast radius, CI gate) + `rollback_check.py` (plan completeness) |
| [`alert-triage`](skills/alert-triage/SKILL.md) | An alert fires | `triage_check.py` — PAGE / WATCH / NOISE with reasons |
| [`deploy-correlation`](skills/deploy-correlation/SKILL.md) | Regression starts, deploy suspected | `correlate.py` — window + diff-touch verdict, causation caveats |
| [`rollback-call`](skills/rollback-call/SKILL.md) | Roll back, forward, or hold? | `rollback_decision.py` — rule trace, escalates on forward-only migrations |
| [`error-budget-check`](skills/error-budget-check/SKILL.md) | Should deploys freeze? | `burn_rate.py` — SRE Workbook multi-window burn rates |
| [`capacity-check`](skills/capacity-check/SKILL.md) | Launch / traffic shift / thin headroom | `headroom.py` — days-to-saturation vs lead time |
| [`incident-comms`](skills/incident-comms/SKILL.md) | Stakeholders need an update | `comms_check.py` — impact/status/next-update completeness, cadence |
| [`on-call-handover`](skills/on-call-handover/SKILL.md) | Ending a shift | `handover_lint.py` — watch items need check-time + threshold |
| [`blameless-postmortem`](skills/blameless-postmortem/SKILL.md) | After the incident | `postmortem_lint.py` — sections, owners+dates, blame-language flags |

Skills that query Prometheus pair with [prom-mcp](https://github.com/aniketatgithub/prom-mcp), a Prometheus MCP server that explains firing alerts. The pack works without it (paste the graph data); with it, the agent fetches the signal itself.

## ONCALL.md

Services carry a README for humans and an AGENTS.md for coding agents. On-call gets a wiki nobody can find at 3 a.m. — and agents can't read at all.

**[ONCALL.md](spec/ONCALL.md)** is a convention for the file an agent (or a tired human) reads first during an incident: SLOs, dashboards, alerts, runbooks, dependencies, rollback, escalation, known failure modes. One file, repo root, links over duplication, visible staleness date. Includes a [validator](tools/validate_oncall.py), a [full example](examples/sample-service/ONCALL.md), a [minimal example](examples/minimal/ONCALL.md), and the [rationale](spec/WHY.md).

```bash
python3 tools/validate_oncall.py path/to/ONCALL.md
```

## Design rules

1. **Check first, act second.** Read-only until a human approves a write. The agent never rolls back, silences, or pushes config on its own; high/critical risk stops for human approval.
2. **Never invent a metric, a cause, or a number.** Discover what exists before querying; quote what was measured.
3. **Correlate before you blame.** A deploy in the window is a suspect, not a verdict.
4. **A clean check is not proof of safety.** The checker catches known killers; canary and human read still apply. Limits are documented per skill.
5. **Write the note.** Triage notes, handover, postmortem — if it isn't written down, it didn't happen.

## Evals

[evals/](evals/) contains the methodology, 20 change-safety scenarios (planted dangers + safe controls), 6 agent-behavior scenarios with rubrics, and the runner. [EVALS.md](evals/EVALS.md) publishes the measured results and the known gaps. 151 unit tests across the pack run in CI.

## Contributing

New rules, scenarios, and skills welcome — see [CONTRIBUTING.md](CONTRIBUTING.md). Every check needs a test; every eval claim needs a reproducible run.

## License

MIT
