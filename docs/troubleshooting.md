# Troubleshooting

## Install

**`npx skills add` says the skill is not found.** Check the repo path
(`aniketatgithub/oncall-skills`) and the skill name (`change-safety`, or
`'*'` for all nine — quote the asterisk so your shell does not expand
it). The manual path always works: `cp -r skills/* ~/.claude/skills/`.

**Installed, but the agent does not use the skill.** Start a new session
(skills load at session start) and ask "which on-call skills do you
have?" If it is missing, confirm the folder landed where your harness
reads skills and that `SKILL.md` is at the folder root, not nested one
level deeper.

**Plugin install fails.** Run `/plugin marketplace add
aniketatgithub/oncall-skills` first, then
`/plugin install oncall-skills@oncall-skills`. If the marketplace was
added before a release, update it so you get the current version.

## Running the checks

**`python3: command not found` / very old Python.** The checks need
Python 3.10+ (CI proves 3.10–3.13) and nothing else — standard library
only, no `pip install` step. `python3 --version` tells you where you
stand.

**Exit code 1 or 2 with a JSON `error` field.** That is the contract, not
a crash: the input could not be read or parsed, and the `error` field
says why (missing file, invalid JSON, bad timestamp). Exit `2` from
`risk_check.py --fail-on high` with findings in the output means the
gate tripped — the change is at/above your threshold. Each script's
header documents its exit codes.

**The checker parsed my manifest but missed a resource.** The bundled
YAML parser covers the subset real manifests use and degrades on exotic
YAML (unresolved aliases, merge keys kept literal) rather than crashing.
If a dangerous change slips through, that is a bug we want: open an issue
with a minimal before/after pair (redact anything real).

**A clean check, but the change still broke prod.** A clean check means
none of the known-danger patterns fired — a floor test, not proof of
safety. Post the change in
[Discussions](https://github.com/aniketatgithub/oncall-skills/discussions/10);
real misses become new rules with safe controls.

**False positive on a benign change.** Also a bug, treated as seriously
as a miss. Open an issue with the before/after and what the safe version
looks like; the fix ships with your case as the safe control.

## ONCALL.md validator

**Warnings vs errors.** Errors fail validation (exit 1); warnings pass
unless you add `--strict`. Placeholder text (TODO/TBD) in a required
section is an error by design — a stub ONCALL.md is worse than none at
3 a.m. because it looks maintained.

Still stuck? [Open an issue](https://github.com/aniketatgithub/oncall-skills/issues)
with the command, the input shape (redacted), and the full JSON output.
