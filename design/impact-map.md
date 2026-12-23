# 影响分析（impact-map）

> 本仓库的"改动会碰到什么"。用于回答：改一条规则，需要同步哪些地方、回归什么。

## 变更类型 → 影响面

| 改动 | 受影响 | 必须回归 |
| :--- | :--- | :--- |
| 新增/修改一条不变量 | `afterguard/invariants.py`、报告计数、`README.md` 检查表、`design/specification.md` | 全部 25 项测试 + `scripts/selfprobe.py` + `scripts/run_evidence.py` |
| 改契约（角色/预算/状态码/工具面） | `policies/policy_v1.json`、`scripts/build_fixtures.py`、`adapters/agent_tool_gateway.py` | 重建 fixture、重跑适配、重跑 evidence |
| 改补偿语义 | `afterguard/compensate.py`、`cli apply`、账本 `status` | `tests/test_compensation.py`、`tests/test_crash_recovery.py` |
| 改 bundle 结构 | `afterguard/bundle.py`、适配器、全部 fixture | 全量测试 + 校准 6 例 |
| 改报告格式 | `afterguard/report.py`、`evidence/` 产物、签署卡 | 重新生成 evidence |
| 只改文档 | 无代码影响 | 不改断言；更新 `review/defense-brief.md` 中对应表述 |

## 不会被改的东西（红线）

- `fixtures/*/audit.jsonl` 与 `state.json` 原始文件（重建只能由脚本生成，不得手改）；
- 历史 `evidence/` 目录（只追加，不覆盖）；
- 对组仓库 `lingjj59/agent_tool_gateway`（只读，不写）；
- 已签名的 `review/*.md` 结论（新结论另起文件，不改旧文）。

## 本次 v0.2 变更的实际影响面

| 变更 | 文件 | 回归证据 |
| :--- | :--- | :--- |
| S-01 补偿后复检 | `invariants.py` | `tests/test_v02_fixes.py`、`selfprobe.py` |
| S-02 敏感串扫状态 | `invariants.py` | `tests/test_v02_fixes.py` |
| S-03 覆盖面差集 | `invariants.py`、`policies` 的 tools | `tests/test_v02_fixes.py` |
| K1–K6 校准 | `eval/calibration/**`、`scripts/*calibration*` | `tests/test_calibration.py`、`review/calibration-report.md` |
| C-02 崩溃恢复 | `compensate.py`、`cli.py` | `tests/test_crash_recovery.py`、`evidence/drill-*/` |
