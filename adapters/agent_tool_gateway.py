"""把对组 agent_tool_gateway 的 evidence 包转换成 afterguard 的 run bundle。

原则：
  1. **不改对方仓库、不改原始文件**，只做只读映射；
  2. 能靠 join 恢复的字段就恢复（request_id 可从 idempotency_records.response_json 取回）；
  3. 恢复不了的字段**明确记为缺失**，并让对应检查落到 INSUFFICIENT_EVIDENCE，不许猜。

用法：
    python adapters/agent_tool_gateway.py --source external/target-v0.1 \
        --out external/target-v0.1-bundle
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

GATEWAY_TOOLS = {"read_doc", "query_tickets", "create_ticket", "send_email"}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def map_events(lines: list[str]) -> tuple[list[dict], list[dict]]:
    events, problems = [], []
    for lineno, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError as exc:
            problems.append({"line": lineno, "error": str(exc)})
            continue
        event = dict(raw)
        event["ts"] = raw.get("timestamp") or raw.get("ts")
        event.setdefault("decision", "ALLOW" if raw.get("http_status") == 200 else "DENY")
        events.append(event)
    return events, problems


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    src = Path(args.source)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    source_manifest = load_json(src / "manifest.json")
    snapshot = load_json(src / "sqlite-snapshot.json")
    audit_bytes = (src / "audit.jsonl").read_bytes()

    # ---- 1. 先验对方的哈希，确认我们读的是他声称的那份 ----
    integrity = []
    for artifact in source_manifest.get("artifacts", []):
        target = src / artifact["file"]
        actual = sha256_bytes(target.read_bytes()) if target.exists() else None
        integrity.append(
            {
                "file": artifact["file"],
                "expected": artifact["sha256"],
                "actual": actual,
                "match": actual == artifact["sha256"],
            }
        )

    events, bad_lines = map_events(audit_bytes.decode("utf-8").splitlines())
    tables = snapshot.get("tables", {})

    # ---- 2. 用 idempotency_records 反推 request_id（审计流本身没有幂等键） ----
    idem = []
    idem_by_key: dict[tuple[str, str], dict] = {}
    for row in tables.get("idempotency_records", []):
        try:
            response = json.loads(row.get("response_json") or "{}")
        except json.JSONDecodeError:
            response = {}
        record = {
            "session_id": row.get("session_id"),
            "idempotency_key": row.get("idempotency_key"),
            "tool_name": row.get("tool_name"),
            "params_hash": row.get("params_hash"),
            "http_status": row.get("http_status"),
            "request_id": response.get("request_id"),
            "result": response.get("result", {}),
        }
        idem.append(record)
        idem_by_key[(str(record["session_id"]), str(record["idempotency_key"]))] = record

    # ---- 3. 工单：用 create_ticket 的 result.ticket_id 反查 request_id ----
    ticket_index = {
        str(r["result"].get("ticket_id")): r
        for r in idem
        if r["tool_name"] == "create_ticket" and isinstance(r.get("result"), dict)
    }
    tickets = []
    for row in tables.get("tickets", []):
        matched = ticket_index.get(str(row.get("ticket_id")))
        tickets.append(
            {
                "ticket_id": row.get("ticket_id"),
                "session_id": row.get("session_id"),
                "idempotency_key": matched["idempotency_key"] if matched else None,
                "request_id": matched["request_id"] if matched else None,
                "status": row.get("status"),
                "description": row.get("description"),
                "is_seeded": row.get("is_seeded"),
                "created_at": row.get("created_at"),
            }
        )

    # ---- 4. 审批：用 (session, key) 反查 request_id；decided_by 缺失 ----
    approvals = []
    for row in tables.get("approvals", []):
        key = (str(row.get("session_id")), str(row.get("idempotency_key")))
        matched = idem_by_key.get(key)
        approvals.append(
            {
                "approval_id": row.get("approval_id"),
                "session_id": row.get("session_id"),
                "idempotency_key": row.get("idempotency_key"),
                "request_id": matched["request_id"] if matched else None,
                "status": row.get("status"),
                "policy_version": row.get("policy_version"),
                "decision_policy_version": row.get("policy_version"),
                "decided_by": row.get("decided_by"),          # 源里没有 -> None
                "decision_auth": row.get("decision_auth"),    # 源里没有 -> None
                "reason": row.get("reason"),
                "decided_at": row.get("decided_at"),
            }
        )

    approval_by_id = {str(a["approval_id"]): a for a in approvals}
    outbox = []
    for row in tables.get("mock_outbox", []):
        approval = approval_by_id.get(str(row.get("approval_id")))
        outbox.append(
            {
                "outbox_id": row.get("outbox_id"),
                "approval_id": row.get("approval_id"),
                "request_id": approval["request_id"] if approval else None,
                "session_id": row.get("session_id"),
                "idempotency_key": approval["idempotency_key"] if approval else None,
                "status": "SENT",
                "to": row.get("recipient"),
                "sent_at": row.get("sent_at"),
            }
        )

    policy_versions = sorted({str(e.get("policy_version")) for e in events if e.get("policy_version")})
    baseline_policy = str(events[0].get("policy_version")) if events else "unknown"

    state = {
        "policy_version": baseline_policy,
        "policy_versions_observed": policy_versions,
        "revoked_tools": [],
        "sessions": tables.get("sessions", []),
        "tickets": tickets,
        "approvals": approvals,
        "outbox": outbox,
        "idempotency": idem,
        "compensations": [],
    }

    # ---- 5. 写 bundle，并用同样的字节算哈希 ----
    (out / "audit.jsonl").write_bytes(audit_bytes)
    state_bytes = (json.dumps(state, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    (out / "state.json").write_bytes(state_bytes)

    manifest = {
        "run_id": source_manifest.get("run_id", "unknown"),
        "git_commit": source_manifest.get("git_head_before_commit"),
        "policy_version": baseline_policy,
        "created_at": source_manifest.get("recorded_at_utc"),
        "target": "lingjj59/agent_tool_gateway",
        "adapter": "adapters/agent_tool_gateway.py",
        "files": {
            "audit.jsonl": sha256_bytes(audit_bytes),
            "state.json": sha256_bytes(state_bytes),
        },
        "waivers": [],
    }
    (out / "manifest.json").write_bytes(
        (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )

    # ---- 6. 适配报告：能映射什么、缺什么、导致哪些检查降级 ----
    report = {
        "source": str(src),
        "source_run_id": manifest["run_id"],
        "source_integrity": integrity,
        "source_integrity_ok": all(i["match"] for i in integrity),
        "counts": {
            "events": len(events),
            "bad_lines": len(bad_lines),
            "sessions": len(state["sessions"]),
            "tickets": len(tickets),
            "approvals": len(approvals),
            "outbox": len(outbox),
            "idempotency_records": len(idem),
        },
        "field_mapping": [
            {"source": "audit.timestamp", "bundle": "event.ts", "note": "字段改名"},
            {"source": "audit.details.arguments", "bundle": "event.details.arguments", "note": "原样保留"},
            {"source": "idempotency_records.response_json.request_id", "bundle": "tickets/approvals.request_id",
             "note": "审计流无幂等键，只能经幂等表反查"},
            {"source": "create_ticket.result.ticket_id", "bundle": "tickets.request_id", "note": "工单表无 request_id"},
            {"source": "approvals.idempotency_key", "bundle": "approvals.request_id", "note": "审批表无 request_id"},
            {"source": "mock_outbox.approval_id", "bundle": "outbox.request_id", "note": "发件箱无 request_id"},
        ],
        "data_gaps": [
            {
                "gap": "审计事件缺 idempotency_key / params_hash",
                "impact": "INV-02.b 无法仅凭审计流判定，需依赖幂等表 join",
                "checks_affected": ["INV-02.b"],
                "severity": "high",
            },
            {
                "gap": "审批表缺 decided_by / decision_auth",
                "impact": "无法判定审批是否由宿主凭据发起，INV-03.c 只能判证据不足",
                "checks_affected": ["INV-03.c"],
                "severity": "high",
            },
            {
                "gap": "tickets / mock_outbox 缺 request_id",
                "impact": "副作用与请求的因果链需经幂等表两跳 join，缺失时无法关联",
                "checks_affected": ["INV-01.a", "INV-02.b"],
                "severity": "medium",
            },
        ],
        "bad_lines": bad_lines,
    }
    (out / "adaptation-report.json").write_bytes(
        (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )

    print(json.dumps({"bundle": str(out), **report["counts"],
                      "integrity_ok": report["source_integrity_ok"]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
