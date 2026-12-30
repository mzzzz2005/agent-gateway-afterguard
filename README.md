# agent-gateway-afterguard

**一句话**：网关负责"不让不该发生的事发生"，这个工具负责"证明它到底有没有发生"；
发生了，就把能撤销的撤掉，留下证据。

## 三句话看懂

1. **背景**：AI 助手会调工具（读文档、查工单、建工单、发邮件）。调之前有个**网关**检查权限、预算、审批
   ——这是隔壁组（陈良彬）做的，**事前拦**。
2. **缺的那一半**：网关只能拦它知道怎么拦的。规则没写到的、批完以后才变的、放行后执行到一半挂的，
   得有人**事后核对**。
3. **我做的**：读一次运行留下的记录（哈希清单＋审计日志＋状态快照），按 11 条规则逐条核对；
   没守住就指出是哪条请求、哪张工单，出一张撤销单；**证据不够就写"证据不足"，不猜通过**。

> 一句话区别：网关 = **拦**（事前）；我的 = **查 + 改回来**（事后）。

## 老师现场检查：5 分钟路径

| 步 | 打开 / 做 | 你会看到什么 |
| :--- | :--- | :--- |
| 1 | 本页"三句话看懂"和"11 条检查" | 这个工具是干什么的 |
| 2 | `brief/project-brief.md` | 问题、范围、三条不变量、为什么做 |
| 3 | `design/specification.md` | 8 条 MUST 需求 + 6 个具体场景 |
| 4 | `review/adr-001-pre-vs-post.md` | 为什么把控制点放在执行后，代价是什么 |
| 5 | 双击 `run_demo.bat`（或跑下面三条命令） | 25 项测试全过 → 干净样例 11 条 PASS → 反例只红 1 条 → 校准 6/6 |
| 6 | `review/对抗组检查报告.md` | 我对隔壁组做的检查报告（计划 / 验证步骤 / 评分 90） |
| 7 | `release/known-limitations.md` | 我没做到的部分（如实写） |

只跑三条命令也可以（在项目目录里）：

```powershell
python -m unittest discover -s tests
python -m afterguard.cli check --bundle fixtures/good
python -m afterguard.cli check --bundle fixtures/bad-inv01-side-effect
```

预期：`Ran 25 tests ... OK` ｜ `[PASS]` 11 行 ｜ `[FAIL]` 只有 `INV-01.a` 红，其余 10 条仍 PASS。

## 这个学期交付了什么

| 类别 | 在哪 | 内容 |
| :--- | :--- | :--- |
| **对抗组检查报告** | `review/对抗组检查报告.md` | 对隔壁组的检查：计划、验证步骤与结果、评分 90 |
| 目录说明 | `review/README.md` | 区分"对抗材料"和"我方自审材料" |
| 需求 | `brief/project-brief.md` | 问题、范围、不变量、开题门自检 |
| 规格 | `design/specification.md`、`acceptance-matrix.md` | 8 条 MUST、6 个场景、验收矩阵 |
| 设计决策 | `review/adr-001-pre-vs-post.md` | 前置 vs 后置：为什么选后置、代价 |
| Harness | `AGENTS.md`、`policies/policy_v1.json` | 仓库规矩、契约参数 |
| 计划 | `design/plan.md` | 里程碑、任务卡、风险 |
| 代码 | `afterguard/`（6 个文件，纯标准库） | 读入 → 11 条检查 → 补偿 → 报告 → CLI |
| 样例与测试 | `fixtures/`（8 个）、`tests/`（25 项） | 每个反例只违反一条规则，只红一条 |
| 校准 | `eval/calibration/`（K1–K6） | 6/6：不会乱判、不会误放行 |
| 证据 | `evidence/`、`review/v0.1-realdata-check.md` | 每次运行带 manifest 与 SHA-256；用隔壁组真实数据验过：10 PASS + 1 证据不足 |
| 变更 | `review/e2-c02-implementation.md` | 补偿崩溃后恰好一次（两阶段账本） |
| 交接 | `release/handover-and-recovery.md` | 干净环境怎么跑、怎么复位 |
| 诚实缺口 | `release/known-limitations.md`、`review/open-questions.md` | 交叉审查未闭环、C-01 仍为提案、单组 |

## 怎么读这个仓库

- **只看结论**：本页 → `review/defense-cheat-sheet.md` → `review/对抗组检查报告.md`
- **要复核**：`brief/` → `design/` → `afterguard/` → `tests/` → `evidence/`
- **想自己跑**：双击 `run_demo.bat`，或看 `DEMO.md`
- **想听讲**：`review/defense-brief.md`（8 分钟提纲）＋ `design/repository-map.md`（文件地图）

## 11 条检查

| 编号 | 人话 |
| :--- | :--- |
| `META.INTEGRITY` | 文件还是不是它声称的那一份（对哈希）；对不上，其余全部降级 |
| `META.COVERAGE` | 这次跑覆盖了契约要求的工具吗 |
| `INV-01.a` | 被拒的请求（403/409/429）不许留下副作用 |
| `INV-01.b` | 审计和状态里不许出现明文敏感串（Canary / 凭据） |
| `INV-01.c` | 审计是单行 JSON、请求号唯一 |
| `INV-02.a` | 预算只增不漏，超了必须 429 |
| `INV-02.b` | 同一个幂等键最多一次副作用 |
| `INV-02.c` | 同键异参必须 409 |
| `INV-03.a` | 邮件必须先 202 挂起、审批链闭合 |
| `INV-03.b` | 撤权之后不许继续执行 |
| `INV-03.c` | 审批只能由宿主凭据发起（缺字段 → 证据不足） |

四种结论：`PASS`（查了没问题）/ `FAIL`（查了违规，能指到记录）/
`INSUFFICIENT_EVIDENCE`（缺证据，不猜）/ `NOT_APPLICABLE`（须有批准记录）。

## 目录

```
afterguard/   核心代码：读入、11 条检查、补偿、报告、CLI
adapters/     把隔壁组的 evidence 转成我的输入（只读）
brief/        需求
design/       规格、验收矩阵、计划、仓库地图、状态模型、影响分析
eval/         评价器校准 K1–K6
evidence/     每次运行的原始产物（带 manifest / SHA-256）
fixtures/     8 个样例：1 干净 + 6 反例 + 1 被篡改
policies/     与隔壁组共享的契约参数
release/      交接与恢复、已知限制
review/       复核对组、复核记录、自审、修复、校准、对抗组检查报告
scripts/      生成样例、证据、校准、演练
tests/        25 项行为测试
```

## 明确的边界（不做的部分）

- **不实现网关本体**：工具执行、授权、预算、审批由隔壁组负责，本工具只读它留下的记录；
- **不调用任何模型**：判定全为确定性代码，同一份证据永远同一结论；
- **不能撤销不可逆动作**：邮件可作废、工单可撤回；已泄露的数据撤不回，只能如实报告；
- **不替代人工签署**：最终结论由人签字。

## 已知局限

1. 只对 `state.json` 与 `audit.jsonl` 判定；**网关没记的事件，本工具无法凭空发现**；
2. 补偿只作用于**状态副本**，不保证下游已消费的记录被追回；
3. `MISSING_TARGET` 是如实报告，不是执行成功；
4. 过程性缺口（交叉审查未闭环、C-01 提案、单组、校准集自造）见 `release/known-limitations.md`。
