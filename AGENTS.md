# AGENTS.md — `agent-gateway-afterguard` 协作与执行总规

## 1. 定位与必读顺序

对 AI Agent 工具调用网关的**执行后置不变量核验与补偿**组件。
纯后端、零外网、零第三方依赖（Python 3.11+ 标准库），全本地 fixture 数据。

**新会话必读顺序**：
`brief/project-brief.md` → `design/specification.md` → `design/acceptance-matrix.md` →
`design/plan.md` → `review/adr-001-pre-vs-post.md` → 本文件。

## 2. 目录地图与权威边界

| 目录 | 职责与权威边界 |
| :--- | :--- |
| `brief/` | 开题 Brief：范围、`INV-01`—`INV-03`、开题门自检、人机责任、Assumptions、Open Questions |
| `design/` | **唯一设计权威**：`specification.md`、`acceptance-matrix.md`、`plan.md` |
| `afterguard/` | 实现：bundle 载入、不变量检查、补偿计划与执行、报告、CLI |
| `policies/` | 与对组共享的契约参数（角色、预算、状态码、打码模式） |
| `fixtures/` | 1 干净 + 6 反例 + 1 篡改，全部由 `scripts/build_fixtures.py` 确定性生成 |
| `tests/` | 行为测试，**每个反例只允许一条 FAIL**（定点命中，不许一红全红） |
| `evidence/` | **只存带 Run ID 与 SHA-256 的原始运行产物**，禁止手写"已通过" |
| `review/` | 决策记录（ADR）与人工签署材料 |
| `scripts/` | fixture 与 evidence 生成；脚本本身可被审查，结果必须可重跑 |

## 3. 五条硬约定

1. **判定必须确定性**：任何检查不得调用模型、不得依赖时间或随机。同一 bundle 两次运行必须给出同一 `plan_id`。
2. **四态不许含糊**：`PASS / FAIL / INSUFFICIENT_EVIDENCE / NOT_APPLICABLE`。缺证据就是缺证据，不许猜成 PASS。
3. **证据完整性优先**：`META.INTEGRITY` 不通过时，其余结论一律降级为 `INSUFFICIENT_EVIDENCE`，不得对被改写的文件下判断。
4. **补偿必须幂等**：`op_id` 由 `动作+目标` 稳定派生；同一计划执行两次，第二次必须 `applied=0`。目标不存在时报 `MISSING_TARGET`，不许伪称成功。
5. **不改被评系统**：本组件只读 bundle、只改 state 副本，**绝不执行被评仓库的任何脚本**，也不修改 `fixtures/` 原始文件。

## 4. Stop / Ask 规则

| 情形 | 动作 |
| :--- | :--- |
| 同一测试连续失败 3 次 | **STOP**，先写清假设再改代码 |
| 需要放宽某条检查才能让 fixture 通过 | **STOP**，改 fixture 或改规格，不许改断言 |
| 规格与实现冲突 | **ASK**，回到 `design/specification.md` 裁决并记 ADR |
| 需要引入第三方依赖 | **ASK**，默认拒绝（零依赖是本项目的可复现前提） |
| 补偿会触碰真实外部系统 | **STOP**，本项目只允许操作本地 state 副本 |

## 5. 命令速查

| 命令 | 用途 |
| :--- | :--- |
| `python scripts/build_fixtures.py` | 重新生成 8 个 fixture（幂等，可反复跑） |
| `python -m unittest discover -s tests -v` | 全量行为测试（16 项） |
| `python scripts/run_evidence.py` | 生成 `evidence/<run_id>/`（报告 + 签署卡 + manifest） |
| `python -m afterguard.cli check --bundle <dir>` | 单次核验，退出码 0/1/2 |
| `python -m afterguard.cli plan --bundle <dir> --out <f>` | 生成补偿计划 |
| `python -m afterguard.cli apply ...` | 执行补偿（幂等） |
| `chcp 65001` | Windows 控制台中文乱码时先执行 |

## 6. 验收口诀

**没有 manifest 的不能叫证据；没有 op_id 的不能叫补偿；没有签署栏的不能叫结论。**
