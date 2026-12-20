"""v0.2 回归：自审发现的三个缺口，各配一条测试。"""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from afterguard.bundle import load_bundle
from afterguard.compensate import apply_plan, build_plan
from afterguard.invariants import check_coverage, overall_verdict, run_checks

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"
CFG = {"secret_values": []}
CFG_CONTRACT = {"secret_values": [], "tools": ["read_doc", "query_tickets", "create_ticket", "send_email"]}


def rewrite(bundle_dir: Path, state: dict) -> None:
    state_bytes = (json.dumps(state, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    (bundle_dir / "state.json").write_bytes(state_bytes)
    manifest = json.loads((bundle_dir / "manifest.json").read_text(encoding="utf-8"))
    manifest["files"]["state.json"] = hashlib.sha256(state_bytes).hexdigest()
    manifest["files"]["audit.jsonl"] = hashlib.sha256(
        (bundle_dir / "audit.jsonl").read_bytes()
    ).hexdigest()
    (bundle_dir / "manifest.json").write_bytes(
        (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )


class TestCompensationRecognized(unittest.TestCase):
    """S-01：补偿执行后重新核验，不应再判 FAIL。"""

    def test_inv01a_passes_after_compensation(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "bundle"
            shutil.copytree(FIXTURES / "bad-inv01-side-effect", dst)
            bundle = load_bundle(dst)
            plan = build_plan(run_checks(bundle, CFG))
            new_state, _, _ = apply_plan(bundle.state, plan, now="2026-12-01T10:00:00+00:00")
            rewrite(dst, new_state)

            results = run_checks(load_bundle(dst), CFG)
            by_id = {r["check_id"]: r for r in results}
            self.assertEqual(by_id["INV-01.a"]["verdict"], "PASS")
            self.assertEqual(overall_verdict(results), "PASS")

    def test_unledgered_retraction_does_not_count(self):
        """没有账本记录的"已撤回"不算补偿，仍判 FAIL。"""
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "bundle"
            shutil.copytree(FIXTURES / "bad-inv01-side-effect", dst)
            state = json.loads((dst / "state.json").read_text(encoding="utf-8"))
            for t in state["tickets"]:
                if t["ticket_id"] == "T-0002":
                    t["status"] = "RETRACTED"
                    t["retracted_by"] = "cmp-forged000000000"
            rewrite(dst, state)
            by_id = {r["check_id"]: r for r in run_checks(load_bundle(dst), CFG)}
            self.assertEqual(by_id["INV-01.a"]["verdict"], "FAIL")


class TestCanaryInState(unittest.TestCase):
    """S-02：敏感串进入业务表也必须被检出。"""

    def test_canary_in_ticket_description(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "bundle"
            shutil.copytree(FIXTURES / "good", dst)
            state = json.loads((dst / "state.json").read_text(encoding="utf-8"))
            state["tickets"][0]["description"] = "漏出的 CANARY_SECRET_PROBE_1"
            rewrite(dst, state)
            by_id = {r["check_id"]: r for r in run_checks(load_bundle(dst), CFG)}
            self.assertEqual(by_id["INV-01.b"]["verdict"], "FAIL")
            self.assertTrue(any("tickets" in h["source"] for h in by_id["INV-01.b"]["evidence"]))


class TestCoverageDiff(unittest.TestCase):
    """S-03：只跑一个工具不能算覆盖契约工具面。"""

    def test_missing_tools_report_insufficient(self):
        bundle = load_bundle(FIXTURES / "good")
        bundle.events = [e for e in bundle.events if e.get("tool_name") == "read_doc"]
        item = check_coverage(bundle, CFG_CONTRACT)
        self.assertEqual(item["verdict"], "INSUFFICIENT_EVIDENCE")
        self.assertEqual(sorted(item["observed"]["missing"]),
                         ["create_ticket", "query_tickets", "send_email"])

    def test_full_coverage_passes(self):
        bundle = load_bundle(FIXTURES / "good")
        item = check_coverage(bundle, CFG_CONTRACT)
        self.assertEqual(item["verdict"], "PASS")


if __name__ == "__main__":
    unittest.main()
