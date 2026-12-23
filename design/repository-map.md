# 仓库地图（repository-map）

> 给第一次打开仓库的人（和 Agent）：**3 分钟知道东西在哪、谁是权威、先看什么。**

## 先看这 5 个（10 分钟）

| 顺序 | 文件 | 看什么 |
| :--- | :--- | :--- |
| 1 | `README.md` | 一句话定位 + 为什么做这个方向 + 快速开始 |
| 2 | `brief/project-brief.md` | 问题、范围、三条不变量、开题门自检、人机责任 |
| 3 | `design/specification.md` | 8 条 `GW-AG-*` MUST + 6 个 GWT 场景 |
| 4 | `review/adr-001-pre-vs-post.md` | 为什么控制点放在执行后（取舍及代价） |
| 5 | `review/defense-brief.md` | 汇报提纲与预判问答 |

## 目录与权威边界

| 目录 | 作用 | 权威级别 |
| :--- | :--- | :--- |
| `afterguard/` | 实现：bundle 载入、11 条判定、补偿、CLI | 代码权威 |
| `design/` | 规格、验收矩阵、计划、状态模型 | **设计权威**（与实现冲突时改实现） |
| `brief/` | 需求与开题材料 | 需求权威 |
| `review/` | ADR、复核卡、自审、校准、签署 | 决策与复核记录 |
| `release/` | 交接、恢复、已知限制 | 交付与风险声明 |
| `fixtures/` | 8 个运行包（1 干净 + 6 反例 + 1 篡改） | 测试输入（生成脚本：`scripts/build_fixtures.py`） |
| `eval/calibration/` | K1–K6 校准用例 | 评价器校准输入 |
| `tests/` | 25 项行为测试 | 可执行约束 |
| `evidence/` | 每次运行的报告/卡片/manifest | **只存运行事实**，禁止手写结论 |
| `scripts/` | 生成 fixture、证据、校准、演练 | 可重跑 |
| `adapters/` | 把对组 `agent_tool_gateway` 的 evidence 转成 bundle | 只读适配 |
| `policies/` | 与对组共享的契约参数 | 契约 |

## 两条阅读路线

- **只看结论**：`README.md` → `review/defense-brief.md` → `review/v0.1-realdata-check.md`
- **要复核**：`brief/` → `design/` → `afterguard/` → `tests/` → `evidence/`

## 常见问题：这个仓库不做什么

- 不实现网关本体（对组的 `agent_tool_gateway` 负责）；
- 不调用模型、不做语义判定；
- 不操作真实外部系统，只改本地 state 副本。
