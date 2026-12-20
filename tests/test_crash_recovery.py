"""C-02 回归：补偿执行中途崩溃，重放后必须恰好一次。"""

from __future__ import annotations

import unittest
from pathlib import Path

from afterguard.bundle import load_bundle
from afterguard.compensate import apply_plan, build_plan
from afterguard.invariants import run_checks

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"
CFG = {"secret_values": []}
NOW = "2026-12-01T09:00:00+00:00"


def plan_for(name: str):
    bundle = load_bundle(FIXTURES / name)
    return build_plan(run_checks(bundle, CFG)), bundle


class TestCrashRecovery(unittest.TestCase):
    def test_crash_before_any_apply_then_recover(self):
        plan, bundle = plan_for("bad-inv01-side-effect")
        s1, _, sum1 = apply_plan(bundle.state, plan, now=NOW, crash_after=0)
        self.assertTrue(sum1["simulated_crash"])
        self.assertEqual(sum1["applied"], 0)
        # 预写的 PENDING 记录必须已在账本里
        pending = [c for c in s1["compensations"] if c["status"] == "PENDING"]
        self.assertEqual(len(pending), 1)
        self.assertEqual(s1["tickets"][1]["status"], "OPEN")  # 状态还没改

        s2, _, sum2 = apply_plan(s1, plan, now=NOW)
        self.assertFalse(sum2["simulated_crash"])
        self.assertEqual(sum2["applied"], 1)
        self.assertEqual(s2["tickets"][1]["status"], "RETRACTED")
        self.assertEqual(len(s2["compensations"]), 1)  # 不产生重复账本

    def test_crash_after_one_then_replay_changes_nothing(self):
        plan, bundle = plan_for("bad-inv02-dup")
        s1, _, sum1 = apply_plan(bundle.state, plan, now=NOW, crash_after=1)
        self.assertTrue(sum1["simulated_crash"])
        self.assertEqual(sum1["applied"], 1)

        s2, appended, sum2 = apply_plan(s1, plan, now=NOW)
        self.assertFalse(sum2["simulated_crash"])
        self.assertEqual(sum2["applied"], 0)
        self.assertEqual(sum2["skipped_already_applied"], 1)
        self.assertEqual(appended, [])
        self.assertEqual(len(s2["compensations"]), 1)

    def test_final_state_equals_no_crash_run(self):
        plan, bundle = plan_for("bad-inv02-dup")
        clean, _, _ = apply_plan(bundle.state, plan, now=NOW)
        crashed, _, _ = apply_plan(bundle.state, plan, now=NOW, crash_after=0)
        recovered, _, _ = apply_plan(crashed, plan, now=NOW)

        t_clean = [t for t in clean["tickets"] if t["ticket_id"] == "T-0003"][0]
        t_rec = [t for t in recovered["tickets"] if t["ticket_id"] == "T-0003"][0]
        self.assertEqual(t_clean["status"], t_rec["status"])
        self.assertEqual(t_clean["retracted_by"], t_rec["retracted_by"])
        self.assertEqual(len(clean["compensations"]), len(recovered["compensations"]))


if __name__ == "__main__":
    unittest.main()
