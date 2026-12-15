# Releasing and versioning

## Versioning policy

oncall-skills follows [Semantic Versioning](https://semver.org/) with the
public surface defined as: skill names and folder layout, each check's CLI
(flags, stdin/stdout contract, exit codes), the JSON output fields, rule
IDs, and the ONCALL.md spec.

- **Patch** (0.2.x): bug fixes, new rules that only add findings for
  previously-unjudged patterns, docs, CI. A new rule can make a previously
  clean check fail — that is the product working as intended, not a
  breaking change — but it is always called out in the changelog.
- **Minor** (0.x.0): new skills, new CLI flags, new JSON fields, new
  ONCALL.md spec sections (additive only), severity reclassifications.
- **Major** (x.0.0, and any 0.x bump that breaks the surface above while
  pre-1.0): removed/renamed skills, rules, flags, or JSON fields; exit-code
  meaning changes; ONCALL.md required-section changes.

The ONCALL.md spec versions independently (`spec/ONCALL.md` carries its own
spec version); a spec change that invalidates previously-valid files is a
major change for the pack and ships with migration notes. See
[ADR 0003](adr/0003-oncall-md-spec-versioning.md).

## Deprecation policy

Nothing in the public surface is removed without: (1) a deprecation note in
the changelog and the relevant SKILL.md, (2) at least one minor release
where the old behavior still works, and (3) migration notes in the release
that removes it. Rule IDs are never reused for a different meaning.

## Release checklist

1. All CI gates green on main (lint, format, tests on 3.10–3.13, evals,
   coverage floor, version consistency).
2. Re-run evals and unit tests; update every published number (README,
   `evals/EVALS.md`, `docs/comparison.md`, `docs/examples.md`) to the
   measured values in the same commit. No number ships unverified.
3. Move `CHANGELOG.md` Unreleased entries under the new version with the
   date; add migration notes if the public surface changed.
4. Bump the version in `plugin.json`, `.claude-plugin/plugin.json`, and
   `.claude-plugin/marketplace.json` (both fields).
   `python3 tools/check_versions.py` must pass — it compares all four
   against the changelog's latest release.
5. Tag `vX.Y.Z`, publish GitHub release notes summarizing the changelog
   entry with the measured eval/test numbers and the install command.
6. If the change-safety skill changed, sync the copied listing in
   davepoon/buildwithclaude (it vendors the skill; copies drift).
