## What this changes

<!-- One rule, scenario, skill, or example per PR where you can. Link the issue: Closes #N -->

## Checklist

- [ ] Tests added/updated; full loop passes:
      `for d in skills/*/tests tools/tests evals/tests; do python3 -m unittest discover -s "$d"; done`
- [ ] New/changed check has a safe control proving it stays silent on the benign version
- [ ] `python3 evals/run_evals.py deterministic` passes; counts in README/EVALS.md updated if numbers moved
- [ ] No invented numbers: every claim comes from a reproducible run
- [ ] Fixtures use obviously fake values; no employer-internal specifics
