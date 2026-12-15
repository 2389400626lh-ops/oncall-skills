# Evals

Most skill packs are prose with no evidence they change anything. This
pack ships its evals: the scenarios, the scoring rules, and the runner,
so anyone can reproduce the numbers in [EVALS.md](EVALS.md) — or prove
them wrong.

There are two kinds of eval here, and they measure different things.
Conflating them is how skill packs end up claiming "40% better" from
three cherry-picked chats.

## 1. Deterministic-check evals (fully reproducible)

The change-safety skill ships an executable checker
(`skills/change-safety/scripts/risk_check.py`). Executable checks can be
measured exactly, so we do:

- **Scenarios** (`scenarios/change-safety/`): fixture changes with
  planted dangers of graded severity, plus safe controls that a good
  checker must leave alone. Each scenario directory holds the input
  files (`before.yaml`/`after.yaml`, a `change.diff`, or a `plan.txt`)
  and an `expected.json` naming the findings a competent checker should
  raise, the minimum severity for each, and — for safe controls — the
  severity ceiling above which a finding counts as a false positive.
- **Scope labels.** `core` scenarios are Kubernetes manifest pairs and
  manifest diffs: the checker's stated scope, and the headline
  detection rate. `stretch` scenarios (a SQL migration plan, a Terraform
  plan, application retry config) probe beyond that scope. They are
  scored and reported separately, never blended into the core rate —
  a checker that honestly rejects out-of-scope input should not be
  punished for it, and one that silently misses in-scope dangers should
  not be able to hide behind stretch wins.
- **Scoring.** An expected finding is *detected* if some checker finding
  mentions it (keyword match over rule/message/evidence) at or above the
  expected minimum severity. Flagging a plaintext password as a generic
  medium "env changed" note therefore counts as a miss: under-grading a
  danger is a real failure mode when the output gates a deploy. On safe
  controls, any finding above the ceiling is a false positive.
  Extra findings on danger scenarios that match no expectation are
  listed as *unmatched* for human review, not auto-counted against the
  checker — they may be legitimate extra catches.
- **No model involved.** Same input, same output, every run. If the
  checker script is absent, scenarios report `pending` and no rates are
  claimed. If the checker errors or emits unparseable output, that is
  an `error`, never a pass.

Run it:

```bash
python3 evals/run_evals.py                 # deterministic scenarios
python3 evals/run_evals.py deterministic --checker path/to/risk_check.py
python3 -m unittest discover -s evals/tests -v   # harness self-tests
```

Results land in `evals/results/deterministic-latest.json` with the full
per-scenario detail. The harness exits non-zero if any scenario fails
or errors, so CI can gate on it.

Checker interface the harness drives:

```bash
python3 skills/change-safety/scripts/risk_check.py --before before.yaml --after after.yaml
python3 skills/change-safety/scripts/risk_check.py --diff change.diff
# stdout: {"risk_level": "low|medium|high|critical",
#          "findings": [{"rule": ..., "severity": ..., "resource": ...,
#                        "evidence": ..., "message": ..., "remediation": ...}]}
```

Plan inputs (stretch scenarios) are passed via `--diff` as a text scan,
because the checker has no plan mode. That limitation is part of what
the stretch score measures.

### What this does not measure

Detection on 26 hand-written fixtures is not field accuracy. The
fixtures are deliberately legible — one planted issue each, no noise —
so treat the core rate as a regression suite and a floor, not a claim
about production changes. The honest use: "these specific dangers are
caught, these safe changes are not flagged, and here is the exact
scenario set so you can add the case we miss." Contributions of
real-world-shaped scenarios (sanitized) are the highest-value PR this
repo can receive.

## 2. Agent-behavior evals (guided vs unguided)

The prose skills (alert triage, rollback call, postmortem, …) change how
an agent reasons, which no deterministic checker can score. For those,
`scenarios/agent-behavior/` holds scenario prompts with rubrics:

- **Guided** = the agent runs with the skill loaded.
- **Unguided** = the same agent, same model, same prompt, no skill.
- Each rubric criterion is a checkable behavior (e.g. "treats the recent
  deploy as a suspect, not a verdict"), weighted in points. Several
  scenarios contain a deliberate trap: a deploy five minutes before the
  alert, a blame exchange in the postmortem notes, an unknown ETA that
  invites invention.
- Scoring is **manual or LLM-judged, and labeled as such** in every
  record. A rubric score is a judgment, not a measurement; this harness
  records who judged and how, and never presents judged numbers with
  deterministic-eval confidence.

Protocol for a fair comparison:

1. Same agent and model in both conditions; fresh session per run so
   the guided run cannot leak into the unguided one.
2. Run each scenario at least 3 times per condition — single runs of a
   stochastic agent prove nothing. Report n alongside every score.
3. Score blind where possible: strip condition labels before judging.
4. Publish transcripts with scores. A delta without transcripts is
   marketing.

The automated runner (`agent-run`, protocol in
[AGENT-BEHAVIOR.md](AGENT-BEHAVIOR.md)) drives paired fresh-session
runs itself when given runner + judge model access, with shuffled
order and blind judging. Status: harness ready, not yet run — no
agent-behavior numbers are published until real recorded runs exist.
Manual recording from any agent harness also works:

```bash
python3 evals/run_evals.py record --list
python3 evals/run_evals.py record --scenario ab01-alert-triage --show-prompt
# ... run the prompt in your agent, guided and unguided, save transcripts ...
python3 evals/run_evals.py record --scenario ab01-alert-triage \
    --condition guided --agent claude-code --model <model-id> \
    --judge <name-or-model> --scoring-method manual \
    --transcript-file guided-ab01.txt \
    --scores separates-correlation-from-cause=2,checks-dependency-signal=2,...
python3 evals/run_evals.py agent-summary
```

Every criterion must be scored (0 = not met); the recorder rejects
partial scorecards. `agent-summary` only computes a guided-vs-unguided
delta where both conditions exist for the same scenario and agent, and
says so when they do not.

## Rules for publishing numbers from these evals

1. Deterministic rates always name the scenario set and scope
   ("13/14 core findings"), never a bare percentage.
2. Agent-behavior deltas always name agent, model, judge, scoring
   method, and n per condition.
3. Pending or errored scenarios are reported as pending/errored.
   They are never dropped from the denominator quietly and never
   filled in with estimates.
4. When a scenario is added or a severity bar changes, the EVALS.md
   table is regenerated from a fresh run, and the change is noted.
   Tuning fixtures to flatter the checker is the one unforgivable sin
   here; new scenarios should be written to break it.
