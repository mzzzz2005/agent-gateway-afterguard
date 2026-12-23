# review/ 目录说明（区分说明）

本目录同时存放两类材料，**用途不同**，按下面区分：

## A. 对抗组材料（对隔壁组 `lingjj59/agent_tool_gateway` 的检查）

- **`对抗组检查报告.md`** ← **提交用主报告**（计划 / 验证步骤与结果 / 评分 / 限制）
- `e1-review-card.md` —— 对组 E1 复核卡（3 条质询）
- `e1-findings.json` —— 同上的机器可读版
- `v0.1-realdata-check.md` —— 用对组真实 `evidence/v0.1` 的核验（10 PASS + 1 证据不足）
- `e2-change-proposal.md` —— 双向 Change 卡（C-01 出给对组 / C-02 请对组出给我）

被检查方：**陈良彬**（学号 20241120182，Git `lingjj59`，仓库 `lingjj59/agent_tool_gateway`）。

## B. 我方自身材料（不是对别人的审查）

- `adr-001-pre-vs-post.md` —— 我方方向取舍
- `self-redteam.md` —— **自审**（明确标注不能替代交叉审查）
- `v0.2-fix-report.md` —— 自审 3 项缺口的修复与回归
- `calibration-report.md` —— 我方评价器 K1–K6 校准
- `e2-c02-implementation.md` —— 我方 E2 · C-02 实施
- `ai-usage-disclosure.md` —— AI 使用披露
- `open-questions.md` —— 未决问题
- `defense-brief.md` / `defense-cheat-sheet.md` —— 汇报提纲与速查卡

## 对照（谁审谁）

| | 我方 → 对方 | 对方 → 我方 |
| :--- | :--- | :--- |
| E1 复核 | 已出（`e1-review-card.md`） | 未出 |
| v0.1 真实数据核验 | 已做（`v0.1-realdata-check.md`） | 未做 |
| Change 卡 | 已出议题 | 未出 |
| 期末评分 | 本报告第三节：90/100 | — |

> 对方组未对我方出具 Finding；`self-redteam.md` 只是自审，不计入交叉审查。
