"""干净环境交接演练：重建 fixture → 全量测试 → 核验 → 崩溃恢复 → 写证据。

    python scripts/run_drill.py
产物：evidence/<run_id>/drill/（summary.json、tests.txt、reports、崩溃前后状态）
"""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
import unittest
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from afterguard.bundle import load_bundle  # noqa: E402
from afterguard.compensate import apply_plan, build_plan  # noqa: E402
from afterguard.invariants import overall_verdict, run_checks  # noqa: E402
from afterguard.report import build_report  # noqa: E402

CFG = json.loads((ROOT / "policies" / "policy_v1.json").read_text(encoding="utf-8"))


def dump(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(
        (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    now = datetime.now(UTC)
    run_id = "drill-" + now.strftime("%Y%m%dT%H%M%SZ")
    out = ROOT / "evidence" / run_id / "drill"
    out.mkdir(parents=True, exist_ok=True)
    summary: dict = {"run_id": run_id, "generated_at": now.isoformat()}

    # 1) 重建 fixture（干净环境 = 从脚本重新生成）
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_fixtures.py")],
                   cwd=ROOT, check=True, capture_output=True)
    summary["fixtures_rebuilt"] = True

    # 2) 全量测试
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
    buffer = io.StringIO()
    result = unittest.TextTestRunner(stream=buffer, verbosity=2).run(suite)
    (out / "tests.txt").write_bytes(buffer.getvalue().encode("utf-8"))
    summary["tests"] = {"run": result.testsRun, "failures": len(result.failures),
                        "errors": len(result.errors), "ok": result.wasSuccessful()}

    # 3) 两个核验
    checks_summary = {}
    for name in ("good", "bad-inv01-side-effect"):
        bundle = load_bundle(ROOT / "fixtures" / name)
        results = run_checks(bundle, CFG)
        report = build_report(bundle=bundle, results=results,
                              overall=overall_verdict(results), generated_at=now.isoformat())
        dump(out / f"{name}.report.json", report)
        checks_summary[name] = report["overall"]
    summary["checks"] = checks_summary

    # 4) 崩溃恢复演练：apply crash_after=0 → 重放 → 应恰好一次
    bundle = load_bundle(ROOT / "fixtures" / "bad-inv02-dup")
    plan = build_plan(run_checks(bundle, CFG))
    s1, _, sum1 = apply_plan(bundle.state, plan, now=now.isoformat(), crash_after=0)
    dump(out / "crash.state.json", s1)
    s2, _, sum2 = apply_plan(s1, plan, now=now.isoformat())
    dump(out / "recovered.state.json", s2)
    ticket = next(t for t in s2["tickets"] if t["ticket_id"] == "T-0003")
    summary["crash_recovery"] = {
        "first_run": sum1,
        "second_run": sum2,
        "ticket_status": ticket["status"],
        "ledger_entries": len(s2["compensations"]),
    }

    dump(out / "summary.json", summary)
    files = sorted(p for p in out.rglob("*") if p.is_file() and p.name != "manifest.json")
    dump(out / "manifest.json", {
        "run_id": run_id,
        "generated_at": now.isoformat(),
        "files": {p.name: sha256(p) for p in files},
    })
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if (result.wasSuccessful() and summary["checks"]["good"] == "PASS") else 1


if __name__ == "__main__":
    raise SystemExit(main())
