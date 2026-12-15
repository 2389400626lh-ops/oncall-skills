# Architecture

oncall-skills is nine skills plus a spec. There is no shared library and
no build step: each skill is a self-contained folder an agent harness can
copy as-is. That constraint drives every boundary below.

## Layout

```
skills/<name>/
  SKILL.md          judgment: when to use it, what to ask, what never to do
  scripts/*.py      deterministic check: facts in, verdict out
  examples/         real input + the exact output the script produces
  tests/            unittest suite for the script
spec/ONCALL.md      the ONCALL.md convention (versioned independently)
tools/              validate_oncall.py, check_versions.py
evals/              scenarios, harness, published results (EVALS.md)
docs/               comparison, examples, troubleshooting, ADRs, releasing
```

## Boundaries

- **Skills do not import each other.** A skill folder must work when
  copied alone into `~/.claude/skills/` or vendored into a listing.
  Shared conventions (JSON in/out, exit codes, finding shape) are
  documented in [ADR 0001](adr/0001-deterministic-executable-checks.md)
  and enforced by tests, not by a common module.
- **Scripts are pure functions of their input.** Python 3 standard
  library only, no network, no file writes, no clock or randomness in
  verdicts (timestamps come from the input). Same input, same output,
  on Python 3.10–3.13 — CI proves the range.
- **The agent is the only writer.** Checks read and report; SKILL.md
  instructs the agent to stop for human approval before any production
  write. Nothing in this repo can roll back, silence, or deploy.
- **Evals measure the checker, not the model.** `evals/` runs
  `risk_check.py` against planted-danger scenarios and safe controls.
  Agent-behavior rubrics live alongside but are only published with
  recorded runs (see `evals/EVALS.md`).

## Change-safety internals

`risk_check.py` is the one large module (~2,900 lines after formatting).
It is organized as: a minimal YAML parser (stdlib-only trade, documented
in-file), resource indexing/diffing, then rule families (workload,
networking, RBAC, storage, app config, plan text, CronJob/Argo CD/Job,
confinement/quota), each emitting findings with a stable rule ID,
severity, evidence string, and remediation. Rule semantics and severity
policy: [ADR 0002](adr/0002-rule-format-and-severities.md). The rule
catalog for humans is `skills/change-safety/references/risk-rules.md`;
adding a rule requires a test, a safe control, and a catalog entry
(CONTRIBUTING.md).

## Quality gates

CI gates every push and PR on: ruff lint + format, unit tests across
Python 3.10–3.13, the deterministic eval set, example ONCALL.md
validation, version consistency, and a coverage floor over the check
scripts. Published numbers (README, EVALS.md) must match a fresh run;
the release checklist in [RELEASING.md](RELEASING.md) enforces it.
