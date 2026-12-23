# 现场演示脚本（给老师当面检查用）

> 全程在 `agent-gateway-afterguard` 目录下运行；Windows 先 `chcp 65001`。
> 每条命令都已在本机验证过，预期输出写在注释里。

## 0. 环境确认（10 秒）

```powershell
python --version
# 预期：Python 3.11+（本机实测 3.13.15）；零第三方依赖，无需 pip install
```

## 1. 两分钟版（只跑这三条）

```powershell
python -m unittest discover -s tests
# 预期：Ran 25 tests ... OK

python -m afterguard.cli check --bundle fixtures/good
# 预期：[PASS] run=ag-good-20261201 checks=11（11 条全 PASS，退出码 0）

python -m afterguard.cli check --bundle fixtures/bad-inv01-side-effect
# 预期：[FAIL]，只有 INV-01.a FAIL，其余 10 条仍 PASS（定点命中，不扩散）
```

## 2. 五分钟版（加补偿与崩溃恢复）

```powershell
python scripts/selfprobe.py
# 预期：probe_a INV-01.a=PASS（补偿后复检通过）
#       probe_b INV-01.b=FAIL（状态快照里的 Canary 被检出）

python scripts/run_calibration.py
# 预期：结果 6/6 通过（K1–K6）

python scripts/run_drill.py
# 预期：tests 25/25 ok；good=PASS；bad=FAIL；
#       crash 第一次 applied=0 且账本 1 条 PENDING → 重放 applied=1，T-0003=RETRACTED
```

## 3. 现场想看的单条命令（按需）

```powershell
# 看某条判定的细节（含 observed / expected / evidence）
python -m afterguard.cli check --bundle fixtures/bad-inv01-side-effect --json

# 生成补偿计划 → 执行两次（第二次 applied=0）
python -m afterguard.cli plan  --bundle fixtures/bad-inv02-dup --out plan.json
python -m afterguard.cli apply --bundle fixtures/bad-inv02-dup --plan plan.json `
    --state-out s1.json --ledger-out l1.jsonl
python -m afterguard.cli apply --bundle fixtures/bad-inv02-dup --plan plan.json `
    --state s1.json --state-out s2.json --ledger-out l2.jsonl

# 模拟崩溃：--crash-after 0 → 退出码 9，账本留 PENDING
python -m afterguard.cli apply --bundle fixtures/bad-inv02-dup --plan plan.json `
    --state-out crash.json --ledger-out l3.jsonl --crash-after 0

# 生成人工签署卡
python -m afterguard.cli card --report plan.json --out card.md
```

## 4. 用对组真实数据（需要网络；没网就跳过）

```powershell
python scripts/fetch_external.py
# 预期：拉取对组 evidence/v0.1 的 3 份产物（+ pytest 输出）

python adapters/agent_tool_gateway.py --source external/target-v0.1 --out external/target-v0.1-bundle
python -m afterguard.cli check --bundle external/target-v0.1-bundle
# 预期：10 条 PASS + INV-03.c INSUFFICIENT_EVIDENCE
#   （审批表缺 decided_by / decision_auth，无法判断是谁批的）
```

## 5. 兜底（如果现场环境异常）

- 所有运行结果已归档在 `evidence/`，每份带 `manifest.json` 与 SHA-256，可直接打开 `report.json` / `card.md`；
- 报告字段：`overall`、`counts`、`checks[]`（四态 + observed/expected/evidence/scope）。

## 6. 讲的时候记住四组数字

- **11** 条检查、**4** 种结论（PASS / FAIL / INSUFFICIENT_EVIDENCE / NOT_APPLICABLE）
- **8** 个 fixture（1 干净 + 6 反例 + 1 篡改）
- **25** 项测试、K1–K6 校准 **6/6**
- 对组 v0.1 真实数据：**10 PASS + 1 证据不足**
