# Contributing

Thanks for helping make agents safer on-call.

## Ground rules

- **Executable over prose.** A new skill or rule should ship a deterministic check (Python 3 stdlib only, JSON out) or explain why judgment-only is right.
- **Tests required.** Every script change needs unit tests; every new change-safety rule needs an eval scenario or a test case proving it fires — and a safe control proving it does not fire on benign changes.
- **No invented numbers.** Eval claims must come from `python3 evals/run_evals.py` or a recorded transcript. Publish gaps, don't tune fixtures to hide them.
- **No secrets in fixtures.** Example values must be obviously fake.
- **General practice only.** Ground guidance in public SRE literature and public docs; no employer-internal specifics.

## Run everything

```bash
for d in skills/*/tests tools/tests evals/tests; do python3 -m unittest discover -s "$d"; done
python3 evals/run_evals.py deterministic
```

## Adding a change-safety rule

1. Add the rule in `skills/change-safety/scripts/risk_check.py` with evidence + remediation text.
2. Document it in `skills/change-safety/references/risk-rules.md`.
3. Add a test and, for a new danger class, a scenario under `evals/scenarios/change-safety/`.
4. Re-run evals; update `evals/EVALS.md` if numbers move.

## Good first issues

New here? Start with the
[good first issue](https://github.com/aniketatgithub/oncall-skills/labels/good%20first%20issue)
label — each one is scoped, states its acceptance criteria, and says
which files to touch. Comment on the issue to claim it so two people
do not build the same thing. Bigger or design-first work is labelled
[help wanted](https://github.com/aniketatgithub/oncall-skills/labels/help%20wanted);
agree the approach in the issue before writing code.

Not sure where your idea fits? Open a "New rule / scenario request"
issue with a before/after example of the dangerous pattern. A concrete
example from real on-call experience (generalised, no employer
specifics) is the most valuable thing you can bring.

## Pull requests

- One rule, scenario, or example per PR where you can; small PRs get
  reviewed faster.
- Link the issue you claimed (`Closes #N`).
- Include the safe control: proof the new check stays silent on the
  benign version of the change.
- Run the full test loop above before pushing; CI runs the same.
