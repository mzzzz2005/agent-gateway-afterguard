# 状态模型（state-model）

```mermaid
stateDiagram-v2
    [*] --> BundleLoaded: 读 manifest/audit/state
    BundleLoaded --> Verdicts: 11 条判定
    Verdicts --> PASS: 无 FAIL 且无证据不足
    Verdicts --> FAIL: 至少一条违规
    Verdicts --> INSUFFICIENT: 缺证据（完整性/覆盖/字段缺失）
    Verdicts --> NOT_APPLICABLE: 有批准记录的 waiver
    FAIL --> Plan: 生成补偿项
    Plan --> Pending: 阶段1 预写 PENDING 账本
    Pending --> Applied: 改目标状态成功
    Pending --> MissingTarget: 目标已不存在
    Applied --> [*]
    MissingTarget --> [*]
    Pending --> Replay: 崩溃后重放
    Replay --> Applied
```

## 数据对象

| 对象 | 关键字段 | 说明 |
| :--- | :--- | :--- |
| `bundle` | `manifest.files{name: sha256}`、`audit.jsonl`、`state.json` | 一次运行的完整快照 |
| `event` | `request_id`、`http_status`、`decision`、`reason`、`details.arguments` | 单行 JSON 审计事件 |
| 副作用记录 | `tickets` / `approvals` / `outbox`，各带 `request_id` | 与事件靠 `request_id` 关联 |
| 判定 | `check_id` + 四态 + `observed` / `expected` / `evidence` / `actions` | 每条结论自带范围（`scope`） |
| 补偿 | `op_id = sha256(action\|target_id)[:16]`、`status` | `PENDING → APPLIED / MISSING_TARGET` |
| 账本 | `state.compensations[]` | 补偿的唯一事实来源；跑两次只有一个 `op_id` |

## 三条不变量与检查的对应

| 不变量 | 检查 |
| :--- | :--- |
| INV-01 证据完整与零泄密 | `META.INTEGRITY`、`META.COVERAGE`、`INV-01.a/b/c` |
| INV-02 被拒无副作用、幂等唯一、预算单调 | `INV-01.a`、`INV-02.a/b/c` |
| INV-03 审批闭合与策略同步 | `INV-03.a/b/c` |
