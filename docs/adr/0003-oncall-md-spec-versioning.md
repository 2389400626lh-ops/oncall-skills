# ADR 0003: ONCALL.md spec versioning

Status: accepted (2026-12-14, recorded 2026-12-15)

## Context

ONCALL.md is a convention other repos adopt in their own trees. If the
spec changes incompatibly, every adopter's file silently becomes invalid
and the validator starts failing files that were correct when written.

## Decision

- The spec carries its own version (`spec/ONCALL.md`, currently 0.1),
  independent of the pack version.
- Additive changes (new optional section, new optional front-matter
  field) bump the spec minor and are a pack minor release. The validator
  must keep accepting files valid under the previous spec version.
- Removing/renaming a required section, or making an optional field
  required, is a spec major change: it ships with migration notes, a
  validator that reports the old shape as a warning for at least one
  pack minor release, and examples updated in the same commit.
- The validator is the executable form of the spec: if spec text and
  validator disagree, that is a bug in one of them, fixed in the open
  with a test.

## Consequences

Adopters can pin expectations to a spec version; the pack can evolve the
convention without breaking files in the wild.
