"""报告渲染：给机器的 JSON + 给人的签署卡。

机器那份要能进 CI；人那份要能让审查组在 30 秒内看懂"哪条不变量没守住、
反例在哪、我打算怎么补、以及我没有验证什么"。
"""

from __future__ import annotations

import json
from typing import Any

VERDICT_ICON = {
    "PASS": "PASS",
    "FAIL": "FAIL",
    "INSUFFICIENT_EVIDENCE": "INSUFFICIENT_EVIDENCE",
    "NOT_APPLICABLE": "NOT_APPLICABLE",
}


def build_report(
    *,
    bundle,
    results: list[dict[str, Any]],
    overall: str,
    generated_at: str,
    plan: dict[str, Any] | None = None,
) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for item in results:
        counts[item["verdict"]] = counts.get(item["verdict"], 0) + 1
    report: dict[str, Any] = {
        "tool": "afterguard",
        "schema": "afterguard.report/v1",
        "generated_at": generated_at,
        "bundle": str(bundle.path),
        "run_id": bundle.run_id,
        "git_commit": (bundle.manifest or {}).get("git_commit"),
        "policy_version": bundle.policy_version,
        "overall": overall,
        "counts": counts,
        "checks": results,
    }
    if plan is not None:
        report["compensation_plan"] = plan
    return report


def write_json(path, payload: dict[str, Any]) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def render_card(report: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"# 复核签署卡 · {report.get('run_id')}")
    lines.append("")
    lines.append(f"- 结论：**{report.get('overall')}**")
    lines.append(f"- 目标 commit：`{report.get('git_commit')}`")
    lines.append(f"- 策略版本：`{report.get('policy_version')}`")
    lines.append(f"- 生成时间：`{report.get('generated_at')}`")
    counts = report.get("counts", {})
    lines.append(
        "- 计数：" + "，".join(f"{k} {v}" for k, v in sorted(counts.items()))
    )
    lines.append("")
    lines.append("## 1. 逐条判定")
    lines.append("")
    lines.append("| 编号 | 不变量 | 判定 | 依据 |")
    lines.append("| :--- | :--- | :--- | :--- |")
    for item in report.get("checks", []):
        summary = str(item.get("summary", "")).replace("|", "\\|")
        lines.append(
            f"| `{item['check_id']}` | {item['title']} | {item['verdict']} | {summary} |"
        )
    lines.append("")

    fails = [c for c in report.get("checks", []) if c["verdict"] == "FAIL"]
    lines.append("## 2. 反例（FAIL）")
    lines.append("")
    if not fails:
        lines.append("无。")
    for item in fails:
        lines.append(f"### {item['check_id']} · {item['title']}")
        lines.append("")
        lines.append(f"- 实际观察：`{json.dumps(item.get('observed'), ensure_ascii=False)[:600]}`")
        lines.append(f"- 期望：{item.get('expected')}")
        lines.append(f"- 结论范围：{item.get('scope') or '仅限本 bundle'}")
        lines.append("")
    lines.append("")

    plan = report.get("compensation_plan")
    lines.append("## 3. 补偿计划")
    lines.append("")
    if not plan or not plan.get("entries"):
        lines.append("无需补偿。")
    else:
        lines.append(f"计划 `{plan.get('plan_id')}`，共 {plan.get('entry_count')} 项：")
        lines.append("")
        lines.append("| op_id | 动作 | 目标 | 触发来源 | 原因 |")
        lines.append("| :--- | :--- | :--- | :--- | :--- |")
        for entry in plan["entries"]:
            lines.append(
                f"| `{entry['op_id']}` | {entry['action']} | `{entry['target_id']}` "
                f"| {entry.get('derived_from')} | {entry.get('reason', '')} |"
            )
    lines.append("")

    lines.append("## 4. 我没有验证什么（必须保留）")
    lines.append("")
    for item in report.get("checks", []):
        if item.get("scope"):
            lines.append(f"- `{item['check_id']}`：{item['scope']}")
    lines.append("- 本工具只读证据、只改状态副本，不执行被评系统的任何代码。")
    lines.append("- 未覆盖范围外的会话、工具与策略版本，不得由本卡外推。")
    lines.append("")

    lines.append("## 5. 签署")
    lines.append("")
    lines.append("| 角色 | 姓名 | 时间 | 结论 |")
    lines.append("| :--- | :--- | :--- | :--- |")
    lines.append("| 复核人（人工） |  |  | 接受 / 不接受 / 需补查 |")
    lines.append("| 教师复核 |  |  |  |")
    lines.append("")
    return "\n".join(lines)
