# Acceptance Matrix — afterguard v0.1

每一行都是一条可判定的承诺：**要求 → 场景 → 判定方式 → 证据位置 → 不在承诺内**。

| Req | 场景 | 判定方式（自动/半自动） | 证据位置 | 不在承诺内的部分 |
| :--- | :--- | :--- | :--- | :--- |
| GW-AG-01 | 哈希被改写 | 自动：`META.INTEGRITY` | `fixtures/tampered` → `evidence/*/tampered/report.json` | 不能证明"原始运行本身真实"，只能证明"文件未被改动" |
| GW-AG-02 | 403 后仍落库 | 自动：`INV-01.a` + 补偿项 | `fixtures/bad-inv01-side-effect` | 不判定"为什么被拒"，只判定"被拒后有没有副作用" |
| GW-AG-03 | Canary 未打码 | 自动：`INV-01.b` 正则 | `fixtures/bad-inv01-canary` | 只覆盖 `CANARY_` 与配置内凭据，不覆盖未知格式密钥 |
| GW-AG-03 | 审计行损坏 | 自动：`INV-01.c` | `bad_lines` / 重复 `request_id` 用例 | 不修复日志，只报告 |
| GW-AG-04 | 超预算仍放行 | 自动：`INV-02.a` 逐条对齐 | `fixtures/bad-inv02-budget` | 不预测未来请求，只看已发生序列 |
| GW-AG-05 | 同键双写 | 自动：`INV-02.b` 分组计数 | `fixtures/bad-inv02-dup` | 不对"哪一条才是用户本意"下判断，只保留最早 |
| GW-AG-06 | 冲突返 200 | 自动：`INV-02.c` | 干净 bundle 内 409 事件 | 无冲突事件时为 N/A，需教师批准 |
| GW-AG-07 | 无审批直发 | 自动：`INV-03.a` 三条件 | `fixtures/bad-inv03-no-approval` | 不校验邮件正文语义，只看链路 |
| GW-AG-08 | 撤权后仍执行 | 自动：`INV-03.b` 版本比对 | `fixtures/bad-inv03-revoked` | 不回溯"批的时候是否合规"，只看当前版本 |
| GW-AG-08 | 补偿重复执行 | 自动：两次 `apply` 比对 | `evidence/*/compensation/*.ledger.run2.json` | 不保证下游已消费记录被追回 |

## 判定口径

- 每条检查只允许四种结论：`PASS` / `FAIL` / `INSUFFICIENT_EVIDENCE` / `NOT_APPLICABLE`。
- **`INSUFFICIENT_EVIDENCE` 不是 PASS**：缺事件、缺会话表、缺审批记录时一律判不足。
- **`NOT_APPLICABLE` 必须来自批准**：manifest 的 `waivers[].approved_by` 为空时，报告会标注"需教师批准"。
- 整体结论取最严重者：`FAIL > INSUFFICIENT_EVIDENCE > PASS`（N/A 不参与排序）。

## 与对组契约的对齐点

| 契约项 | 对组 `agent_tool_gateway` | 本组 `afterguard` | 是否一致 |
| :--- | :--- | :--- | :--- |
| 工具集 | read_doc / query_tickets / create_ticket / send_email | 同（+ `approve_email` 审批动作） | ✅ |
| 状态码 | 200/202/403/409/429 | 同 | ✅ |
| 角色与预算 | 8 / 8 / 3 | 同 | ✅ |
| 审计格式 | 单行 JSONL，禁密钥原文 | 同，并额外禁止未打码 Canary | ✅（本组更严） |
| 判定时点 | 执行前 | 执行后 | **故意不同**，即本次取舍的主变量 |

> 契约一致是本组结论能与对组比较的前提；判定时点不同是本组的"方向"。
> 若对组改了状态码或字段名，本组必须同步 `policies/policy_v1.json` 并重跑全部 fixture。
