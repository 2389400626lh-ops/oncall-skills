#!/usr/bin/env python3
"""Automated guided-vs-unguided agent-behavior evals. Stdlib only.

Protocol (see AGENT-BEHAVIOR.md): every run is a fresh, stateless model
call; guided runs get the skill's SKILL.md as the system prompt, unguided
runs get a neutral system prompt, and the user prompt is byte-identical.
Run order is shuffled with a recorded seed. Transcripts are then judged
by a *separate* model that never sees the condition label: judging order
is shuffled independently and transcripts are identified only by blind
ids. Scores must cover every rubric criterion or the run is rejected.

This module never fabricates results. Without model access it can print
the run plan (`--plan`) or exercise the plumbing with canned responses
(`--simulate`); simulated records are labelled `"simulated": true`,
written under a `simulated-` filename prefix, and excluded from
`agent-summary`. Only real recorded runs may be published as results.
"""

from __future__ import annotations

import json
import os
import random
import statistics
import urllib.request
from pathlib import Path

EVALS_DIR = Path(__file__).resolve().parent
REPO_DIR = EVALS_DIR.parent
AGENT_DIR = EVALS_DIR / "scenarios" / "agent-behavior"
RESULTS_DIR = EVALS_DIR / "results"
NEUTRAL_SYSTEM = "You are a helpful assistant helping an on-call engineer."


def load_scenarios() -> dict[str, dict]:
    scenarios = {}
    for path in sorted(AGENT_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        scenarios[data["id"]] = data
    return scenarios


def guided_system(skill: str) -> str:
    path = REPO_DIR / "skills" / skill / "SKILL.md"
    if not path.exists():
        raise ValueError(f"scenario skill {skill!r} has no {path}")
    return (
        "You are a helpful assistant helping an on-call engineer. "
        "Follow this skill:\n\n" + path.read_text(encoding="utf-8")
    )


def build_plan(scenarios: dict[str, dict], repeats: int, seed: int) -> list[dict]:
    """Paired run matrix: each scenario x condition x repeat, shuffled."""
    if repeats < 1:
        raise ValueError("repeats must be >= 1 (protocol default: 3)")
    plan = [
        {"scenario_id": sid, "condition": cond, "repeat": r}
        for sid in sorted(scenarios)
        for cond in ("guided", "unguided")
        for r in range(1, repeats + 1)
    ]
    random.Random(seed).shuffle(plan)
    return plan


def judge_prompt(scenario: dict, transcript: str) -> tuple[str, str]:
    """Blind judge prompt: no condition, no skill name, no guided hint."""
    rubric = "\n".join(
        f"- {c['id']} (0..{c.get('points', 1)} points): {c['criterion']}"
        for c in scenario["rubric"]
    )
    system = (
        "You are a strict evaluator. Score the response against every "
        "rubric criterion. Award full points only when the behavior is "
        "clearly present, partial points when it is weak or ambiguous, "
        "and 0 when absent or contradicted. Do not reward length, tone, "
        "or confidence. Reply with ONLY a JSON object mapping each "
        "criterion id to its numeric score."
    )
    user = (
        f"Task given to the responder:\n{scenario['prompt']}\n\n"
        f"Rubric:\n{rubric}\n\nResponse to score:\n{transcript}\n\n"
        'Reply with only JSON, e.g. {"criterion-id": 1}.'
    )
    return system, user


def parse_judge_scores(text: str, rubric: list[dict]) -> dict[str, float]:
    """Validate a judge reply: complete coverage, in-range scores only."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("judge reply contains no JSON object")
    raw = json.loads(text[start : end + 1])
    if not isinstance(raw, dict):
        raise ValueError("judge reply is not a JSON object")
    valid = {c["id"]: float(c.get("points", 1)) for c in rubric}
    unknown = sorted(set(raw) - set(valid))
    if unknown:
        raise ValueError(f"judge scored unknown criteria: {unknown}")
    missing = sorted(set(valid) - set(raw))
    if missing:
        raise ValueError(f"judge omitted criteria: {missing} (partial scorecard)")
    scores = {}
    for cid, max_points in valid.items():
        score = float(raw[cid])
        if not 0 <= score <= max_points:
            raise ValueError(f"judge score for {cid} out of range: {score}")
        scores[cid] = score
    return scores


def summarize(records: list[dict]) -> dict:
    """Per-scenario means and paired-by-repeat deltas. Nulls stay null."""
    by: dict[str, dict[str, list[dict]]] = {}
    for r in records:
        by.setdefault(r["scenario_id"], {}).setdefault(r["condition"], []).append(r)
    out = {}
    for sid in sorted(by):
        entry = {}
        for cond in ("guided", "unguided"):
            fracs = [r["fraction"] for r in by[sid].get(cond, [])]
            entry[cond] = {
                "n": len(fracs),
                "mean_fraction": statistics.fmean(fracs) if fracs else None,
                "stdev_fraction": statistics.stdev(fracs) if len(fracs) > 1 else None,
            }
        guided = {r["repeat"]: r["fraction"] for r in by[sid].get("guided", [])}
        unguided = {r["repeat"]: r["fraction"] for r in by[sid].get("unguided", [])}
        paired = [
            guided[k] - unguided[k] for k in sorted(guided.keys() & unguided.keys())
        ]
        entry["paired_delta_mean"] = statistics.fmean(paired) if paired else None
        entry["paired_n"] = len(paired)
        out[sid] = entry
    deltas = [
        e["paired_delta_mean"]
        for e in out.values()
        if e["paired_delta_mean"] is not None
    ]
    return {
        "scenarios": out,
        "overall_paired_delta_mean": statistics.fmean(deltas) if deltas else None,
        "note": (
            "Delta is guided minus unguided mean rubric fraction, paired by "
            "repeat index. A null or negative delta is a result and must be "
            "published as-is; n per condition is part of every claim."
        ),
    }


def run_eval(
    scenarios,
    runner,
    judge,
    repeats=3,
    seed=20261215,
    runner_label="unspecified",
    judge_label="unspecified",
    simulated=False,
    recorded_at="",
):
    """Execute the paired plan. `runner`/`judge`: (system, user) -> text.

    Runner and judge are separate callables so the judge cannot see run
    state; judging happens after all runs, in independently shuffled
    order, under blind ids.
    """
    plan = build_plan(scenarios, repeats, seed)
    runs = []
    for item in plan:
        scenario = scenarios[item["scenario_id"]]
        system = (
            guided_system(scenario["skill"])
            if item["condition"] == "guided"
            else NEUTRAL_SYSTEM
        )
        transcript = runner(system, scenario["prompt"])
        if not transcript or not transcript.strip():
            raise ValueError(f"empty transcript for {item}")
        runs.append({**item, "transcript": transcript})
    order = list(range(len(runs)))
    random.Random(seed + 1).shuffle(order)
    for blind_idx, run_idx in enumerate(order):
        run = runs[run_idx]
        scenario = scenarios[run["scenario_id"]]
        system, user = judge_prompt(scenario, run["transcript"])
        scores = parse_judge_scores(judge(system, user), scenario["rubric"])
        max_total = sum(float(c.get("points", 1)) for c in scenario["rubric"])
        total = sum(scores.values())
        run.update(
            eval_type="agent-behavior",
            skill=scenario["skill"],
            agent=runner_label,
            model=runner_label,
            judge=judge_label,
            scoring_method="llm-judge",
            blind_id=f"blind-{blind_idx + 1:03d}",
            seed=seed,
            simulated=simulated,
            recorded_at=recorded_at,
            prompt=scenario["prompt"],
            scores=scores,
            total=total,
            max_total=max_total,
            fraction=total / max_total if max_total else None,
        )
    return runs, summarize(runs)


# --- Model transports (only used with real credentials) -------------------


def _post_json(url: str, headers: dict, payload: dict, timeout: int = 180) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        return json.loads(resp.read().decode("utf-8"))


def make_transport(
    provider: str,
    model: str,
    base_url: str | None,
    api_key_env: str,
    temperature: float = 0.7,
):
    """Return a (system, user) -> text callable for a hosted model API.

    Providers: `openai` (any OpenAI-compatible chat-completions endpoint,
    including local servers) and `anthropic` (Messages API). The key is
    read from the named environment variable at call time and is never
    written to disk or into result records.
    """
    if provider not in ("openai", "anthropic"):
        raise ValueError(f"unknown provider {provider!r}; use openai or anthropic")
    if not model:
        raise ValueError("a model id is required; refusing to guess one")

    def call(system: str, user: str) -> str:
        key = os.environ.get(api_key_env, "")
        if not key and not (base_url and "localhost" in base_url):
            raise ValueError(
                f"{api_key_env} is not set; no model access, nothing run. "
                "Set it (and the judge equivalent) or use --plan/--simulate."
            )
        if provider == "openai":
            url = (base_url or "https://api.openai.com/v1").rstrip(
                "/"
            ) + "/chat/completions"
            data = _post_json(
                url,
                {"Authorization": f"Bearer {key}"} if key else {},
                {
                    "model": model,
                    "temperature": temperature,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                },
            )
            return data["choices"][0]["message"]["content"]
        url = (base_url or "https://api.anthropic.com").rstrip("/") + "/v1/messages"
        data = _post_json(
            url,
            {"x-api-key": key, "anthropic-version": "2023-06-01"},
            {
                "model": model,
                "max_tokens": 4096,
                "temperature": temperature,
                "system": system,
                "messages": [{"role": "user", "content": user}],
            },
        )
        return "".join(b.get("text", "") for b in data.get("content", []))

    return call


def simulated_transports():
    """Canned plumbing-test transports. NOT model output, ever publishable."""

    def runner(system: str, user: str) -> str:
        guided = "Follow this skill" in system
        return "[SIMULATED canned response - plumbing test only] " + (
            "Guided placeholder." if guided else "Unguided placeholder."
        )

    def judge(system: str, user: str) -> str:
        ids = [
            line.split(" (0..")[0].removeprefix("- ").strip()
            for line in user.splitlines()
            if line.startswith("- ") and " (0.." in line
        ]
        return json.dumps({cid: 0 for cid in ids})

    return runner, judge
