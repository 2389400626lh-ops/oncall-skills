# ADR 0001: Every skill ships a deterministic executable check

Status: accepted (2026-12-14, recorded 2026-12-15)

## Context

SRE skill packs are usually prose: advice an agent may follow, skim, or
ignore, with no way to measure whether it works. The failure mode is
silent — a missed danger and a safe change both get a confident review.

## Decision

Every skill pairs its `SKILL.md` judgment with a deterministic script:

- Python 3 standard library only; no dependencies, no network, no writes.
- Facts in (JSON, manifests, plan text, or a Markdown file), one JSON
  verdict out on stdout. Errors are JSON on stdout too, never a traceback
  for expected bad input.
- Exit codes: `0` = verdict produced / no errors; `1` = negative verdict
  (lint errors, not-ready, input error for the two gate tools where `2`
  already means "gate tripped"); `2` = invalid input, or gate tripped
  under `--fail-on`/`--strict`. Each script documents its codes in its
  header; the meanings are part of the public surface (RELEASING.md).
- No clock, randomness, or environment reads in verdict logic, so output
  is reproducible and testable in CI.
- Skills never import each other; a folder must work copied alone.

## Consequences

Accuracy becomes measurable (published evals, false-positive rate on safe
controls) and verdicts become CI-gateable via exit codes. The cost: some
judgment does not reduce to a check, and the pack must say so plainly
instead of faking a verdict — missing facts become findings, not guesses.
