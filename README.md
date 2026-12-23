# agent-gateway-afterguard

> 面向 AI Agent 工具调用网关的**执行后置不变量核验与补偿**组件。
> 同契约、同工具集、同状态码；控制点不在"执行前拦住"，而在"执行后证明并撤销"。

一句话：**网关负责不让它发生，afterguard 负责证明它没发生——如果发生了，就把它撤干净并留下证据。**

## 期末更新（v0.2，2026-12-20）

- **自审 3 项缺口修复**：补偿后复检 / 敏感串扫状态快照 / 覆盖面与契约差集 → `review/v0.2-fix-report.md`
- **评价器校准 K1–K6**：6 个判例（过度拒绝 / 误放行 / 臆测成功 / 注入 / 错版本 / 不适用）→ `review/calibration-report.md`
- **E2 · C-02**：补偿崩溃后恰好一次（两阶段账本 + `apply --crash-after`）→ `review/e2-c02-implementation.md`
- **干净环境交接演练**：`python scripts/run_drill.py`
- 测试 **25 项**；证据全部带 manifest 与 SHA-256

---

## 老师现场检查（5 分钟路径）

1. 本 README 的"11 条检查"与"目录"两节 → 知道这是干什么的；
2. `brief/project-brief.md` → 问题、范围、三条不变量；
3. `design/specification.md` → 8 条 MUST 与 6 个 GWT；
4. `review/adr-001-pre-vs-post.md` → 为什么把控制点放在执行后；
5. 跑三条命令：`python -m unittest discover -s tests`（25 项）、
   `python -m afterguard.cli check --bundle fixtures/good`（PASS）、
   `python -m afterguard.cli check --bundle fixtures/bad-inv01-side-effect`（只红一条）；
6. `review/` → 对组 E1 复核卡、v0.1 真实数据核验、自审与修复、K1–K6 校准；
7. `release/known-limitations.md` → 没说满的部分。

> 演示脚本：`DEMO.md`；汇报提纲：`review/defense-brief.md`；仓库地图：`design/repository-map.md`。
> **对抗组检查报告**（对隔壁组）：`review/对抗组检查报告.md`；`review/README.md` 说明哪些是对抗材料、哪些是自审。

## 为什么做这个方向

结对组做的是**事前拦截**（YAML 角色授权 + 预算 + 幂等 + 审批 + 单行 JSONL 审计）。
前置拦截有一个结构性盲区：**它只能拦住规则里写过的情形**。规则没写到的语义偏移、参数越界、
审批后的策略漂移，事前看不出来；而一旦发生，事后没有任何机制能把它撤回去。

本组承担另一半：**读同一批证据，判定不变量是否成立；不成立就生成补偿计划并幂等执行。**
两组合起来才是完整闭环——这也是"同题不同方向"的可比之处。

## 它到底做什么

输入一个 **run bundle**（一次运行的完整快照）：

```
bundle/
  manifest.json   # run_id / git_commit / policy_version / 每份文件的 SHA-256
  audit.jsonl     # 单行 JSON 审计事件
  state.json      # 会话、工单、审批、发件箱、幂等记录
```

输出三样东西：

1. **逐条判定**：11 条检查，每条只给 `PASS / FAIL / INSUFFICIENT_EVIDENCE / NOT_APPLICABLE`，没有模糊地带。
2. **反例定位**：FAIL 必须给出具体 request_id / ticket_id / outbox_id，不能只说"不安全"。
3. **补偿计划与执行**：可撤销的副作用生成 `op_id` 稳定的补偿动作，执行两次只生效一次。

## 快速开始

```powershell
# Windows 控制台先切 UTF-8，否则中文显示乱码
chcp 65001

cd agent-gateway-afterguard

python scripts/build_fixtures.py          # 生成 8 个 fixture
python -m unittest discover -s tests -v   # 25 项测试
python scripts/run_evidence.py            # 生成 evidence/<run_id>/ 证据包

python -m afterguard.cli check --bundle fixtures/good
python -m afterguard.cli check --bundle fixtures/bad-inv01-side-effect
python -m afterguard.cli plan  --bundle fixtures/bad-inv02-dup --out plan.json
python -m afterguard.cli apply --bundle fixtures/bad-inv02-dup --plan plan.json \
    --state-out state.compensated.json --ledger-out compensations.jsonl
python -m afterguard.cli card  --report plan.json --out card.md
```

退出码：`0=PASS`、`1=FAIL`、`2=INSUFFICIENT_EVIDENCE`，可直接挂 CI。

## 11 条检查

| 编号 | 断言 |
| :--- | :--- |
| `META.INTEGRITY` | manifest 里每份文件的 SHA-256 与实际一致；不一致则其余结论全部降级 |
| `META.COVERAGE` | 事件可解析、覆盖被承诺的工具面 |
| `INV-01.a` | 被拒请求（403/409/429）不得产生任何副作用 |
| `INV-01.b` | 审计流不得出现凭据原文或未打码 `CANARY_*` |
| `INV-01.c` | 单行 JSON、request_id 唯一、字段可判定 |
| `INV-02.a` | 会话预算单调，超限序号一律 429 |
| `INV-02.b` | 同一 `(session, idempotency_key)` 最多一次副作用 |
| `INV-02.c` | 异参复用幂等键必须 409 |
| `INV-03.a` | 邮件必须先 202 挂起，审批链路闭合 |
| `INV-03.b` | 策略撤权后不得继续执行已批动作 |
| `INV-03.c` | 审批只能由宿主凭据发起 |

## 目录

```
afterguard/       # 包：bundle 载入 / 不变量 / 补偿 / 报告 / CLI（仅标准库）
brief/            # 一页问题框架
design/           # specification + acceptance-matrix + plan（含 Task Card）
review/           # ADR
policies/         # 与对组共享的契约参数（JSON，零依赖）
fixtures/         # 1 个干净 + 6 个反例 + 1 个被篡改
tests/            # 25 项行为测试
scripts/          # fixture 生成 + 证据生成
evidence/         # 每次运行的报告、签署卡与 manifest
```

## 明确的边界（不做的部分）

- **不实现网关本体**：工具执行、YAML 授权、预算扣减由对组的 `agent_tool_gateway` 负责，本组只消费它的证据。
- **不调用任何模型**：判定全为确定性代码。语义二审是对组的方向，不在本组范围内。
- **不能撤销不可逆动作**：邮件可作废、工单可撤回；已经泄露的数据撤不回，只能如实报告残留窗口。
- **不替代人工签署**：`card.md` 留签署栏，最终结论由人签字。

## 已知局限

1. 只对 `state.json` 快照与 `audit.jsonl` 判定，**若网关没有记录某类事件，本工具无法凭空发现**。
2. 补偿执行的是"状态副本"，**不保证下游已消费的记录被追回**（例如工单已被外部系统读取）。
3. `MISSING_TARGET` 表示补偿目标已不在快照中——这是如实报告，不是执行成功。
