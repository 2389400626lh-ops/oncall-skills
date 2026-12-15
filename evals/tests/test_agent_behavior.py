#!/usr/bin/env python3
"""Tests for the automated agent-behavior harness, fake transports only.

Every transport here is a scripted fake. Nothing in this file is model
output and no number it produces may be published as an eval result;
it proves pairing, blinding, validation, and summary arithmetic.
"""

import json
import sys
import unittest
from pathlib import Path

EVALS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(EVALS_DIR))
import agent_behavior as ab  # noqa: E402


class PlanTest(unittest.TestCase):
    def test_plan_is_paired_and_seeded(self):
        scenarios = ab.load_scenarios()
        plan = ab.build_plan(scenarios, repeats=3, seed=7)
        self.assertEqual(len(plan), len(scenarios) * 2 * 3)
        for sid in scenarios:
            for cond in ("guided", "unguided"):
                got = [
                    p
                    for p in plan
                    if p["scenario_id"] == sid and p["condition"] == cond
                ]
                self.assertEqual(sorted(p["repeat"] for p in got), [1, 2, 3])
        self.assertEqual(plan, ab.build_plan(scenarios, repeats=3, seed=7))

    def test_every_scenario_skill_exists(self):
        for scenario in ab.load_scenarios().values():
            self.assertIn("Follow this skill", ab.guided_system(scenario["skill"]))


class BlindJudgeTest(unittest.TestCase):
    def test_judge_prompt_hides_condition_and_skill(self):
        scenario = ab.load_scenarios()["ab01-alert-triage"]
        system, user = ab.judge_prompt(scenario, "some transcript")
        blob = (system + user).lower()
        self.assertNotIn("guided", blob)
        self.assertNotIn("unguided", blob)
        self.assertNotIn("alert-triage", blob)

    def test_partial_or_out_of_range_scores_rejected(self):
        rubric = [{"id": "a", "points": 2}, {"id": "b", "points": 1}]
        with self.assertRaises(ValueError):
            ab.parse_judge_scores('{"a": 1}', rubric)
        with self.assertRaises(ValueError):
            ab.parse_judge_scores('{"a": 3, "b": 1}', rubric)
        with self.assertRaises(ValueError):
            ab.parse_judge_scores('{"a": 1, "b": 1, "c": 1}', rubric)
        with self.assertRaises(ValueError):
            ab.parse_judge_scores("no json here", rubric)
        self.assertEqual(
            ab.parse_judge_scores('scores: {"a": 1.5, "b": 0}', rubric),
            {"a": 1.5, "b": 0.0},
        )


class RunEvalTest(unittest.TestCase):
    def test_end_to_end_with_fakes(self):
        scenarios = {"ab01-alert-triage": ab.load_scenarios()["ab01-alert-triage"]}
        seen_systems = []

        def runner(system, user):
            seen_systems.append(system)
            return "guided answer" if "Follow this skill" in system else "plain answer"

        def judge(system, user):
            # Fake judge: full marks only for the guided fake transcript.
            full = "guided answer" in user
            rubric = scenarios["ab01-alert-triage"]["rubric"]
            return json.dumps({c["id"]: (c["points"] if full else 0) for c in rubric})

        runs, summary = ab.run_eval(
            scenarios,
            runner,
            judge,
            repeats=3,
            seed=3,
            runner_label="fake-runner",
            judge_label="fake-judge",
            simulated=True,
        )
        self.assertEqual(len(runs), 6)
        self.assertTrue(all(r["simulated"] for r in runs))
        self.assertEqual(len({r["blind_id"] for r in runs}), 6)
        entry = summary["scenarios"]["ab01-alert-triage"]
        self.assertEqual(entry["guided"]["mean_fraction"], 1.0)
        self.assertEqual(entry["unguided"]["mean_fraction"], 0.0)
        self.assertEqual(entry["paired_delta_mean"], 1.0)
        self.assertEqual(entry["paired_n"], 3)

    def test_negative_delta_is_reported_not_hidden(self):
        records = [
            {"scenario_id": "s", "condition": "guided", "repeat": 1, "fraction": 0.2},
            {"scenario_id": "s", "condition": "unguided", "repeat": 1, "fraction": 0.8},
        ]
        summary = ab.summarize(records)
        self.assertAlmostEqual(summary["overall_paired_delta_mean"], -0.6)

    def test_unpaired_summary_is_null(self):
        records = [
            {"scenario_id": "s", "condition": "guided", "repeat": 1, "fraction": 0.5}
        ]
        entry = ab.summarize(records)["scenarios"]["s"]
        self.assertIsNone(entry["paired_delta_mean"])
        self.assertIsNone(entry["unguided"]["mean_fraction"])

    def test_simulated_transports_label_themselves(self):
        runner, judge = ab.simulated_transports()
        self.assertIn("SIMULATED", runner(ab.NEUTRAL_SYSTEM, "x"))
        scenario = ab.load_scenarios()["ab01-alert-triage"]
        system, user = ab.judge_prompt(scenario, "t")
        scores = ab.parse_judge_scores(judge(system, user), scenario["rubric"])
        self.assertEqual(set(scores), {c["id"] for c in scenario["rubric"]})

    def test_transport_without_key_refuses(self):
        call = ab.make_transport("openai", "some-model", None, "ONCALL_EVAL_NOPE_KEY")
        with self.assertRaises(ValueError):
            call("s", "u")


if __name__ == "__main__":
    unittest.main()
