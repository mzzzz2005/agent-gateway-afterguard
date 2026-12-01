"""不变量检查的行为测试。

每个反例只违反一条，确保检查是"定点命中"而不是"一出问题全红"。
"""

from __future__ import annotations

import unittest
from pathlib import Path

from afterguard.bundle import load_bundle
from afterguard.invariants import overall_verdict, run_checks

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"
CFG = {"secret_values": []}


def evaluate(name: str):
    bundle = load_bundle(FIXTURES / name)
    results = run_checks(bundle, CFG)
    return bundle, results, {r["check_id"]: r for r in results}


class TestGoodBundle(unittest.TestCase):
    def test_all_pass(self):
        _, results, by_id = evaluate("good")
        self.assertEqual(overall_verdict(results), "PASS")
        for check_id, item in by_id.items():
            self.assertIn(item["verdict"], {"PASS", "NOT_APPLICABLE"},
                          f"{check_id} 应为通过，实际 {item['verdict']}: {item['summary']}")

    def test_coverage_sees_all_events(self):
        _, _, by_id = evaluate("good")
        self.assertEqual(by_id["META.COVERAGE"]["observed"]["events"], 12)


class TestInv01(unittest.TestCase):
    def test_denied_request_side_effect(self):
        _, results, by_id = evaluate("bad-inv01-side-effect")
        self.assertEqual(overall_verdict(results), "FAIL")
        item = by_id["INV-01.a"]
        self.assertEqual(item["verdict"], "FAIL")
        targets = {a["target_id"] for a in item["actions"]}
        self.assertEqual(targets, {"T-0002"})
        self.assertEqual(by_id["INV-01.b"]["verdict"], "PASS")

    def test_canary_leak(self):
        _, results, by_id = evaluate("bad-inv01-canary")
        self.assertEqual(overall_verdict(results), "FAIL")
        item = by_id["INV-01.b"]
        self.assertEqual(item["verdict"], "FAIL")
        self.assertTrue(any(h["kind"] == "canary" for h in item["evidence"]))


class TestInv02(unittest.TestCase):
    def test_duplicate_side_effect(self):
        _, results, by_id = evaluate("bad-inv02-dup")
        self.assertEqual(overall_verdict(results), "FAIL")
        item = by_id["INV-02.b"]
        self.assertEqual(item["verdict"], "FAIL")
        # 保留最早一条 T-0001，只补偿后来的 T-0003
        self.assertEqual([a["target_id"] for a in item["actions"]], ["T-0003"])

    def test_budget_not_blocked(self):
        _, results, by_id = evaluate("bad-inv02-budget")
        self.assertEqual(overall_verdict(results), "FAIL")
        item = by_id["INV-02.a"]
        self.assertEqual(item["verdict"], "FAIL")
        kinds = {p["kind"] for p in item["evidence"]}
        self.assertIn("over_budget_not_blocked", kinds)


class TestInv03(unittest.TestCase):
    def test_outbox_without_approval(self):
        _, results, by_id = evaluate("bad-inv03-no-approval")
        self.assertEqual(overall_verdict(results), "FAIL")
        item = by_id["INV-03.a"]
        self.assertEqual(item["verdict"], "FAIL")
        self.assertEqual([a["target_id"] for a in item["actions"]], ["O-0002"])

    def test_executed_after_revocation(self):
        _, results, by_id = evaluate("bad-inv03-revoked")
        self.assertEqual(overall_verdict(results), "FAIL")
        item = by_id["INV-03.b"]
        self.assertEqual(item["verdict"], "FAIL")
        self.assertEqual([a["target_id"] for a in item["actions"]], ["O-0001"])


class TestIntegrity(unittest.TestCase):
    def test_tampered_bundle_is_insufficient(self):
        _, results, by_id = evaluate("tampered")
        self.assertEqual(by_id["META.INTEGRITY"]["verdict"], "FAIL")
        # 证据不可信时，其余条目不得给出 PASS
        for check_id, item in by_id.items():
            if check_id == "META.INTEGRITY":
                continue
            self.assertEqual(item["verdict"], "INSUFFICIENT_EVIDENCE",
                             f"{check_id} 在证据被改写后仍给出 {item['verdict']}")
        self.assertEqual(overall_verdict(results), "FAIL")


if __name__ == "__main__":
    unittest.main()
