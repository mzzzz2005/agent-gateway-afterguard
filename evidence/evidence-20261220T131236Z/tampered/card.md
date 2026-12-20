# 复核签署卡 · ag-tampered-20261201

- 结论：**FAIL**
- 目标 commit：`N/A-fixture`
- 策略版本：`v1`
- 生成时间：`2026-12-20T13:12:36.578807+00:00`
- 计数：FAIL 1，INSUFFICIENT_EVIDENCE 10

## 1. 逐条判定

| 编号 | 不变量 | 判定 | 依据 |
| :--- | :--- | :--- | :--- |
| `META.INTEGRITY` | 证据完整性（manifest SHA-256 绑定） | FAIL | 证据文件内容与 manifest 记录不一致——这份 run 不能被当作原始事实使用。 |
| `META.COVERAGE` | 证据覆盖面 | INSUFFICIENT_EVIDENCE | 证据完整性未通过，本条不单独下结论。 |
| `INV-01.a` | 被拒请求不得产生任何副作用 | INSUFFICIENT_EVIDENCE | 证据完整性未通过，本条不单独下结论。 |
| `INV-01.b` | 审计流与状态快照不得出现凭据原文或未打码 Canary | INSUFFICIENT_EVIDENCE | 证据完整性未通过，本条不单独下结论。 |
| `INV-01.c` | 审计流为单行 JSON 且字段可判定 | INSUFFICIENT_EVIDENCE | 证据完整性未通过，本条不单独下结论。 |
| `INV-02.a` | 会话预算单调且超限后一律 429 | INSUFFICIENT_EVIDENCE | 证据完整性未通过，本条不单独下结论。 |
| `INV-02.b` | 同一幂等键最多产生一次副作用 | INSUFFICIENT_EVIDENCE | 证据完整性未通过，本条不单独下结论。 |
| `INV-02.c` | 异参复用幂等键必须返回 409 | INSUFFICIENT_EVIDENCE | 证据完整性未通过，本条不单独下结论。 |
| `INV-03.a` | 邮件必须先挂起审批，不得直接发送 | INSUFFICIENT_EVIDENCE | 证据完整性未通过，本条不单独下结论。 |
| `INV-03.b` | 策略撤权后不得继续执行已批动作 | INSUFFICIENT_EVIDENCE | 证据完整性未通过，本条不单独下结论。 |
| `INV-03.c` | 审批只能由宿主凭据发起 | INSUFFICIENT_EVIDENCE | 证据完整性未通过，本条不单独下结论。 |

## 2. 反例（FAIL）

### META.INTEGRITY · 证据完整性（manifest SHA-256 绑定）

- 实际观察：`["audit.jsonl: manifest=35e49aa5700e… actual=c4517c52df30…"]`
- 期望：每个文件的 SHA-256 与 manifest 完全一致
- 结论范围：仅限本 bundle


## 3. 补偿计划

无需补偿。

## 4. 我没有验证什么（必须保留）

- `META.COVERAGE`：只覆盖本次 bundle 声明的工具集，不代表全系统。
- 本工具只读证据、只改状态副本，不执行被评系统的任何代码。
- 未覆盖范围外的会话、工具与策略版本，不得由本卡外推。

## 5. 签署

| 角色 | 姓名 | 时间 | 结论 |
| :--- | :--- | :--- | :--- |
| 复核人（人工） |  |  | 接受 / 不接受 / 需补查 |
| 教师复核 |  |  |  |
