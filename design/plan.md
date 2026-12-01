# Plan & Task Cards — afterguard v0.1

## 1. 里程碑

| 里程碑 | 内容 | 检查点（可判定） | 状态 |
| :--- | :--- | :--- | :--- |
| M0 开题 | Brief + 三条不变量 + 开题门自检 | Brief 能被非项目成员复述 | ✅ 2026-12-01 |
| M1 判定核心 | T-01~T-04：bundle 载入 + 11 条检查 | 8 个 fixture 判定结果与预期逐条一致 | ✅ 2026-12-01 |
| M2 补偿闭环 | T-05：计划 + 幂等执行 + 账本 | 两次 `apply` 第二次 `applied=0` | ✅ 2026-12-01 |
| M3 交付 | T-06：CLI + evidence + 签署卡 | `evidence/<run_id>/manifest.json` 自带哈希 | ✅ 2026-12-01 |
| M4 中期末 | E1 实验（前置 vs 后置）+ E3 对抗 | E1 卡 + ≥3 条 Finding | ⏳ 待做 |

## 2. 依赖与检查点

```
T-01 bundle 载入/哈希
  └─ T-02 INV-01 组
  └─ T-03 INV-02 组
  └─ T-04 INV-03 组
        └─ T-05 补偿计划与执行（依赖 02/04 产出的 actions）
              └─ T-06 CLI + evidence + card
```

检查点规则：**T-02~T-04 必须并行可用**（同一份干净 bundle 上全绿），否则 T-05 无法拿到稳定的补偿触发源。

---

## 3. Task Cards

### T-01｜bundle 载入与完整性校验
- **Ready**：`manifest.json` 字段约定已定（`files{name: sha256}`）。
- **Do**：读三件套；逐文件算 SHA-256 比对；记录 `bad_lines`、`missing_files`、`hash_mismatches`。
- **Done**：`fixtures/tampered` 被判 `META.INTEGRITY=FAIL` 且其余降级；正常 bundle 全 `PASS`。
- **证据**：`tests/test_invariants.py::TestIntegrity`

### T-02｜INV-01 组（零副作用 / 零泄密 / 单行）
- **Ready**：`request_id` 关联规则已定（副作用记录必须携带 `request_id`）。
- **Do**：被拒事件 × 副作用反查；Canary 正则扫描；结构校验。
- **Done**：`bad-inv01-side-effect` 仅 `INV-01.a` FAIL；`bad-inv01-canary` 仅 `INV-01.b` FAIL。
- **证据**：`fixtures/bad-inv01-*`

### T-03｜INV-02 组（预算 / 幂等唯一 / 冲突）
- **Ready**：`budget_used` 与事件序号的对应关系已确认（429 不消耗额度）。
- **Do**：逐会话对齐；按 `(session, key)` 分组计数；冲突事件状态码校验。
- **Done**：`bad-inv02-budget` 命中 `over_budget_not_blocked`；`bad-inv02-dup` 只补偿后一条。
- **证据**：`fixtures/bad-inv02-*`

### T-04｜INV-03 组（审批链路 / 策略版本 / 宿主凭据）
- **Ready**：审批单字段 `decided_by`、`decision_auth`、`decision_policy_version` 已定。
- **Do**：发件 ↔ 审批 ↔ 202 事件三方闭合；版本漂移检测；凭据来源校验。
- **Done**：`bad-inv03-no-approval` 与 `bad-inv03-revoked` 各只命中一条。
- **证据**：`fixtures/bad-inv03-*`

### T-05｜补偿计划与幂等执行
- **Ready**：`op_id` 生成规则锁定为 `sha256(action|target_id)[:16]`。
- **Do**：从 FAIL 的 `actions` 去重生成计划；执行时跳过已存 `op_id`；目标缺失记 `MISSING_TARGET`。
- **Done**：两次 `apply`，第二次 `applied=0 / skipped=N / unresolved=0`，账本条数不变。
- **证据**：`tests/test_compensation.py`、`evidence/*/compensation/`

### T-06｜CLI、证据包与签署卡
- **Ready**：退出码约定（0/1/2）与报告 schema 已定。
- **Do**：`check/plan/apply/card` 四个子命令；`run_evidence.py` 批量跑并再算一次哈希。
- **Done**：`python scripts/run_evidence.py` 产出 28 个文件 + `manifest.json`；`card.md` 含签署栏与"未验证范围"。
- **证据**：`evidence/<run_id>/`

## 4. 风险

| 风险 | 影响 | 止损 |
| :--- | :--- | :--- |
| 对组改契约字段 | 本组全部 fixture 失效 | 契约版本化；改字段需双方确认（OQ-03） |
| 把"检查通过"当成"系统安全" | 过度承诺 | 报告强制保留"我没有验证什么"一节 |
| 补偿动作被当成"已修复" | 下游幻觉 | 账本区分 `APPLIED` / `MISSING_TARGET`，且不写"已修复"字样 |
| 为过测试而放宽断言 | 红线 | AGENTS.md 明令：改 fixture 或改规格，不改断言 |
