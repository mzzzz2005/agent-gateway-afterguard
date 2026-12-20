# E2 · C-02 实施报告：补偿崩溃后恰好一次

> 对应 `review/e2-change-proposal.md` 的 C-02。
> **性质说明**：C-02 原本是请对组出给我的 Change；对组未提出。
> 我方因自审发现（补偿执行无事务、崩溃会留下半完成状态）而先行实施，**不伪称这是对方组的要求**。
> 原始提案仍保留在 `review/e2-change-proposal.md`。

## 变更内容（有限）

给补偿执行加**两阶段**：

1. **预写**：把本次计划里尚未出现的每条补偿，以 `status="PENDING"` 写进 `compensations` 账本；
2. **执行**：逐条改目标状态（`RETRACTED` / `VOIDED`），成功则把账本条目改为 `APPLIED`。

崩溃恢复规则：
- 账本里 `PENDING` 的条目，重放时**接着做**（不重复建条目）；
- 已经 `APPLIED` / `MISSING_TARGET` 的条目，重放时**跳过**；
- 目标状态带 `retracted_by` / `voided_by = op_id` 的，重放时识别为"已完成"，不二次改。

## 接口变化

- `apply_plan(..., crash_after=N)`：模拟"执行到第 N 条后进程被杀"（仅测试/演练用，正常调用语义不变）；
- CLI：`apply --crash-after N`，模拟崩溃时退出码 **9**（区别于 0 成功 / 1 FAIL / 2 证据不足）；
- 账本条目的字段：新增 `status`（`PENDING` → `APPLIED` / `MISSING_TARGET`）、`created_at`、`applied_at`。

## 回归

`tests/test_crash_recovery.py`（3 项）：

| 用例 | 断言 |
| :--- | :--- |
| 第一笔崩溃后恢复 | 崩溃后账本有 1 条 `PENDING`、目标未变；重放后 `applied=1`、目标 `RETRACTED`、账本仍 1 条 |
| 执行一条后崩溃再重放 | 重放 `applied=0`、`skipped=1`、不新增账本条目 |
| 崩溃恢复 == 不崩溃 | 恢复后的目标状态与稳定执行的最终状态一致（同 `retracted_by`） |

全量测试 **25 项通过**（含既有 21 项）。

## 干净环境演练（`scripts/run_drill.py`）

```
fixtures 重建 → 25 项测试 → 点检 good=PASS / bad=FAIL
→ crash_after=0 → 账本 1 条 PENDING → 重放 applied=1 → T-0003=RETRACTED
```

演练产物在 `evidence/drill-<timestamp>/drill/`（含 tests.txt、状态快照、manifest）。

## 没有做的事

- 未覆盖"断电 / 磁盘损坏"——只保证进程级中断后重放一致；
- 未接入真实外部系统，补偿仍只作用于本地 state 副本；
- C-01（撤权后历史动作处置）仍为提案，未实施。

| 角色 | 姓名 | 时间 | 结论 |
| :--- | :--- | :--- | :--- |
| 实施人 | 【你的姓名】 | 2026-12-20 | 已实施并回归 |
| 独立复核 | | | 待（对组未参与） |
