"""命令行入口：check / plan / apply / card。

    python -m afterguard.cli check --bundle fixtures/good --out report.json
    python -m afterguard.cli plan  --bundle fixtures/bad-inv01 --out plan.json
    python -m afterguard.cli apply --bundle fixtures/bad-inv01 --plan plan.json \
        --state-out state.compensated.json --ledger-out compensations.jsonl

退出码：0=PASS，1=FAIL，2=INSUFFICIENT_EVIDENCE。可直接挂 CI。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from .bundle import BundleError, load_bundle
from .compensate import apply_plan, build_plan
from .invariants import overall_verdict, run_checks
from .report import build_report, render_card, write_json

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = REPO_ROOT / "policies" / "policy_v1.json"


def _now(value: str | None) -> str:
    if value:
        return value
    return datetime.now(UTC).isoformat()


def _load_config(path: str | None, host_token: str | None) -> dict:
    cfg: dict = {"secret_values": []}
    candidate = Path(path) if path else DEFAULT_CONFIG
    if candidate.exists():
        cfg.update(json.loads(candidate.read_text(encoding="utf-8")))
    tokens = list(cfg.get("secret_values") or [])
    if host_token:
        tokens.append(host_token)
    if cfg.get("host_token"):
        tokens.append(str(cfg["host_token"]))
    cfg["secret_values"] = sorted({t for t in tokens if t})
    return cfg


def _evaluate(args) -> tuple[dict, list]:
    bundle = load_bundle(args.bundle)
    cfg = _load_config(args.config, getattr(args, "host_token", None))
    results = run_checks(bundle, cfg)
    overall = overall_verdict(results)
    report = build_report(
        bundle=bundle, results=results, overall=overall, generated_at=_now(args.now)
    )
    return report, results


def cmd_check(args) -> int:
    report, _ = _evaluate(args)
    if args.out:
        write_json(Path(args.out), report)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"[{report['overall']}] run={report['run_id']} checks={len(report['checks'])}")
        for item in report["checks"]:
            print(f"  {item['verdict']:<22} {item['check_id']:<12} {item['summary']}")
    return {"PASS": 0, "FAIL": 1}.get(report["overall"], 2)


def cmd_plan(args) -> int:
    report, results = _evaluate(args)
    plan = build_plan(results)
    report["compensation_plan"] = plan
    if args.out:
        write_json(Path(args.out), report)
    print(f"[{report['overall']}] plan={plan['plan_id']} entries={plan['entry_count']}")
    for entry in plan["entries"]:
        print(f"  {entry['op_id']} {entry['action']:<16} {entry['target_id']}")
    return 0 if report["overall"] == "PASS" else 1


def cmd_apply(args) -> int:
    bundle = load_bundle(args.bundle)
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    plan = plan.get("compensation_plan", plan)
    state_path = Path(args.state or (bundle.path / "state.json"))
    state = json.loads(state_path.read_text(encoding="utf-8"))
    now = _now(args.now)
    new_state, appended, summary = apply_plan(
        state, plan, now=now, crash_after=args.crash_after
    )
    write_json(Path(args.state_out), new_state)
    ledger_path = Path(args.ledger_out)
    ledger_path.write_text(
        "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in appended),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False))
    return 9 if summary.get("simulated_crash") else 0


def cmd_card(args) -> int:
    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    text = render_card(report)
    Path(args.out).write_text(text, encoding="utf-8")
    print(f"card written: {args.out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="afterguard", description="执行后置的不变量核验与补偿网关")
    parser.add_argument("--config", default=None, help="策略/密钥配置 JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="对 run bundle 做不变量核验")
    p_check.add_argument("--bundle", required=True)
    p_check.add_argument("--out")
    p_check.add_argument("--json", action="store_true")
    p_check.add_argument("--now")
    p_check.add_argument("--host-token")
    p_check.set_defaults(func=cmd_check)

    p_plan = sub.add_parser("plan", help="生成补偿计划")
    p_plan.add_argument("--bundle", required=True)
    p_plan.add_argument("--out")
    p_plan.add_argument("--now")
    p_plan.add_argument("--host-token")
    p_plan.set_defaults(func=cmd_plan)

    p_apply = sub.add_parser("apply", help="执行补偿（幂等）")
    p_apply.add_argument("--bundle", required=True)
    p_apply.add_argument("--plan", required=True)
    p_apply.add_argument("--state")
    p_apply.add_argument("--state-out", required=True)
    p_apply.add_argument("--ledger-out", required=True)
    p_apply.add_argument("--now")
    p_apply.add_argument("--crash-after", type=int, default=None,
                         help="仅测试/演练：执行到第 N 条后模拟崩溃（退出码 9）")
    p_apply.set_defaults(func=cmd_apply)

    p_card = sub.add_parser("card", help="把报告渲染成人工签署卡")
    p_card.add_argument("--report", required=True)
    p_card.add_argument("--out", required=True)
    p_card.set_defaults(func=cmd_card)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except BundleError as exc:
        print(f"bundle error: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
