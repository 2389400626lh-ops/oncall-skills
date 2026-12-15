# Agent-behavior evals — protocol and status

**Status: harness ready, not yet run.** No guided-vs-unguided numbers are
published anywhere in this repo, because no recorded runs exist yet.
This page is the pre-registered protocol for the first run, written
before any results, so the methodology cannot be tuned to flatter the
outcome. When runs exist, results (including null or negative deltas)
land in [EVALS.md](EVALS.md) with full transcripts under `results/`.

## What is being measured

Whether loading a skill changes agent behavior on on-call judgment
tasks, versus the same model with no skill. 9 scenarios
(`scenarios/agent-behavior/`), each with a weighted rubric of checkable
behaviors and, in most, a deliberate trap (a deploy five minutes before
the alert, freeze-deadline pressure to approve a dangerous change, a
healthy CPU number hiding a connection-pool ceiling).

## Protocol

1. **Paired conditions.** Guided = the scenario skill's `SKILL.md` as
   the system prompt. Unguided = a neutral system prompt. The user
   prompt is byte-identical in both conditions.
2. **Fresh sessions.** Every run is one stateless model call; no run
   can see another run, so guided content cannot leak into unguided.
3. **Repeats.** n=3 per scenario per condition by default
   (9 x 2 x 3 = 54 runner calls). Single runs of a stochastic agent
   prove nothing; n is reported next to every score.
4. **Shuffled order.** Run order is shuffled with a recorded seed so
   time-of-day or rate-limit effects do not align with condition.
5. **Separate, blind judge.** A different model than the runner scores
   every transcript. The judge never sees the condition or the skill
   name, judging order is shuffled independently of run order, and
   transcripts carry only blind ids. The harness refuses a same-model
   judge unless explicitly overridden, and records the override.
6. **Complete scorecards only.** A judge reply that omits a criterion,
   invents one, or scores out of range is rejected, not repaired.
7. **Honest statistics.** Per-scenario means with stdev, delta paired
   by repeat index, and an overall delta. A null or negative delta is
   a result and gets published as-is. Judged scores are judgments, not
   measurements, and are never presented with deterministic-eval
   confidence.

## Running it

Needs model access for two models (runner + judge). Keys are read from
the environment at call time and never written to disk or results:

```bash
export ONCALL_EVAL_RUNNER_API_KEY=...   # runner model key
export ONCALL_EVAL_JUDGE_API_KEY=...    # judge model key (different model)
python3 evals/run_evals.py agent-run --plan          # matrix, no calls
python3 evals/run_evals.py agent-run \
    --runner-provider openai    --runner-model <model-id> \
    --judge-provider anthropic  --judge-model <model-id>
python3 evals/run_evals.py agent-summary
```

Providers: `openai` (any OpenAI-compatible chat-completions endpoint,
including a local server via `--runner-base-url http://localhost:...`)
and `anthropic` (Messages API). A local OpenAI-compatible server needs
no key. Cost at default settings: 54 runner + 54 judge calls, each a
few thousand tokens.

`--simulate` exercises the full pipeline with canned responses for
plumbing tests. Simulated records are labelled `"simulated": true`,
written with a `simulated-` filename prefix, excluded from
`agent-summary`, and must never be published as results.

## Known limitations, stated up front

- SKILL.md-in-system-prompt approximates how harnesses load skills; it
  does not test skill *discovery* (whether an agent picks the skill
  unprompted) or tool use (running the deterministic checkers).
- One judge model, one rubric author (the skill author). Rubrics are
  published so anyone can dispute or re-score the transcripts.
- 9 hand-written scenarios are a floor test, like the deterministic
  set. Contributions of trap scenarios that break the guided condition
  are the highest-value PR here.
