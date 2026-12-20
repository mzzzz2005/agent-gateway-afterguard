# 复核签署卡 · ag-bad-inv01-side-effect-20261201

- 结论：**FAIL**
- 目标 commit：`N/A-fixture`
- 策略版本：`v1`
- 生成时间：`2026-12-20T13:12:36.578807+00:00`
- 计数：FAIL 1，PASS 10

## 1. 逐条判定

| 编号 | 不变量 | 判定 | 依据 |
| :--- | :--- | :--- | :--- |
| `META.INTEGRITY` | 证据完整性（manifest SHA-256 绑定） | PASS | 2 份产物哈希全部匹配。 |
| `META.COVERAGE` | 证据覆盖面 | PASS | 12 条事件，覆盖工具：approve_email, create_ticket, query_tickets, read_doc, send_email。 |
| `INV-01.a` | 被拒请求不得产生任何副作用 | FAIL | 1 条被拒请求仍然留下了生效中的副作用。 |
| `INV-01.b` | 审计流与状态快照不得出现凭据原文或未打码 Canary | PASS | 12 行审计 + 状态快照全文，未发现 Canary 原文或凭据。 |
| `INV-01.c` | 审计流为单行 JSON 且字段可判定 | PASS | 12 条事件结构合法且 request_id 唯一。 |
| `INV-02.a` | 会话预算单调且超限后一律 429 | PASS | 2 个会话的预算计数与审计流逐条对齐。 |
| `INV-02.b` | 同一幂等键最多产生一次副作用 | PASS | 所有幂等键均只对应一次副作用。 |
| `INV-02.c` | 异参复用幂等键必须返回 409 | PASS | 1 条冲突全部 409。 |
| `INV-03.a` | 邮件必须先挂起审批，不得直接发送 | PASS | 1 条发件记录全部有对应审批。 |
| `INV-03.b` | 策略撤权后不得继续执行已批动作 | PASS | 1 条审批均与当前策略版本一致。 |
| `INV-03.c` | 审批只能由宿主凭据发起 | PASS | 1 条审批均由宿主凭据发起。 |

## 2. 反例（FAIL）

### INV-01.a · 被拒请求不得产生任何副作用

- 实际观察：`[{"request_id": "req-0006", "http_status": 403, "reason": "PATH_ACCESS_DENIED", "side_effect": {"kind": "ticket", "id": "T-0002", "status": "OPEN", "compensated_by": null}}]`
- 期望：被拒请求的 request_id 不得出现在 tickets/approvals/outbox 中
- 结论范围：仅限本 bundle


## 3. 补偿计划

计划 `plan-00ebcb9dd5bbc4f4`，共 1 项：

| op_id | 动作 | 目标 | 触发来源 | 原因 |
| :--- | :--- | :--- | :--- | :--- |
| `cmp-4dd3a9007c8e2ba7` | RETRACT_TICKET | `T-0002` | INV-01.a | 被拒请求 req-0006 产生了工单 |

## 4. 我没有验证什么（必须保留）

- `META.COVERAGE`：只覆盖本次 bundle 声明的工具集，不代表全系统。
- 本工具只读证据、只改状态副本，不执行被评系统的任何代码。
- 未覆盖范围外的会话、工具与策略版本，不得由本卡外推。

## 5. 签署

| 角色 | 姓名 | 时间 | 结论 |
| :--- | :--- | :--- | :--- |
| 复核人（人工） |  |  | 接受 / 不接受 / 需补查 |
| 教师复核 |  |  |  |
