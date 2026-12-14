# Security

## What this software does

The checks in this repo are read-only Python 3 scripts, standard library
only. They read local files or JSON you pass them and print a verdict. No
script makes network calls, writes files, or executes commands. The skills
instruct agents to stop for human approval before any production write;
nothing here rolls back, silences, or deploys on its own.

That said, skills run with your agent's permissions, and a skill is
instructions your agent follows. Read a `SKILL.md` before installing it —
here and everywhere.

## Reporting a vulnerability

If you find a way a check can be made to miss a dangerous change it claims
to catch, crash on crafted input, or behave unsafely in an agent's hands,
report it privately via
[GitHub security advisories](https://github.com/aniketatgithub/oncall-skills/security/advisories/new)
rather than a public issue. A minimal before/after pair that reproduces the
miss is the most useful report; redact anything real.

Ordinary bugs and rule requests belong in
[issues](https://github.com/aniketatgithub/oncall-skills/issues).
