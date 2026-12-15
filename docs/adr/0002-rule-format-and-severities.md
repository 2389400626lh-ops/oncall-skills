# ADR 0002: Change-safety rule format, severities, and exit codes

Status: accepted (2026-12-14, recorded 2026-12-15)

## Context

`risk_check.py` judges manifest/config/plan diffs. Contributors add rules
constantly (76 → 98 in one day); without a fixed format, findings drift
in shape, severity meaning, and evidence quality, and downstream CI
gates built on rule IDs break silently.

## Decision

- Every finding carries: `rule` (stable kebab-case ID, never reused for a
  different meaning), `severity`, `resource`, `evidence` (the concrete
  before → after values), `message`, and `remediation`.
- Severities mean: **critical** = likely outage or security breach on
  apply (replicas to zero, wildcard RBAC, prune enabled); **high** =
  removes a protection or breaks a contract (probes/PDB deleted, selector
  break); **medium** = materially raises risk or cost (automount token
  re-enabled, quota blown up); **low** = worth a human glance.
  `risk_level` is the maximum finding severity; `gate` maps it to
  proceed / caution / stop-for-human-approval.
- A rule ships only with: a unit test proving it fires, a safe control
  proving it does not fire on the benign version, a catalog entry in
  `references/risk-rules.md`, and — for a new danger class — an eval
  scenario. False positives are treated as defects equal to misses.
- Threshold rules (pool/queue/concurrency blowups) fire on multiples
  (typically ≥4x) rather than absolute values, so normal tuning stays
  clean; the multiple is stated in the evidence.
- Exit codes: `0` analysed below `--fail-on`, `2` at/above `--fail-on`,
  `1` input error. `rollback_check.py` mirrors this (`2` = not-ready
  under `--strict`).

## Consequences

Rule IDs and severities are a public API: renaming or reclassifying is a
versioned change with changelog notes (RELEASING.md). The safe-control
requirement keeps the false-positive rate honest as coverage grows.
