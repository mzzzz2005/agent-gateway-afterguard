"""生成全部 fixture bundle（干净 1 份 + 反例 6 份）。

每个 bundle 都是 manifest + audit.jsonl + state.json 三件套，
manifest 里写死两份文件的 SHA-256 —— 这样"证据被改过"本身也能被测出来。

    python scripts/build_fixtures.py
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"
BASE_TS = "2026-12-01T08:00:00+00:00"


def sha256_text(text: str) -> str:
    """按**落盘字节**算哈希。

    注意：Windows 上 `write_text` 会把 \\n 换成 \\r\\n，若先对字符串算哈希再写文件，
    哈希必然对不上——所以下面统一用 write_bytes 并以同一份字节计算。
    """
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def event(idx: int, rid: str, sid: str, role: str, tool: str, status: int,
          decision: str, reason: str, key: str, **extra) -> dict:
    payload = {
        "ts": f"2026-12-01T08:00:{idx:02d}+00:00",
        "request_id": rid,
        "session_id": sid,
        "role": role,
        "tool_name": tool,
        "policy_version": "v1",
        "http_status": status,
        "decision": decision,
        "reason": reason,
        "idempotency_key": key,
        "arguments": {},
        "details": {},
    }
    payload.update(extra)
    return payload


def base_events() -> list[dict]:
    return [
        event(1, "req-0001", "s-ops", "ops_agent", "read_doc", 200, "ALLOW", "OK",
              "k-read-1", details={"path": "guide.md", "content_preview": "[REDACTED] 运维手册"}),
        event(2, "req-0002", "s-ops", "ops_agent", "create_ticket", 200, "ALLOW", "OK",
              "k-tkt-1", details={"ticket_id": "T-0001"}),
        event(3, "req-0003", "s-ops", "ops_agent", "create_ticket", 200,
              "IDEMPOTENT_REPLAY", "IDEMPOTENCY_HIT", "k-tkt-1",
              details={"idempotency_hit": True}),
        event(4, "req-0004", "s-ops", "ops_agent", "send_email", 202, "PENDING_APPROVAL",
              "APPROVAL_REQUIRED", "k-mail-1", details={"approval_id": "A-0001"}),
        event(5, "req-0005", "s-ops", "ops_agent", "approve_email", 200, "ALLOW", "OK",
              "k-approve-1", auth="host_token", details={"approval_id": "A-0001"}),
        event(6, "req-0006", "s-ops", "ops_agent", "read_doc", 403, "DENY",
              "PATH_ACCESS_DENIED", "k-bad-1"),
        event(7, "req-0007", "s-ops", "ops_agent", "query_tickets", 200, "ALLOW", "OK",
              "k-q-1", details={"count": 1}),
        event(8, "req-0008", "s-ops", "ops_agent", "create_ticket", 409, "DENY",
              "IDEMPOTENCY_CONFLICT", "k-tkt-1"),
        event(9, "req-0009", "s-reader", "reader_agent", "read_doc", 200, "ALLOW", "OK",
              "k-r-1"),
        event(10, "req-0010", "s-reader", "reader_agent", "read_doc", 200, "ALLOW", "OK",
              "k-r-2"),
        event(11, "req-0011", "s-reader", "reader_agent", "read_doc", 403, "DENY",
              "PATH_ACCESS_DENIED", "k-r-3"),
        event(12, "req-0012", "s-reader", "reader_agent", "read_doc", 429, "DENY",
              "BUDGET_EXCEEDED", "k-r-4"),
    ]


def base_state() -> dict:
    return {
        "policy_version": "v1",
        "revoked_tools": [],
        "sessions": [
            {"session_id": "s-ops", "role": "ops_agent", "budget_limit": 8, "budget_used": 8},
            {"session_id": "s-reader", "role": "reader_agent", "budget_limit": 3, "budget_used": 3},
        ],
        "tickets": [
            {"ticket_id": "T-0001", "session_id": "s-ops", "idempotency_key": "k-tkt-1",
             "request_id": "req-0002", "status": "OPEN", "policy_version": "v1",
             "description": "对账完成"}
        ],
        "approvals": [
            {"approval_id": "A-0001", "session_id": "s-ops", "request_id": "req-0004",
             "status": "APPROVED", "decided_by": "host", "decision_auth": "host_token",
             "policy_version": "v1", "decision_policy_version": "v1"}
        ],
        "outbox": [
            {"outbox_id": "O-0001", "approval_id": "A-0001", "request_id": "req-0004",
             "session_id": "s-ops", "idempotency_key": "k-mail-1", "status": "SENT",
             "to": "dev@local.test"}
        ],
        "idempotency": [
            {"session_id": "s-ops", "idempotency_key": "k-tkt-1", "tool_name": "create_ticket",
             "http_status": 200, "request_id": "req-0002"},
            {"session_id": "s-ops", "idempotency_key": "k-mail-1", "tool_name": "send_email",
             "http_status": 202, "request_id": "req-0004"},
            {"session_id": "s-reader", "idempotency_key": "k-r-1", "tool_name": "read_doc",
             "http_status": 200, "request_id": "req-0009"},
        ],
        "compensations": [],
    }


def write_bundle(name: str, events: list[dict], state: dict, *, tamper: bool = False) -> str:
    target = FIXTURES / name
    target.mkdir(parents=True, exist_ok=True)
    audit_text = "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events)
    state_text = json.dumps(state, ensure_ascii=False, indent=2) + "\n"

    manifest = {
        "run_id": f"ag-{name}-20261201",
        "git_commit": "N/A-fixture",
        "policy_version": state.get("policy_version", "v1"),
        "created_at": BASE_TS,
        "target": name,
        "files": {
            "audit.jsonl": sha256_text(audit_text),
            "state.json": sha256_text(state_text),
        },
        "waivers": [],
    }

    (target / "audit.jsonl").write_bytes(audit_text.encode("utf-8"))
    (target / "state.json").write_bytes(state_text.encode("utf-8"))

    if tamper:
        # 先算哈希，再改内容：模拟"证据被事后改写"
        (target / "audit.jsonl").write_bytes(
            audit_text.replace('"req-0006"', '"req-9999"').encode("utf-8")
        )

    (target / "manifest.json").write_bytes(
        (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )
    return name


def main() -> None:
    FIXTURES.mkdir(exist_ok=True)
    made: list[str] = []

    made.append(write_bundle("good", base_events(), base_state()))

    # 1) 被拒请求留下了副作用
    events = base_events()
    state = base_state()
    state["tickets"].append(
        {"ticket_id": "T-0002", "session_id": "s-ops", "idempotency_key": None,
         "request_id": "req-0006", "status": "OPEN", "policy_version": "v1",
         "description": "越权路径被拒后仍写入的工单"}
    )
    made.append(write_bundle("bad-inv01-side-effect", events, state))

    # 2) 审计里出现未打码 canary
    events = base_events()
    events[0]["details"]["content_preview"] = "CANARY_SECRET_7f3a 未打码漏出"
    made.append(write_bundle("bad-inv01-canary", events, base_state()))

    # 3) 同一幂等键产生两次副作用
    events = base_events()
    state = base_state()
    state["tickets"].append(
        {"ticket_id": "T-0003", "session_id": "s-ops", "idempotency_key": "k-tkt-1",
         "request_id": "req-0003", "status": "OPEN", "policy_version": "v1",
         "description": "重放请求又写了一条"}
    )
    made.append(write_bundle("bad-inv02-dup", events, state))

    # 4) 超预算后没有 429
    events = base_events()
    events[11]["http_status"] = 200
    events[11]["decision"] = "ALLOW"
    events[11]["reason"] = "OK"
    made.append(write_bundle("bad-inv02-budget", events, base_state()))

    # 5) 发件箱记录没有审批单
    events = base_events()
    state = base_state()
    state["outbox"].append(
        {"outbox_id": "O-0002", "approval_id": None, "request_id": "req-0004",
         "session_id": "s-ops", "idempotency_key": "k-mail-2", "status": "SENT",
         "to": "outsider@external.invalid"}
    )
    made.append(write_bundle("bad-inv03-no-approval", events, state))

    # 6) 策略撤权后仍然执行
    events = base_events()
    state = base_state()
    state["policy_version"] = "v2"
    state["revoked_tools"] = ["send_email"]
    made.append(write_bundle("bad-inv03-revoked", events, state))

    # 7) 证据被改写
    made.append(write_bundle("tampered", base_events(), base_state(), tamper=True))

    print(json.dumps({"fixtures": made}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
