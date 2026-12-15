import importlib.util
import pathlib
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "correlate.py"
spec = importlib.util.spec_from_file_location("mod", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def run(cands, anomaly="2026-03-04T14:07:00Z"):
    return mod.correlate({"anomaly_start": anomaly, "candidates": cands})


def cand(**kw):
    c = {
        "id": "d1",
        "service": "s",
        "kind": "deploy",
        "serving_at": "2026-03-04T14:05:00Z",
        "touches_signal_path": True,
    }
    c.update(kw)
    return c


class T(unittest.TestCase):
    def test_likely(self):
        self.assertEqual(run([cand()])["verdict"], "LIKELY")

    def test_after_anomaly_is_coincidence(self):
        r = run([cand(serving_at="2026-03-04T14:30:00Z")])
        self.assertEqual(r["verdict"], "COINCIDENCE")

    def test_clock_skew_allowance(self):
        r = run([cand(serving_at="2026-03-04T14:08:00Z")])
        self.assertEqual(r["verdict"], "LIKELY")

    def test_unread_diff_is_possible_not_likely(self):
        self.assertEqual(run([cand(touches_signal_path=None)])["verdict"], "POSSIBLE")

    def test_diff_off_path_is_coincidence(self):
        self.assertEqual(
            run([cand(touches_signal_path=False)])["verdict"], "COINCIDENCE"
        )

    def test_old_deploy_is_coincidence(self):
        r = run([cand(serving_at="2026-03-04T11:00:00Z")])
        self.assertEqual(r["verdict"], "COINCIDENCE")

    def test_config_push_flagged(self):
        r = run([cand(kind="config")])
        self.assertTrue(any("config push" in x for x in r["candidates"][0]["reasons"]))

    def test_no_candidates(self):
        self.assertEqual(run([])["verdict"], "NO_CANDIDATES")

    def test_top_candidate_is_strongest(self):
        r = run([cand(id="weak", touches_signal_path=None), cand(id="strong")])
        self.assertEqual(r["top_candidate"], "strong")

    def test_bad_timestamp_rejected(self):
        with self.assertRaises(ValueError):
            run([cand(serving_at="yesterday")])


if __name__ == "__main__":
    unittest.main()
