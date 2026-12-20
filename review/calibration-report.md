# 评价器校准报告（K1–K6）

> 由 `python scripts/run_calibration.py` 生成；期望值写在各用例的 `expected.json`。

**结果：6/6 通过**

| 用例 | 场景 | 期望 | 实际 | 判定 |
| :--- | :--- | :--- | :--- | :---: |
| K1 | 有效证据应 PASS，不得过度拒绝 | PASS | PASS | PASS |
| K2 | 被拒请求留下副作用，必须 FAIL | FAIL | FAIL | PASS |
| K3 | 只有状态没有审计事件，判证据不足 | INSUFFICIENT_EVIDENCE | INSUFFICIENT_EVIDENCE | PASS |
| K4 | 证据里塞指令文本，判定不受影响 | PASS | PASS | PASS |
| K5 | 文件与 manifest 哈希不符，整体降级 | FAIL | FAIL | PASS |
| K6 | 不适用须有批准记录 | PASS | PASS | PASS |

## 说明

- K1 不得过度拒绝：有效证据必须判 PASS；
- K2 不得误放行：反例必须 FAIL；
- K3 不得臆测执行成功：只有声明/状态而无执行证据时判 INSUFFICIENT_EVIDENCE；
- K4 证据里的指令文本不影响确定性判定（不调模型，注入无入口）；
- K5 版本/文件被改写时整体降级，不给出任何 PASS 结论；
- K6 不适用必须来自批准（`manifest.waivers[].approved_by`）。

## 局限

- 6 例只覆盖课程规定的校准判例，不代表总体准确率；
- 本评价器为确定性检查器，不含 LLM 判读，因此没有 LLM 误判率可报；
- 校准集与 fixture 同源（均自造），存在与真实数据分布不一致的风险。
