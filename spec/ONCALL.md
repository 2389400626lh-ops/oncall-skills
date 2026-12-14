# ONCALL.md Specification

**Spec version:** 0.1
**Status:** Draft — open for feedback

`ONCALL.md` is a single file a service carries in its own repository that
answers, in one place, the questions asked in the first minutes of an
incident:

- What does this service do, and who is hurt when it breaks?
- What does "healthy" mean, in numbers?
- Where do I look (dashboards), and what pages me (alerts)?
- What do I do (runbooks), what does it depend on, and how do I undo a
  bad change (rollback)?
- Who do I escalate to, and what has bitten us before?

It is written for two readers at once: the human who just got paged, and
the coding / operations agent assisting them. Think of it as `README.md`
for running the service, the way `AGENTS.md` / `CLAUDE.md` describe how to
work on the code.

## Design principles

1. **One file, in the repo.** It lives next to the code it describes, is
   reviewed in the same pull requests, and is versioned with the service.
   If the service moves, its on-call context moves with it.
2. **Human- and agent-readable.** Plain Markdown, predictable headings, no
   tooling required to read it. An agent should be able to parse the
   section structure without a schema library; a tired human should be
   able to skim it at 3 a.m.
3. **Links over duplication.** `ONCALL.md` is an index, not a copy.
   Dashboards, runbooks, and alert definitions live in their own systems;
   this file links to them and adds the one line of context a link alone
   doesn't carry ("start here for checkout latency"). Duplicated content
   rots; a link plus a sentence stays useful.
4. **Facts, not prose.** Prefer tables, lists, thresholds, and named
   contacts over paragraphs. During an incident nobody reads essays.
5. **Staleness is visible.** Every file carries a `last_reviewed` date.
   An old date is a warning sign a reader (or a validator) can act on,
   instead of silently trusting stale instructions.
6. **No secrets, ever.** No credentials, tokens, customer data, or
   internal hostnames that shouldn't leave the repo. Link to the secret
   manager; never paste the secret.

## Where it lives

- **Location:** repository root, named exactly `ONCALL.md`, next to
  `README.md`.
- **Monorepos:** one `ONCALL.md` per deployable service, in that
  service's directory. A root-level file may index them.
- **Discovery:** agents and tooling should look for `ONCALL.md` at the
  repo root first, then in the directory of the service being discussed.

## File structure

A file has three parts:

1. **Front matter** (YAML, between `---` lines) — machine-readable
   metadata.
2. **Title** — a level-1 heading naming the service.
3. **Sections** — level-2 headings, required and optional, below.

### Front matter

```yaml
---
service: checkout-api
owner: payments-team
last_reviewed: 2026-12-01
spec_version: "0.1"
---
```

| Field | Required | Format |
|---|---|---|
| `service` | yes | Service name, as it appears in dashboards/alerts |
| `owner` | yes | Owning team (not an individual — people rotate) |
| `last_reviewed` | yes | ISO date `YYYY-MM-DD`; update when you verify the file, not only when you edit it |
| `spec_version` | yes | Version of this spec the file follows, e.g. `"0.1"` |
| `tier` | no | Criticality tier in your org's scheme, if you have one |
| `repo` | no | Canonical repository URL, if this file is copied elsewhere |

If front matter is not possible in your toolchain, the same fields may
appear as a list under the title (e.g. `- Last reviewed: 2026-12-01`).
Validators should accept either; front matter is preferred.

### Required sections

Every `ONCALL.md` must have these eight sections, with these headings
(aliases in parentheses are accepted by the reference validator, but the
canonical heading is preferred):

1. **`## Service`** — What the service does, who its users are, and what
   breaks for them when it is down or degraded. Two to five sentences.
   Include the service's criticality if your org tiers services.
2. **`## SLOs`** (alias: *Service level objectives*) — The service level
   objectives, as a table: indicator, target, window. Example row:
   `Availability | 99.9% of requests succeed | 30 days`. If the service
   has no formal SLO yet, say so explicitly and give the informal bar
   ("no formal SLO; treat >1% errors for 10 min as page-worthy") —
   silence is not acceptable, an honest "none yet" is.
3. **`## Dashboards`** — Links to the dashboards an on-call opens first,
   each with a one-line "look here when…". The first link should be the
   single best overview dashboard.
4. **`## Alerts`** — The alerts that page (or ticket) for this service:
   name, what it means, severity, and where its definition lives. Link
   to the alert rule if possible. Note any alert known to be noisy.
5. **`## Runbooks`** — Links to runbooks for the common incidents, named
   by symptom ("elevated 5xx", "queue backing up"), not by internal
   codename. If a runbook doesn't exist yet, list the symptom and say
   so — that list is the backlog.
6. **`## Dependencies`** — Upstream services, datastores, queues, and
   third parties this service needs, with what happens when each is
   down (hard failure vs. degraded mode) and who owns it.
7. **`## Rollback`** — How to undo the most recent change: the exact
   command, button, or procedure, how long it takes, and any caveats
   (migrations that can't roll back, flags to flip first). This is the
   section people need under the most pressure; write it so a newcomer
   can execute it verbatim.
8. **`## Escalation`** (aliases: *Owners and escalation*, *Contacts*) —
   The on-call rotation (link to the schedule, not a person's name), how
   to page it, the escalation path if nobody responds (with time boxes,
   e.g. "no ack in 15 min → page secondary"), and the owning team's
   chat/channel.

**`## Known failure modes`** is *strongly recommended* and treated as
required by the reference validator's warnings: the ways this service
has actually failed or is expected to fail, the symptom signature of
each, and the first thing to check. This is the section that turns one
person's scar tissue into everyone's head start.

### Optional sections

Add these when they apply; omit them rather than leaving them empty.

- **`## Architecture`** — A short description or diagram link: request
  flow, data flow, where state lives.
- **`## Deploying`** — How changes ship: pipeline link, deploy windows,
  canary / gradual rollout behaviour, feature-flag system.
- **`## Capacity and limits`** — Known ceilings: max throughput,
  connection limits, quota walls, what saturates first under load.
- **`## Data and backups`** — Datastores, backup cadence, restore
  procedure link, retention, and any data-loss caveats on rollback.
- **`## Feature flags`** — Flags that matter during an incident
  (kill switches, degraded-mode toggles) and how to flip them.
- **`## Recent changes`** — A pointer to where recent deploys/config
  changes are visible. Do not maintain a changelog here; link to the
  system that already records it.
- **`## Stakeholders`** — Teams/users to notify during an incident, and
  where status updates are posted.
- **`## Glossary`** — Service-specific terms an outsider would trip on.

### Field formats

- **Links:** standard Markdown links with absolute URLs
  (`[Checkout overview](https://…)`). Relative links are fine for files
  in the same repo (`[runbook](docs/runbooks/5xx.md)`). Bare URLs are
  discouraged — link text should say what the target is. Never link to
  a placeholder.
- **SLOs:** a Markdown table with indicator, target, and window columns.
  Targets include the number and unit (`99.9%`, `p95 < 300 ms`).
- **Dates:** ISO `YYYY-MM-DD` everywhere.
- **Commands:** fenced code blocks, copy-pasteable, with placeholders in
  `ALL_CAPS` explained in the surrounding text.
- **Contacts:** rotations and channels, not personal phone numbers or
  personal email addresses. Link to the paging schedule.
- **Thresholds:** always with units and durations (`error rate > 2% for
  5 min`), never a bare number.

## Template

Copy, paste, fill in. Delete optional sections you don't need; do not
delete required ones — write "none yet" where that's the truth.

```markdown
---
service: my-service
owner: my-team
last_reviewed: 2026-12-01
spec_version: "0.1"
---

# ONCALL — my-service

## Service

What this service does, who uses it, and what breaks for them when it
is down or degraded.

## SLOs

| Indicator | Target | Window |
|---|---|---|
| Availability | 99.9% of requests succeed | 30 days |
| Latency | p95 < 300 ms | 30 days |

## Dashboards

- [Service overview](https://dashboards.example.internal/my-service) —
  start here for any page.

## Alerts

| Alert | Meaning | Severity |
|---|---|---|
| MyServiceHighErrorRate | >2% 5xx for 5 min | page |

## Runbooks

- [Elevated 5xx](https://runbooks.example.internal/my-service/5xx)

## Dependencies

| Dependency | Owner | If it's down |
|---|---|---|
| Postgres (primary) | data-team | writes fail, reads serve stale |

## Rollback

How to undo the last deploy, step by step, and how long it takes.

## Escalation

- On-call: link to rotation schedule; page via your paging tool.
- No ack in 15 min → page the secondary / team lead.
- Team channel: #my-team-oncall

## Known failure modes

- Symptom signature → first thing to check.
```

## How agents should use this file

Guidance for AI coding/operations agents assisting during an incident
(or preparing for one):

1. **Read it first.** Before triaging an alert, proposing a fix, or
   answering "is this bad?", read the service's `ONCALL.md` in full.
   It is the service owner's own summary of what matters.
2. **Never invent links, contacts, or procedures.** If a dashboard,
   runbook, or escalation path is not in the file (or reachable from a
   link in it), say it's not documented — do not fabricate a plausible
   URL or name. A confident wrong link during an incident is worse than
   an honest gap.
3. **Quote the SLO when judging severity.** "Error rate is 1.8%; the
   SLO budget is 99.9% over 30 days" beats "errors look elevated."
   Ground impact statements in the numbers in the file.
4. **Follow the rollback section literally.** Do not improvise a
   rollback procedure when one is written down. If the written procedure
   can't be executed (missing access, stale command), stop and say so.
5. **Respect escalation paths and time boxes.** Suggest paging the
   rotation in the file; don't suggest contacting individuals who
   aren't listed, and note when a time box ("no ack in 15 min") has
   elapsed.
6. **Check `last_reviewed`.** If it is more than ~6 months old, treat
   the file as a lead, not ground truth, and flag the staleness to the
   human.
7. **Propose updates after the incident.** If the incident revealed a
   new failure mode, a dead link, or a missing runbook, draft the
   `ONCALL.md` change as part of the follow-up. The file only stays
   true if incidents feed back into it.
8. **Don't put secrets in it.** If you draft an update, link to secret
   stores; never paste credentials or customer data.

Humans: the same rules apply, minus the parts about being an agent.

## Keeping it current

- Review the file when the service changes materially (new dependency,
  new alert, changed rollback), and at least every 6 months; bump
  `last_reviewed` when you verify it, even if nothing changed.
- Treat a broken link or a wrong procedure found during an incident as a
  bug in the file, fixed in the incident follow-up.
- The reference validator (`tools/validate_oncall.py`) checks required
  sections, placeholders, link shape, and staleness. Run it in CI on
  changes to `ONCALL.md` so the file can't silently rot.

## Versioning

This is **spec v0.1**. The `spec_version` front-matter field records
which version a file follows. Within 0.x, required-section names may
still change; changes will be listed here. A future 1.0 will freeze the
required section set. Validators should accept files from older minor
versions and warn, not fail, on unknown sections — extra sections are
always allowed.
