"""补偿计划与执行：把"发现了问题"变成"留下了修复证据"。

两个硬要求：
1. **幂等**：同一个 op_id 执行两次，第二次必须一行都不改（恰好一次补偿）。
2. **可解释**：每条补偿都写清它由哪条不变量、哪个反例触发。

v0.2 起支持 C-02：**崩溃后重放**。执行分两阶段——
先把每条补偿以 `PENDING` 预写进账本，再逐条改状态；中途"崩溃"时账本里已有 PENDING 记录，
重放会接着做完，不会双撤、也不会漏撤。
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


def _apply_one(new_state: dict[str, Any], entry: dict[str, Any], oid: str) -> tuple[str, Any]:
    """返回 (status, target)。already=True 表示目标此前已被同一 op 改过。"""
    if entry["action"] == "RETRACT_TICKET":
        target = _find(new_state.get("tickets", []), "ticket_id", entry["target_id"])
        if target is None:
            return "MISSING_TARGET", None
        if target.get("retracted_by") == oid:
            return "APPLIED", target
        target["status"] = "RETRACTED"
        target["retracted_by"] = oid
        target["retracted_reason"] = entry.get("reason", "")
        return "APPLIED", target
    if entry["action"] == "VOID_EMAIL":
        target = _find(new_state.get("outbox", []), "outbox_id", entry["target_id"])
        if target is None:
            return "MISSING_TARGET", None
        if target.get("voided_by") == oid:
            return "APPLIED", target
        target["status"] = "VOIDED"
        target["voided_by"] = oid
        target["voided_reason"] = entry.get("reason", "")
        return "APPLIED", target
    return "UNSUPPORTED_ACTION", None


def apply_plan(
    state: dict[str, Any],
    plan: dict[str, Any],
    *,
    now: str,
    crash_after: int | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    """在 state 副本上执行补偿；返回 (新 state, 本次新增账本条目, 摘要)。

    crash_after=N：模拟"执行完 N 条后进程被杀"，只影响测试与演练，不改变正常语义。
    """
    new_state = {k: (list(v) if isinstance(v, list) else v) for k, v in state.items()}
    for key in ("tickets", "outbox", "approvals"):
        if isinstance(new_state.get(key), list):
            new_state[key] = [dict(rec) for rec in new_state[key]]

    ledger: list[dict[str, Any]] = list(new_state.get("compensations", []) or [])
    by_op: dict[str, dict[str, Any]] = {str(e.get("op_id")): e for e in ledger}
    entries = plan.get("entries", [])
    appended: list[dict[str, Any]] = []
    crashed = False

    # 阶段 1：预写 PENDING —— 崩溃时这些记录就是"待补完"的凭据。
    for entry in entries:
        oid = str(entry["op_id"])
        if oid in by_op:
            continue
        record: dict[str, Any] = {
            "op_id": oid,
            "action": entry["action"],
            "target_id": entry["target_id"],
            "reason": entry.get("reason", ""),
            "derived_from": entry.get("derived_from"),
            "created_at": now,
            "applied_at": None,
            "status": "PENDING",
        }
        ledger.append(record)
        by_op[oid] = record
        appended.append(record)

    # 阶段 2：逐条执行；已 APPLIED / MISSING_TARGET 的跳过；PENDING 的接着做。
    applied = skipped = unresolved = 0
    if crash_after == 0:
        crashed = True
    for entry in entries:
        if crashed:
            break
        oid = str(entry["op_id"])
        record = by_op[oid]
        if record.get("status") in {"APPLIED", "MISSING_TARGET", "UNSUPPORTED_ACTION"}:
            skipped += 1
            continue
        status, _ = _apply_one(new_state, entry, oid)
        record["status"] = status
        record["applied_at"] = now
        if status == "APPLIED":
            applied += 1
        else:
            unresolved += 1
        if crash_after is not None and (applied + unresolved) >= crash_after:
            crashed = True

    new_state["compensations"] = ledger
    summary = {
        "applied": applied,
        "skipped_already_applied": skipped,
        "unresolved": unresolved,
        "ledger_entries_total": len(ledger),
        "simulated_crash": crashed,
    }
    return new_state, appended, summary
