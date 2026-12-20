# 交接与恢复说明（O6）

目标：另一个人拿到本仓库，能在干净环境把结论跑出来，并知道怎么复位。

## 环境

- Python 3.11+（实测 3.13.15），**零第三方依赖**（不需要 pip install）；
- Windows / macOS / Linux 均可；Windows 控制台先 `chcp 65001` 防中文乱码。

## 五分钟验证（按顺序）

```bash
cd agent-gateway-afterguard

# 1. 重建 8 个 fixture（确定性，可反复跑）
python scripts/build_fixtures.py

# 2. 全量行为测试（25 项）
python -m unittest discover -s tests -v

# 2b. 评价器校准（K1–K6，期望 6/6）
python scripts/run_calibration.py

# 2c. 干净环境交接演练（重建 fixture → 测试 → 核验 → 崩溃恢复）
python scripts/run_drill.py

# 3. 干净 bundle → 应为 PASS，退出码 0
python -m afterguard.cli check --bundle fixtures/good

# 4. 反例 bundle → 应只有 INV-01.a FAIL，退出码 1
python -m afterguard.cli check --bundle fixtures/bad-inv01-side-effect

# 5. 补偿：执行两次，第二次必须 applied=0
python -m afterguard.cli plan  --bundle fixtures/bad-inv01-side-effect --out /tmp/plan.json
python -m afterguard.cli apply --bundle fixtures/bad-inv01-side-effect --plan /tmp/plan.json \
    --state-out /tmp/s1.json --ledger-out /tmp/l1.jsonl
python -m afterguard.cli apply --bundle fixtures/bad-inv01-side-effect --plan /tmp/plan.json \
    --state /tmp/s1.json --state-out /tmp/s2.json --ledger-out /tmp/l2.jsonl

# 6. 生成签署卡
python -m afterguard.cli card --report /tmp/plan.json --out /tmp/card.md

# 7. 重新生成证据包（可选）
python scripts/run_evidence.py
```

## 怎么看结论

- 退出码：`0=PASS`、`1=FAIL`、`2=INSUFFICIENT_EVIDENCE`，可直接挂 CI；
- 报告字段：`overall` / `counts` / `checks[]`（每条四态 + observed/expected/evidence/scope）；
- 每条结论可沿 `check_id → evidence → bundle → manifest` 追到原始文件；
- `*.card.md` 是给人看的版本，末尾有签署栏与"我没有验证什么"。

## 复位 / 恢复

| 场景 | 做法 |
| :--- | :--- |
| fixture 被改坏 | `python scripts/build_fixtures.py` 全量重建 |
| 补偿做多了 | 丢弃 `state.compensated.json`，从 `fixtures/*/state.json` 重来 |
| 证据被污染 | 删除 `evidence/<run_id>/`，重跑 `scripts/run_evidence.py` |
| 想复核对组数据 | `python scripts/fetch_external.py` 现取，再跑 `adapters/agent_tool_gateway.py` |

> 补偿只改 state 副本，**原始 fixture 永不修改**；因此任何一次实验都可以从 fixture 原样重放。

## 已知限制

见 `release/known-limitations.md`——那里写的是"这套方法不能证明什么"，不是"系统很完美"。
