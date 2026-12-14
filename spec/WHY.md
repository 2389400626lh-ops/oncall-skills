# Why ONCALL.md?

## The problem

When a service pages at 3 a.m., the first minutes are rarely spent
fixing anything. They are spent reconstructing context:

- What is this service and who is affected?
- Is this actually bad, by the service's own standards?
- Which dashboard shows it? Which runbook covers it?
- What changed recently, and how do I undo it?
- Who else can I wake up?

That context usually exists *somewhere* — a wiki page, a runbook tool,
a dashboard folder, the paging tool's service directory, a senior
engineer's memory. But it is scattered across systems, each with its
own search, permissions, and decay rate. The human on call assembles it
from bookmarks and tribal knowledge. That works, badly, because humans
carry context between systems in their heads.

Agents can't. An AI agent assisting during an incident starts with
whatever is in its context window: typically the repository. It cannot
browse your wiki's undocumented corner, guess which of forty dashboards
is the right one, or know that the rollback is "flip flag X, then
redeploy the previous tag" unless someone wrote that down where it can
read it. Left without that file, an agent does the most dangerous thing
available: it improvises plausible-sounding links, thresholds, and
procedures.

## Why existing places fail agents (and often humans)

- **Wikis** are detached from the code. They aren't reviewed when the
  service changes, they accumulate near-duplicate pages, and an agent
  with repo access usually has no wiki access — or no way to know which
  page is current.
- **Runbook tools** hold procedures, but not the surrounding context:
  SLOs, dependencies, escalation, failure history. And they are another
  system an agent must be integrated with before it can help.
- **Dashboard/alerting tools** know the metrics, but not what they mean
  for users, what "bad" is, or what to do next.
- **Paging tools** know who is on call, but not how the service works.
- **README.md** describes how to build and run the service locally, not
  how to operate it in production. Mixing the two makes both worse.
- **AGENTS.md / CLAUDE.md** describe how to work on the code. They are
  the proof that a single convention file in the repo root works — and
  they say nothing about incidents.

Each system is fine at its job. None of them is the one file, in the
repo, that ties the others together with links and a page of context.
That tying-together is the whole proposal. `ONCALL.md` replaces none of
them; it indexes them.

## Why a convention file

The pattern is proven by `README.md`, `.gitignore`, `CODEOWNERS`, and
more recently `AGENTS.md`: a predictable filename, plain Markdown,
owned by the repo, reviewed in pull requests. Conventions like this
spread because they are cheap to adopt (one file, no tooling, no
account), cheap to read (any editor, any agent), and get more valuable
as more repos adopt them — an agent that knows to look for `ONCALL.md`
in one repo knows to look in every repo.

Specific choices in the spec follow from the incident use case:

- **Required sections are the 3 a.m. questions**, nothing more. A spec
  that demands thirty sections will be filled in once and abandoned.
- **Links over duplication**, because copied runbooks and dashboard
  screenshots are how on-call docs become actively misleading.
- **A `last_reviewed` date**, because staleness you can see is
  manageable; staleness you can't is a trap for humans and agents alike.
- **Agent-consumption rules** (read first, never invent links, quote
  the SLO, follow rollback literally), because the file's second reader
  is increasingly an agent, and its failure modes are different from a
  human's.

## Adoption path

1. **One service, one file.** Start with the service that pages most.
   Fill in the template honestly — "no formal SLO yet" and "no runbook
   for this yet" are valid, useful entries.
2. **Link it from the paging tool.** Point the service's alert
   notifications / service directory entry at the file, so the page
   itself delivers the context.
3. **Validate in CI.** Run the validator on changes so required
   sections, placeholder text, and staleness are caught in review, not
   during an incident.
4. **Feed incidents back into it.** Every post-incident follow-up asks:
   what did `ONCALL.md` get wrong or fail to say? Fix that. This loop
   is what keeps the file true.
5. **Spread by copying.** The next service copies a neighbour's file as
   its starting point. No central registry, no migration project.

## Honest limitations

- A file does not fix a service with no dashboards, no alerts worth
  paging on, or no rollback path. It will, however, make those gaps
  visible in one place — which is often how they get fixed.
- It is only as current as the team's discipline. The staleness date
  and CI validation help; they don't substitute for the post-incident
  update loop.
- It deliberately does not try to be a runbook format, an SLO
  definition language, or an incident-management process. Those exist.
  This is the index that points at them.
- v0.1 is a draft. Section names and requirements may change with
  feedback from real use; that is what the `spec_version` field is for.
