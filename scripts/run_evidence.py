"""生成一次完整证据包：对 8 个 bundle 跑核验，对 2 个反例跑两轮补偿。

产物：
    evidence/<run_id>/<bundle>/report.json|card.md
    evidence/<run_id>/compensation/{plan,state.compensated,compensations.run1,run2}.json(l)
    evidence/<run_id>/summary.json
    evidence/<run_id>/manifest.json   # 对所有产物再算一遍 SHA-256
"""

from __future__ import annotations

import hashlib
import json
import platform
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from afterguard.bundle import load_bundle  # noqa: E402
from afterguard.compensate import apply_plan, build_plan  # noqa: E402
from afterguard.invariants import overall_verdict, run_checks  # noqa: E402
from afterguard.report import build_report, render_card  # noqa: E402

CFG = json.loads((ROOT / "policies" / "policy_v1.json").read_text(encoding="utf-8"))
CFG["secret_values"] = list(CFG.get("secret_values") or [])

BUNDLES = [
    "good",
    "bad-inv01-side-effect",
    "bad-inv01-canary",
    "bad-inv02-dup",
    "bad-inv02-budget",
    "bad-inv03-no-approval",
    "bad-inv03-revoked",
    "tampered",
]
COMPENSATE = ["bad-inv01-side-effect", "bad-inv02-dup"]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    path.write_bytes(text.encode("utf-8"))


def main() -> None:
    now = datetime.now(UTC)
    run_id = "evidence-" + now.strftime("%Y%m%dT%H%M%SZ")
    out = ROOT / "evidence" / run_id
    out.mkdir(parents=True, exist_ok=True)

    summary: dict = {"run_id": run_id, "generated_at": now.isoformat(), "bundles": []}

    for name in BUNDLES:
        bundle = load_bundle(ROOT / "fixtures" / name)
        results = run_checks(bundle, CFG)
        overall = overall_verdict(results)
        plan = build_plan(results)
        report = build_report(
            bundle=bundle, results=results, overall=overall,
            generated_at=now.isoformat(), plan=plan,
        )
        dump(out / name / "report.json", report)
        card = render_card(report)
        (out / name).mkdir(parents=True, exist_ok=True)
        (out / name / "card.md").write_bytes(card.encode("utf-8"))
        summary["bundles"].append(
            {
                "bundle": name,
                "overall": overall,
                "counts": report["counts"],
                "plan_entries": plan["entry_count"],
                "fails": [c["check_id"] for c in results if c["verdict"] == "FAIL"],
            }
        )

    comp: dict = {}
    for name in COMPENSATE:
        bundle = load_bundle(ROOT / "fixtures" / name)
        plan = build_plan(run_checks(bundle, CFG))
        dump(out / "compensation" / f"{name}.plan.json", plan)
        state1, appended1, summary1 = apply_plan(bundle.state, plan, now=now.isoformat())
        state2, appended2, summary2 = apply_plan(state1, plan, now=now.isoformat())
        dump(out / "compensation" / f"{name}.state.compensated.json", state1)
        dump(out / "compensation" / f"{name}.state.second-run.json", state2)
        dump(out / "compensation" / f"{name}.ledger.run1.json", appended1)
        dump(out / "compensation" / f"{name}.ledger.run2.json", appended2)
        comp[name] = {"first_run": summary1, "second_run": summary2}
    summary["compensation"] = comp

    dump(out / "summary.json", summary)

    files = sorted(p for p in out.rglob("*") if p.is_file() and p.name != "manifest.json")
    manifest = {
        "run_id": run_id,
        "generated_at": now.isoformat(),
        "python": platform.python_version(),
        "git_commit": "N/A-no-git-in-env",
        "files": {str(p.relative_to(out)).replace("\\", "/"): sha256_file(p) for p in files},
    }
    dump(out / "manifest.json", manifest)

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\nevidence dir: {out}")


if __name__ == "__main__":
    main()
