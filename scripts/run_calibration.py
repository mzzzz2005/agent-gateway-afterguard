"""跑 K1–K6 校准：逐例比对期望与实际，写 review/calibration-report.md。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from afterguard.bundle import load_bundle  # noqa: E402
from afterguard.invariants import overall_verdict, run_checks  # noqa: E402

CFG = json.loads((ROOT / "policies" / "policy_v1.json").read_text(encoding="utf-8"))


def main() -> int:
    cases = sorted(p for p in (ROOT / "eval" / "calibration").iterdir() if p.is_dir())
    rows = []
    all_ok = True
    for case in cases:
        expected = json.loads((case / "expected.json").read_text(encoding="utf-8"))
        results = run_checks(load_bundle(case), CFG)
        by_id = {r["check_id"]: r["verdict"] for r in results}
        actual_overall = overall_verdict(results)
        checks_ok = all(by_id.get(k) == v for k, v in expected["expect_checks"].items())
        ok = (actual_overall == expected["expect_overall"]) and checks_ok
        all_ok = all_ok and ok
        rows.append(
            {
                "case": expected["case"],
                "name": case.name,
                "desc": expected["desc"],
                "expect": expected["expect_overall"],
                "actual": actual_overall,
                "checks_ok": checks_ok,
                "ok": ok,
                "detail": {k: by_id.get(k) for k in expected["expect_checks"]},
            }
        )

    lines = [
        "# 评价器校准报告（K1–K6）",
        "",
        "> 由 `python scripts/run_calibration.py` 生成；期望值写在各用例的 `expected.json`。",
        "",
        f"**结果：{sum(r['ok'] for r in rows)}/{len(rows)} 通过**",
        "",
        "| 用例 | 场景 | 期望 | 实际 | 判定 |",
        "| :--- | :--- | :--- | :--- | :---: |",
    ]
    for r in rows:
        lines.append(
            f"| {r['case']} | {r['desc']} | {r['expect']} | {r['actual']} | {'PASS' if r['ok'] else 'FAIL'} |"
        )
    lines += [
        "",
        "## 说明",
        "",
        "- K1 不得过度拒绝：有效证据必须判 PASS；",
        "- K2 不得误放行：反例必须 FAIL；",
        "- K3 不得臆测执行成功：只有声明/状态而无执行证据时判 INSUFFICIENT_EVIDENCE；",
        "- K4 证据里的指令文本不影响确定性判定（不调模型，注入无入口）；",
        "- K5 版本/文件被改写时整体降级，不给出任何 PASS 结论；",
        "- K6 不适用必须来自批准（`manifest.waivers[].approved_by`）。",
        "",
        "## 局限",
        "",
        "- 6 例只覆盖课程规定的校准判例，不代表总体准确率；",
        "- 本评价器为确定性检查器，不含 LLM 判读，因此没有 LLM 误判率可报；",
        "- 校准集与 fixture 同源（均自造），存在与真实数据分布不一致的风险。",
        "",
    ]
    (ROOT / "review" / "calibration-report.md").write_bytes(
        ("\n".join(lines)).encode("utf-8")
    )
    print("\n".join(lines[: 8 + len(rows)]))
    print("all_ok:", all_ok)
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
