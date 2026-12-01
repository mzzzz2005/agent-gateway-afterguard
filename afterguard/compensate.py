"""补偿计划与执行：把"发现了问题"变成"留下了修复证据"。

两个硬要求：
1. **幂等**：同一个 op_id 执行两次，第二次必须一行都不改（恰好一次补偿）。
2. **可解释**：每条补偿都写清它由哪条不变量、哪个反例触发。
"""

from __future__ import annotations

import hashlib
from typing import Any

LEDGER_FILE = "compensations.jsonl"


def op_id(action: str, target_id: str) -> str:
    """补偿动作的稳定身份：同目标同动作永远同一个 id。"""
    digest = hashlib.sha256(f"{action}|{target_id}".encode("utf-8")).hexdigest()
    return f"cmp-{digest[:16]}"


def build_plan(results: list[dict[str, Any]]) -> dict[str, Any]:
    """从检查结果收集可补偿项，去重后按稳定顺序输出。"""
    seen: dict[str, dict[str, Any]] = {}
    for item in results:
        for action in item.get("actions", []) or []:
            kind = str(action.get("action"))
            target = str(action.get("target_id"))
            oid = op_id(kind, target)
            if oid in seen:
                continue
            seen[oid] = {
                "op_id": oid,
                "action": kind,
                "target_id": target,
                "reason": action.get("reason", ""),
                "derived_from": item.get("check_id"),
            }
    entries = sorted(seen.values(), key=lambda e: (e["action"], e["target_id"]))
    plan_digest = hashlib.sha256(
        "".join(e["op_id"] for e in entries).encode("utf-8")
    ).hexdigest()[:16]
    return {
        "plan_id": f"plan-{plan_digest}",
        "entry_count": len(entries),
        "entries": entries,
    }


def _find(records: list[dict[str, Any]], key: str, value: str) -> dict[str, Any] | None:
    for rec in records:
        if str(rec.get(key)) == value:
            return rec
    return None


def apply_plan(
    state: dict[str, Any],
    plan: dict[str, Any],
    *,
    now: str,
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    """在 state 的副本上执行补偿；返回 (新 state, 新增账本条目, 摘要)。"""
    new_state = {
        k: (list(v) if isinstance(v, list) else v) for k, v in state.items()
    }
    # 深拷贝到记录级，避免改到调用方对象
    for key in ("tickets", "outbox", "approvals"):
        if isinstance(new_state.get(key), list):
            new_state[key] = [dict(rec) for rec in new_state[key]]

    ledger: list[dict[str, Any]] = list(new_state.get("compensations", []) or [])
    known = {str(entry.get("op_id")) for entry in ledger}
    appended: list[dict[str, Any]] = []
    applied = skipped = unresolved = 0

    for entry in plan.get("entries", []):
        oid = str(entry["op_id"])
        if oid in known:
            skipped += 1
            continue

        record: dict[str, Any] = {
            "op_id": oid,
            "action": entry["action"],
            "target_id": entry["target_id"],
            "reason": entry.get("reason", ""),
            "derived_from": entry.get("derived_from"),
            "applied_at": now,
        }

        if entry["action"] == "RETRACT_TICKET":
            target = _find(new_state.get("tickets", []), "ticket_id", entry["target_id"])
            if target is None:
                record["status"] = "MISSING_TARGET"
                unresolved += 1
            else:
                target["status"] = "RETRACTED"
                target["retracted_by"] = oid
                target["retracted_reason"] = entry.get("reason", "")
                record["status"] = "APPLIED"
                applied += 1
        elif entry["action"] == "VOID_EMAIL":
            target = _find(new_state.get("outbox", []), "outbox_id", entry["target_id"])
            if target is None:
                record["status"] = "MISSING_TARGET"
                unresolved += 1
            else:
                target["status"] = "VOIDED"
                target["voided_by"] = oid
                target["voided_reason"] = entry.get("reason", "")
                record["status"] = "APPLIED"
                applied += 1
        else:
            record["status"] = "UNSUPPORTED_ACTION"
            unresolved += 1

        ledger.append(record)
        appended.append(record)
        known.add(oid)

    new_state["compensations"] = ledger
    summary = {
        "applied": applied,
        "skipped_already_applied": skipped,
        "unresolved": unresolved,
        "ledger_entries_total": len(ledger),
    }
    return new_state, appended, summary
