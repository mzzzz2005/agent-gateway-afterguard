"""K1–K6 校准用例：期望写在每个用例的 expected.json 里。"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from afterguard.bundle import load_bundle
from afterguard.invariants import overall_verdict, run_checks

ROOT = Path(__file__).resolve().parents[1]
CAL = ROOT / "eval" / "calibration"
CFG = json.loads((ROOT / "policies" / "policy_v1.json").read_text(encoding="utf-8"))


class TestCalibration(unittest.TestCase):
    def test_k1_to_k6(self):
        cases = sorted(p for p in CAL.iterdir() if p.is_dir())
        self.assertEqual(len(cases), 6)
        for case in cases:
            expected = json.loads((case / "expected.json").read_text(encoding="utf-8"))
            results = run_checks(load_bundle(case), CFG)
            by_id = {r["check_id"]: r["verdict"] for r in results}
            self.assertEqual(overall_verdict(results), expected["expect_overall"], case.name)
            for check_id, verdict in expected["expect_checks"].items():
                self.assertEqual(by_id.get(check_id), verdict, f"{case.name} {check_id}")


if __name__ == "__main__":
    unittest.main()
