"""补偿执行测试：恰好一次、可重复、可解释。"""

from __future__ import annotations

import unittest
from pathlib import Path

from afterguard.bundle import load_bundle
from afterguard.compensate import apply_plan, build_plan, op_id
from afterguard.invariants import run_checks

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"
CFG = {"secret_values": []}
NOW = "2026-12-01T09:00:00+00:00"


def plan_for(name: str):
    bundle = load_bundle(FIXTURES / name)
    return build_plan(run_checks(bundle, CFG)), bundle


class TestPlan(unittest.TestCase):
    def test_plan_is_deterministic(self):
        p1, _ = plan_for("bad-inv02-dup")
        p2, _ = plan_for("bad-inv02-dup")
        self.assertEqual(p1["plan_id"], p2["plan_id"])
        self.assertEqual(p1["entry_count"], 1)

    def test_clean_bundle_has_empty_plan(self):
        plan, _ = plan_for("good")
        self.assertEqual(plan["entry_count"], 0)

    def test_op_id_stable(self):
        self.assertEqual(op_id("RETRACT_TICKET", "T-0003"),
                         op_id("RETRACT_TICKET", "T-0003"))
        self.assertNotEqual(op_id("RETRACT_TICKET", "T-0003"),
                            op_id("VOID_EMAIL", "T-0003"))


class TestApply(unittest.TestCase):
    def test_apply_retracts_target(self):
        plan, bundle = plan_for("bad-inv01-side-effect")
        new_state, appended, summary = apply_plan(bundle.state, plan, now=NOW)
        self.assertEqual(summary["applied"], 1)
        ticket = next(t for t in new_state["tickets"] if t["ticket_id"] == "T-0002")
        self.assertEqual(ticket["status"], "RETRACTED")
        self.assertEqual(ticket["retracted_by"], op_id("RETRACT_TICKET", "T-0002"))
        self.assertEqual(len(appended), 1)

    def test_apply_is_exactly_once(self):
        plan, bundle = plan_for("bad-inv01-side-effect")
        first_state, _, first = apply_plan(bundle.state, plan, now=NOW)
        second_state, appended, second = apply_plan(first_state, plan, now=NOW)
        self.assertEqual(first["applied"], 1)
        self.assertEqual(second["applied"], 0)
        self.assertEqual(second["skipped_already_applied"], 1)
        self.assertEqual(appended, [])
        self.assertEqual(len(second_state["compensations"]),
                         len(first_state["compensations"]))

    def test_missing_target_is_reported_not_swallowed(self):
        plan, bundle = plan_for("bad-inv03-no-approval")
        broken = dict(bundle.state)
        broken["outbox"] = [o for o in broken["outbox"] if o["outbox_id"] != "O-0002"]
        new_state, appended, summary = apply_plan(broken, plan, now=NOW)
        self.assertEqual(summary["unresolved"], 1)
        self.assertEqual(appended[0]["status"], "MISSING_TARGET")
        self.assertFalse(any(o.get("status") == "VOIDED" for o in new_state["outbox"]))

    def test_original_state_not_mutated(self):
        plan, bundle = plan_for("bad-inv01-side-effect")
        before = bundle.state["tickets"][1]["status"]
        apply_plan(bundle.state, plan, now=NOW)
        self.assertEqual(bundle.state["tickets"][1]["status"], before)


if __name__ == "__main__":
    unittest.main()
