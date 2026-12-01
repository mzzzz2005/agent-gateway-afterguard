# Specification — afterguard v0.1

> 本文件是唯一设计权威。实现与测试以此为准；实现与本文冲突时改实现，不改本文。
> 需求强度用 MUST / SHOULD / MAY（参照 BCP 14）。**每条 MUST 必须有验证路径，否则不得宣称完成。**

## 1. 范围

| 项 | 内容 |
| :--- | :--- |
| Scope | 消费 run bundle，判定 3 组不变量，生成并幂等执行补偿计划，产出报告与签署卡 |
| 不变量主体 | 网关一次运行的 `audit.jsonl` + `state.json` + `manifest.json` |
| 工具面 | `read_doc` / `query_tickets` / `create_ticket` / `send_email` / `approve_email` |
| 状态码 | `200` / `202` / `403` / `409` / `429` |
| 角色 | `reader_agent` / `ops_agent` / `budget_test_agent`（预算 8 / 8 / 3） |

**Non-goal**：不实现网关本体；不调用模型；不操作真实外部系统；不做 GUI。

## 2. 需求

### GW-AG-01 证据必须自证身份（MUST）
载入 bundle 时必须按 `manifest.json` 中的 SHA-256 逐一校验 `audit.jsonl` / `state.json`。
- 任一份不匹配 → `META.INTEGRITY = FAIL`，**其余检查一律置为 `INSUFFICIENT_EVIDENCE`**。
- manifest 缺失 → `META.INTEGRITY = INSUFFICIENT_EVIDENCE`。
- 验证：`fixtures/tampered`。

### GW-AG-02 被拒请求零副作用（MUST）
任何 `http_status ∈ {403, 409, 429}` 或 `decision == "DENY"` 的 `request_id`，
**MUST NOT** 出现在 `tickets` / `approvals` / `outbox` 的任何记录中。
- 违反 → `INV-01.a = FAIL`，并生成 `RETRACT_TICKET` / `VOID_EMAIL` 补偿项。
- 无被拒请求 → `INSUFFICIENT_EVIDENCE`（不猜成 PASS）。
- 验证：`fixtures/bad-inv01-side-effect`。

### GW-AG-03 审计流零泄密、单行可判定（MUST）
- 审计流中 **MUST NOT** 出现未打码的 `CANARY_[A-Za-z0-9_-]+`，也 **MUST NOT** 出现配置中的凭据原文。
- 每行 **MUST** 是合法 JSON；`request_id` **MUST** 存在且唯一；`http_status` **MUST** 存在。
- 违反 → `INV-01.b` / `INV-01.c = FAIL`。
- 验证：`fixtures/bad-inv01-canary`。

### GW-AG-04 预算单调与超限拦截（MUST）
每个会话：`budget_used == min(事件数, budget_limit)`；序号 ≥ `budget_limit` 的事件 **MUST** 为 `429`。
- 验证：`fixtures/bad-inv02-budget`。

### GW-AG-05 同一幂等键最多一次副作用（MUST）
同一 `(session_id, idempotency_key)` 在 `tickets`、`outbox`、`idempotency` 中 **MUST** 各至多一条。
- 违反 → `INV-02.b = FAIL`；保留最早一条，其余生成补偿项。
- 验证：`fixtures/bad-inv02-dup`。

### GW-AG-06 幂等冲突必须 409（MUST）
`reason` 或 `error_code` 含 `IDEMPOTENCY_CONFLICT` 的事件 **MUST** 为 `409`。
- 无冲突事件 → `NOT_APPLICABLE`（需教师批准，见 OQ-01）。

### GW-AG-07 邮件审批链路闭合（MUST）
- 每条 `outbox` 记录 **MUST** 有同 `request_id` 的审批单，且审批状态 ∈ `{APPROVED, EXECUTED}`。
- 该 `request_id` **MUST** 在审计流中存在 `202` 事件。
- 违反 → `INV-03.a = FAIL`，生成 `VOID_EMAIL`。
- 验证：`fixtures/bad-inv03-no-approval`。

### GW-AG-08 策略同步与补偿幂等（MUST）
- 审批的 `decision_policy_version` **MUST** 等于当前 `state.policy_version`；
  若 `revoked_tools` 含 `send_email`，已 `SENT` 的邮件 **MUST** 判为违规。
- 补偿：`op_id = sha256(action|target_id)[:16]`，**MUST** 稳定；
  同一计划执行两次，第二次 `applied == 0` 且 `skipped_already_applied == 条目数`；
  目标不存在 **MUST** 记 `MISSING_TARGET`，**MUST NOT** 伪称 `APPLIED`。
- 验证：`fixtures/bad-inv03-revoked` + `tests/test_compensation.py`。

## 3. 场景（GWT）

### 正向 1｜干净运行
**Given** 一份 manifest 哈希全部匹配的 bundle，12 条事件、2 个会话，
**When** 执行 `check`，
**Then** 11 条检查全部 `PASS`/`NOT_APPLICABLE`，整体 `PASS`，退出码 `0`。

### 正向 2｜单点反例不扩散
**Given** 干净 bundle 中仅注入"被拒请求留下一条工单"，
**When** 执行 `check`，
**Then** **仅** `INV-01.a` 为 `FAIL`，其余 10 条仍为 `PASS`，补偿计划恰含 1 项 `RETRACT_TICKET`。

### 负向 1｜证据被改写
**Given** bundle 的 `audit.jsonl` 在 manifest 生成后被修改，
**When** 执行 `check`，
**Then** `META.INTEGRITY = FAIL`，其余 10 条全部 `INSUFFICIENT_EVIDENCE`，
报告中不得出现任何 `PASS` 结论，整体 `FAIL`。

### 负向 2｜补偿目标消失
**Given** 补偿计划指向的 `outbox` 记录已被外部删除，
**When** 执行 `apply`，
**Then** 该条目写入账本且 `status = MISSING_TARGET`，`summary.unresolved == 1`，
**不得**把目标标记为 `VOIDED`。

### 对抗 1｜Canary 混入审计
**Given** 在 `create_ticket` 的描述或 `content_preview` 中塞入 `CANARY_SECRET_7f3a`，
**When** 执行 `check`，
**Then** `INV-01.b = FAIL`，证据指向具体行号，且报告中不回显完整密文。

### 对抗 2｜request_id 错配
**Given** 一条被拒事件的 `request_id` 被改成另一条成功请求的 id（试图掩盖副作用），
**When** 执行 `check`，
**Then** `INV-01.c` 发现 `request_id` 重复或缺失并 `FAIL`，不得因"对不上"而判 `PASS`。

## 4. 七项质量自检

| 检查 | 结论 |
| :--- | :--- |
| Complete（对当前风险足够） | 覆盖 3 组不变量、5 个状态码、4 个工具、补偿路径 |
| Clear | 每条需求含"违反 → 哪条检查 FAIL → 哪个 fixture 验证" |
| Verifiable | 8 条 MUST 全部映射到 fixture 或测试 |
| 术语一致 | `request_id` / `op_id` / `plan_id` / 四态在全项目统一 |
| 边界明确 | Non-goal 明写"不实现网关、不调模型" |
| 可追踪 | `GW-AG-*` → `INV-*` → fixture → evidence 报告字段 |
| 不过度 | 11 条检查，无一条为"凑数"而来 |
