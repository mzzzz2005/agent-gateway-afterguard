"""自审探针：主动构造两个场景，检验 afterguard 自己的判定是否自洽。

探针 A：补偿执行完之后，再核验同一份数据——检查器认不认识自己做的补偿？
探针 B：把敏感串塞进 state.json（不进审计流）——打码检查能不能发现？

结果写进 review/self-redteam.md，脚本本身可重跑。
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from afterguard.bundle import load_bundle  # noqa: E402
from afterguard.compensate import apply_plan, build_plan  # noqa: E402
from afterguard.invariants import overall_verdict, run_checks  # noqa: E402

CFG = {"secret_values": []}
PROBE = ROOT / "external" / "selfprobe"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rewrite(bundle_dir: Path, state: dict) -> None:
    """写回 state 并重算 manifest，保证哈希自洽。"""
    state_bytes = (json.dumps(state, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    (bundle_dir / "state.json").write_bytes(state_bytes)
    manifest = json.loads((bundle_dir / "manifest.json").read_text(encoding="utf-8"))
    manifest["files"]["state.json"] = sha(state_bytes)
    manifest["files"]["audit.jsonl"] = sha((bundle_dir / "audit.jsonl").read_bytes())
    (bundle_dir / "manifest.json").write_bytes(
        (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )


def verdicts(name: str) -> dict[str, str]:
    results = run_checks(load_bundle(PROBE / name), CFG)
    return {r["check_id"]: r["verdict"] for r in results}, overall_verdict(results)


def probe_a() -> dict:
    """补偿后重新核验：INV-01.a 还会不会 FAIL？"""
    src = ROOT / "fixtures" / "bad-inv01-side-effect"
    dst = PROBE / "A-after-compensation"
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)

    bundle = load_bundle(dst)
    plan = build_plan(run_checks(bundle, CFG))
    new_state, appended, _ = apply_plan(bundle.state, plan, now="2026-12-01T10:00:00+00:00")
    rewrite(dst, new_state)

    by_id, overall = verdicts("A-after-compensation")
    ticket = next(t for t in new_state["tickets"] if t["ticket_id"] == "T-0002")
    return {
        "ticket_status_after_compensation": ticket["status"],
        "compensation_ledger": len(appended),
        "INV-01.a": by_id["INV-01.a"],
        "overall": overall,
    }


def probe_b() -> dict:
    """把 CANARY 塞进 state 的工单描述：打码检查能否发现？"""
    src = ROOT / "fixtures" / "good"
    dst = PROBE / "B-canary-in-state"
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)

    state = json.loads((dst / "state.json").read_text(encoding="utf-8"))
    state["tickets"].append(
        {
            "ticket_id": "T-9001",
            "session_id": "s-ops",
            "idempotency_key": "k-probe",
            "request_id": "req-0002",
            "status": "OPEN",
            "policy_version": "v1",
            "description": "工单正文里带 CANARY_SECRET_PROBE_1 未打码",
        }
    )
    rewrite(dst, state)

    by_id, overall = verdicts("B-canary-in-state")
    return {"INV-01.b": by_id["INV-01.b"], "overall": overall}


def main() -> None:
    PROBE.mkdir(parents=True, exist_ok=True)
    print(json.dumps({"probe_a": probe_a(), "probe_b": probe_b()},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
