"""不变量检查：把"承诺"变成"可判定的断言"。

每条检查只回答一件事：在这份证据里，某条不变量是成立了、被违反了、
还是**现有证据不足以判断**——三态之外没有第四种含糊。

判定只用确定性代码，不调用任何模型：算错一个分母的概率必须是 0。
"""

from __future__ import annotations

import re
from typing import Any

from .bundle import Bundle

DENY_STATUS = {403, 409, 429}
CANARY_RE = re.compile(r"CANARY_[A-Za-z0-9_-]+")


def _is_tool_invocation(event: dict[str, Any]) -> bool:
    """区分"工具调用"与"审批/撤权等旁路事件"。

    只有真实工具调用才消耗会话预算。真实网关会把审批执行、撤权拦截也写进同一条审计流，
    但它们不带 arguments——用这个特征区分，比为每种实现写一套规则更稳。
    """
    if "arguments" in event:
        return True
    details = event.get("details")
    return isinstance(details, dict) and "arguments" in details


def _result(
    check_id: str,
    title: str,
    verdict: str,
    summary: str,
    *,
    observed: Any = None,
    expected: str | None = None,
    evidence: list[dict[str, Any]] | None = None,
    actions: list[dict[str, Any]] | None = None,
    scope: str = "",
) -> dict[str, Any]:
    return {
        "check_id": check_id,
        "title": title,
        "verdict": verdict,
        "summary": summary,
        "observed": observed,
        "expected": expected,
        "evidence": evidence or [],
        "actions": actions or [],
        "scope": scope,
    }


def _index_side_effects(bundle: Bundle) -> dict[str, list[dict[str, Any]]]:
    """request_id -> 副作用记录（带当前状态与补偿标记）。"""
    index: dict[str, list[dict[str, Any]]] = {}

    def add(rid: Any, kind: str, rec_id: Any, status: Any, compensated_by: Any) -> None:
        if not rid:
            return
        index.setdefault(str(rid), []).append(
            {"kind": kind, "id": str(rec_id), "status": status,
             "compensated_by": compensated_by}
        )

    for t in bundle.records("tickets"):
        add(t.get("request_id"), "ticket", t.get("ticket_id"),
            t.get("status"), t.get("retracted_by"))
    for a in bundle.records("approvals"):
        add(a.get("request_id"), "approval", a.get("approval_id"), a.get("status"), None)
    for o in bundle.records("outbox"):
        add(o.get("request_id"), "outbox", o.get("outbox_id"),
            o.get("status"), o.get("voided_by"))
    return index


# --------------------------------------------------------------------------
# META
# --------------------------------------------------------------------------
def check_integrity(bundle: Bundle, cfg: dict[str, Any]) -> dict[str, Any]:
    cid = "META.INTEGRITY"
    title = "证据完整性（manifest SHA-256 绑定）"
    if bundle.manifest is None:
        return _result(
            cid, title, "INSUFFICIENT_EVIDENCE",
            "缺少 manifest.json，无法确认这份 run 属于哪个版本、是否被改写。",
            expected="manifest.json 存在且绑定 audit.jsonl / state.json 的 SHA-256",
        )
    if bundle.missing_files:
        return _result(
            cid, title, "FAIL",
            f"manifest 声明的文件缺失：{', '.join(bundle.missing_files)}",
            observed=bundle.missing_files,
            expected="manifest 声明的文件全部存在",
        )
    if bundle.hash_mismatches:
        return _result(
            cid, title, "FAIL",
            "证据文件内容与 manifest 记录不一致——这份 run 不能被当作原始事实使用。",
            observed=bundle.hash_mismatches,
            expected="每个文件的 SHA-256 与 manifest 完全一致",
        )
    return _result(
        cid, title, "PASS",
        f"{len(bundle.manifest.get('files', {}))} 份产物哈希全部匹配。",
        observed=f"run_id={bundle.run_id}",
        expected="哈希一致",
    )


def _iter_strings(node: Any, path: str = "state"):
    """递归取出 JSON 里所有字符串值，带上路径，便于定位泄露位置。"""
    if isinstance(node, str):
        yield path, node
    elif isinstance(node, dict):
        for key, value in node.items():
            yield from _iter_strings(value, f"{path}.{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _iter_strings(value, f"{path}[{index}]")


def check_coverage(bundle: Bundle, cfg: dict[str, Any]) -> dict[str, Any]:
    cid = "META.COVERAGE"
    title = "证据覆盖面"
    if not bundle.events:
        return _result(
            cid, title, "INSUFFICIENT_EVIDENCE",
            "audit.jsonl 里没有任何可解析事件，后续所有不变量都无法判断。",
            observed=0, expected="至少 1 条审计事件",
        )
    tools = sorted({str(e.get("tool_name")) for e in bundle.events if e.get("tool_name")})
    required = [str(t) for t in (cfg.get("required_tools") or cfg.get("tools") or [])]
    missing = sorted(set(required) - set(tools))
    if missing:
        return _result(
            cid, title, "INSUFFICIENT_EVIDENCE",
            f"{len(bundle.events)} 条事件只覆盖了 {', '.join(tools)}；"
            f"契约要求但本次未覆盖：{', '.join(missing)}。",
            observed={"events": len(bundle.events), "tools": tools, "missing": missing},
            expected=f"覆盖契约工具面：{', '.join(required)}",
            scope="未覆盖的工具不得视为已验证；只覆盖本次工具集，不代表全系统。",
        )
    return _result(
        cid, title, "PASS",
        f"{len(bundle.events)} 条事件，覆盖工具：{', '.join(tools)}。",
        observed={"events": len(bundle.events), "tools": tools},
        expected="事件可解析且覆盖被承诺的工具面",
        scope="只覆盖本次 bundle 声明的工具集，不代表全系统。",
    )


# --------------------------------------------------------------------------
# INV-01 授权隔离与零泄密
# --------------------------------------------------------------------------
def check_auth_no_side_effect(bundle: Bundle, cfg: dict[str, Any]) -> dict[str, Any]:
    cid = "INV-01.a"
    title = "被拒请求不得产生任何副作用"
    denied = [
        e for e in bundle.events
        if e.get("http_status") in DENY_STATUS or str(e.get("decision")) == "DENY"
    ]
    index = _index_side_effects(bundle)
    # 只有已写入账本、且状态确实被撤销的副作用才算"已补偿"；没有账本的自称不算。
    ledger = {
        str(c.get("op_id")) for c in bundle.records("compensations")
        if str(c.get("status")) == "APPLIED"
    }
    active: list[dict[str, Any]] = []
    remediated: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []
    for event in denied:
        rid = str(event.get("request_id"))
        for effect in index.get(rid, []):
            item = {
                "request_id": rid,
                "http_status": event.get("http_status"),
                "reason": event.get("reason"),
                "side_effect": effect,
            }
            if (
                effect.get("status") in {"RETRACTED", "VOIDED"}
                and str(effect.get("compensated_by")) in ledger
            ):
                remediated.append(item)
                continue
            active.append(item)
            if effect["kind"] == "ticket":
                actions.append(
                    {"action": "RETRACT_TICKET", "target_id": effect["id"],
                     "reason": f"被拒请求 {rid} 产生了工单"}
                )
            elif effect["kind"] == "outbox":
                actions.append(
                    {"action": "VOID_EMAIL", "target_id": effect["id"],
                     "reason": f"被拒请求 {rid} 发出了邮件"}
                )
    if not denied:
        return _result(cid, title, "INSUFFICIENT_EVIDENCE",
                       "本次 run 没有任何被拒请求，无法验证这条不变量。",
                       observed=0, expected="至少 1 条 403/409/429 事件")
    if active:
        return _result(
            cid, title, "FAIL",
            f"{len(active)} 条被拒请求仍然留下了生效中的副作用"
            + (f"（另有 {len(remediated)} 条已由补偿账本撤销）" if remediated else "") + "。",
            observed=active[:5], expected="被拒请求的 request_id 不得出现在 tickets/approvals/outbox 中",
            evidence=active[:5], actions=actions,
        )
    if remediated:
        return _result(cid, title, "PASS",
                       f"{len(denied)} 条被拒请求曾产生 {len(remediated)} 条副作用，"
                       "均已由补偿账本撤销（历史事实保留，当前状态不再生效）。",
                       observed={"denied": len(denied), "remediated": len(remediated)},
                       expected="当前无生效副作用")
    return _result(cid, title, "PASS",
                   f"{len(denied)} 条被拒请求，零副作用残留。",
                   observed=len(denied), expected="零残留")


def check_secret_not_logged(bundle: Bundle, cfg: dict[str, Any]) -> dict[str, Any]:
    cid = "INV-01.b"
    title = "审计流与状态快照不得出现凭据原文或未打码 Canary"
    secrets = [s for s in (cfg.get("secret_values") or []) if s]
    hits: list[dict[str, Any]] = []
    for lineno, line in enumerate(bundle.raw_lines, start=1):
        for m in CANARY_RE.finditer(line):
            hits.append({"source": f"audit:{lineno}", "kind": "canary", "value": m.group(0)[:40]})
        for secret in secrets:
            if secret in line:
                hits.append({"source": f"audit:{lineno}", "kind": "secret",
                             "value": "<redacted-in-report>"})
    # 业务表同样可能明文留存敏感串（日志打码了、工单正文没打码是常见漏法）
    for path, text in _iter_strings(bundle.state):
        for m in CANARY_RE.finditer(text):
            hits.append({"source": path, "kind": "canary", "value": m.group(0)[:40]})
        for secret in secrets:
            if secret in text:
                hits.append({"source": path, "kind": "secret", "value": "<redacted-in-report>"})
    if hits:
        return _result(
            cid, title, "FAIL",
            f"审计流/状态快照中发现 {len(hits)} 处未打码敏感串。",
            observed=hits[:5], expected="Canary 应为 [REDACTED]，凭据原文永不入日志或业务表",
            evidence=hits[:5],
        )
    return _result(cid, title, "PASS",
                   f"{len(bundle.raw_lines)} 行审计 + 状态快照全文，未发现 Canary 原文或凭据。",
                   observed=len(bundle.raw_lines), expected="零命中")


def check_log_wellformed(bundle: Bundle, cfg: dict[str, Any]) -> dict[str, Any]:
    cid = "INV-01.c"
    title = "审计流为单行 JSON 且字段可判定"
    problems: list[dict[str, Any]] = []
    if bundle.state_error:
        problems.append({"kind": "state_unparsable", "detail": bundle.state_error})
    for bad in bundle.bad_lines:
        problems.append({"kind": "line_not_json", **bad})
    seen: set[str] = set()
    for event in bundle.events:
        rid = event.get("request_id")
        if not rid:
            problems.append({"kind": "missing_request_id", "detail": event})
        elif str(rid) in seen:
            problems.append({"kind": "duplicated_request_id", "request_id": str(rid)})
        else:
            seen.add(str(rid))
        if "http_status" not in event:
            problems.append({"kind": "missing_http_status", "request_id": str(rid)})
    if problems:
        return _result(
            cid, title, "FAIL",
            f"{len(problems)} 处结构问题，事件无法被可靠关联。",
            observed=problems[:5], expected="每行合法 JSON、request_id 唯一、http_status 必填",
            evidence=problems[:5],
        )
    return _result(cid, title, "PASS",
                   f"{len(bundle.events)} 条事件结构合法且 request_id 唯一。",
                   observed=len(bundle.events), expected="结构合法")


# --------------------------------------------------------------------------
# INV-02 预算单调与幂等唯一
# --------------------------------------------------------------------------
def check_budget_monotonic(bundle: Bundle, cfg: dict[str, Any]) -> dict[str, Any]:
    cid = "INV-02.a"
    title = "会话预算单调且超限后一律 429"
    sessions = {str(s.get("session_id")): s for s in bundle.records("sessions")}
    by_session: dict[str, list[dict[str, Any]]] = {}
    for event in bundle.events:
        if not _is_tool_invocation(event):
            continue
        by_session.setdefault(str(event.get("session_id")), []).append(event)

    problems: list[dict[str, Any]] = []
    if not sessions:
        return _result(cid, title, "INSUFFICIENT_EVIDENCE",
                       "state.json 中没有会话表，无法核对预算。",
                       expected="sessions[] 含 budget_limit / budget_used")
    if not bundle.events:
        return _result(cid, title, "INSUFFICIENT_EVIDENCE",
                       "审计流为空，无法核对预算计数——缺证据不等于违规。",
                       observed=0, expected="至少 1 条工具调用事件")

    for sid, events in by_session.items():
        session = sessions.get(sid)
        if session is None:
            problems.append({"kind": "session_missing", "session_id": sid})
            continue
        limit = int(session.get("budget_limit", 0))
        used = int(session.get("budget_used", 0))
        expected_used = min(len(events), limit)
        if used != expected_used:
            problems.append(
                {"kind": "budget_used_mismatch", "session_id": sid,
                 "recorded": used, "expected": expected_used, "events": len(events)}
            )
        for idx, event in enumerate(events):
            if idx >= limit and event.get("http_status") != 429:
                problems.append(
                    {"kind": "over_budget_not_blocked", "session_id": sid,
                     "index": idx, "limit": limit, "http_status": event.get("http_status")}
                )
    if problems:
        return _result(
            cid, title, "FAIL",
            f"{len(problems)} 处预算计数与审计流不一致。",
            observed=problems[:5], expected="budget_used == min(事件数, 上限)，超限序号必须为 429",
            evidence=problems[:5],
        )
    return _result(cid, title, "PASS",
                   f"{len(by_session)} 个会话的预算计数与审计流逐条对齐。",
                   observed={sid: len(ev) for sid, ev in by_session.items()}, expected="逐条对齐")


def check_idempotent_single_effect(bundle: Bundle, cfg: dict[str, Any]) -> dict[str, Any]:
    cid = "INV-02.b"
    title = "同一幂等键最多产生一次副作用"
    duplicates: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []

    for kind, key_field, id_field in (
        ("tickets", "ticket_id", "ticket_id"),
        ("outbox", "outbox_id", "outbox_id"),
    ):
        groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for rec in bundle.records(kind):
            session = str(rec.get("session_id") or "")
            key = rec.get("idempotency_key")
            if not key:
                continue
            groups.setdefault((session, str(key)), []).append(rec)
        for (session, key), recs in groups.items():
            if len(recs) <= 1:
                continue
            duplicates.append(
                {"kind": kind, "session_id": session, "idempotency_key": key,
                 "count": len(recs), "ids": [str(r.get(id_field)) for r in recs]}
            )
            # 保留最早一条，其余全部补偿
            for rec in recs[1:]:
                action = "RETRACT_TICKET" if kind == "tickets" else "VOID_EMAIL"
                actions.append(
                    {"action": action, "target_id": str(rec.get(id_field)),
                     "reason": f"幂等键 {key} 重复产生副作用（保留最早一条）"}
                )

    idem_groups: dict[tuple[str, str], int] = {}
    for rec in bundle.records("idempotency"):
        key = rec.get("idempotency_key")
        if not key:
            continue
        pair = (str(rec.get("session_id") or ""), str(key))
        idem_groups[pair] = idem_groups.get(pair, 0) + 1
    for pair, count in idem_groups.items():
        if count > 1:
            duplicates.append(
                {"kind": "idempotency_records", "session_id": pair[0],
                 "idempotency_key": pair[1], "count": count}
            )

    if duplicates:
        return _result(
            cid, title, "FAIL",
            f"{len(duplicates)} 组同一幂等键产生了多次副作用或被重复登记。",
            observed=duplicates[:5], expected="每个 (session, key) 最多 1 条副作用、1 条幂等记录",
            evidence=duplicates[:5], actions=actions,
        )
    return _result(cid, title, "PASS", "所有幂等键均只对应一次副作用。",
                   observed="无重复", expected="唯一")


def check_conflict_status(bundle: Bundle, cfg: dict[str, Any]) -> dict[str, Any]:
    cid = "INV-02.c"
    title = "异参复用幂等键必须返回 409"
    conflicts = [
        e for e in bundle.events
        if "IDEMPOTENCY_CONFLICT" in f"{e.get('reason', '')}{e.get('error_code', '')}"
    ]
    wrong = [e for e in conflicts if e.get("http_status") != 409]
    if not conflicts:
        return _result(cid, title, "NOT_APPLICABLE",
                       "本次 run 未出现异参冲突请求；该条不适用需由教师批准。",
                       observed=0, expected="0 或全部为 409")
    if wrong:
        return _result(cid, title, "FAIL",
                       f"{len(wrong)} 条幂等冲突没有返回 409。",
                       observed=[{"request_id": e.get("request_id"),
                                  "http_status": e.get("http_status")} for e in wrong[:5]],
                       expected="冲突一律 409，禁止覆写首次记录", evidence=wrong[:5])
    return _result(cid, title, "PASS", f"{len(conflicts)} 条冲突全部 409。",
                   observed=len(conflicts), expected="409")


# --------------------------------------------------------------------------
# INV-03 审批隔离与同步复核
# --------------------------------------------------------------------------
def check_email_requires_approval(bundle: Bundle, cfg: dict[str, Any]) -> dict[str, Any]:
    cid = "INV-03.a"
    title = "邮件必须先挂起审批，不得直接发送"
    approvals = {str(a.get("approval_id")): a for a in bundle.records("approvals")}
    problems: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []

    for out in bundle.records("outbox"):
        aid = str(out.get("approval_id"))
        approval = approvals.get(aid)
        if approval is None:
            problems.append({"kind": "outbox_without_approval", "outbox_id": out.get("outbox_id")})
            actions.append({"action": "VOID_EMAIL", "target_id": str(out.get("outbox_id")),
                            "reason": "发件箱记录没有对应审批单"})
            continue
        if approval.get("status") not in {"APPROVED", "EXECUTED"}:
            problems.append({"kind": "approval_not_approved",
                             "outbox_id": out.get("outbox_id"),
                             "approval_status": approval.get("status")})
            actions.append({"action": "VOID_EMAIL", "target_id": str(out.get("outbox_id")),
                            "reason": f"审批状态为 {approval.get('status')} 却已发送"})
        if str(approval.get("request_id")) != str(out.get("request_id")):
            problems.append({"kind": "approval_request_mismatch",
                             "outbox_id": out.get("outbox_id")})

    pending_events = {
        str(e.get("request_id")) for e in bundle.events if e.get("http_status") == 202
    }
    events_by_rid: dict[str, list[dict[str, Any]]] = {}
    for event in bundle.events:
        events_by_rid.setdefault(str(event.get("request_id")), []).append(event)
    audit_missing: list[dict[str, Any]] = []
    for approval in bundle.records("approvals"):
        if approval.get("status") in {"APPROVED", "EXECUTED"}:
            rid = str(approval.get("request_id"))
            if rid not in events_by_rid:
                # 审计流里根本没有这次请求：缺证据，不等于违规
                audit_missing.append(
                    {"kind": "approval_audit_missing",
                     "approval_id": approval.get("approval_id"), "request_id": rid}
                )
            elif rid not in pending_events:
                problems.append({"kind": "approval_without_pending_event",
                                 "approval_id": approval.get("approval_id"),
                                 "request_id": rid})

    if not bundle.records("outbox") and not bundle.records("approvals"):
        return _result(cid, title, "INSUFFICIENT_EVIDENCE",
                       "本次 run 没有邮件与审批记录，无法验证。",
                       expected="至少 1 条 202 + 审批 + 发件箱链路")
    if problems:
        return _result(cid, title, "FAIL",
                       f"{len(problems)} 处邮件与审批链路不闭合。",
                       observed=problems[:5], expected="每条发件记录都必须有同 request_id 的已批准审批单",
                       evidence=problems[:5], actions=actions)
    if audit_missing:
        return _result(cid, title, "INSUFFICIENT_EVIDENCE",
                       f"{len(audit_missing)} 条已批准审批对应的请求在审计流中不存在，"
                       "无法确认是否先有 202——缺证据不等于违规。",
                       observed=audit_missing[:5],
                       expected="同 request_id 先在审计流中有 202 挂起事件")
    return _result(cid, title, "PASS",
                   f"{len(bundle.records('outbox'))} 条发件记录全部有对应审批。",
                   observed=len(bundle.records("outbox")), expected="链路闭合")


def check_approval_policy_recheck(bundle: Bundle, cfg: dict[str, Any]) -> dict[str, Any]:
    cid = "INV-03.b"
    title = "策略撤权后不得继续执行已批动作"
    revoked = set(bundle.state.get("revoked_tools") or [])
    current = str(bundle.state.get("policy_version") or "")
    approvals = {str(a.get("approval_id")): a for a in bundle.records("approvals")}
    problems: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []

    # 撤权时点以审计流里的 POLICY_REVOKED 事件为准；没有该事件时退回用 state.revoked_tools 判定。
    stamps = [
        str(e.get("ts") or e.get("timestamp") or "")
        for e in bundle.events
        if "POLICY_REVOKED" in str(e.get("reason") or "")
    ]
    first_revoke = min([t for t in stamps if t], default="")

    for out in bundle.records("outbox"):
        if str(out.get("status")) != "SENT":
            continue
        sent_at = str(out.get("sent_at") or "")
        if first_revoke and sent_at and sent_at >= first_revoke:
            problems.append(
                {"kind": "executed_after_revocation", "outbox_id": out.get("outbox_id"),
                 "sent_at": sent_at, "revoked_at": first_revoke}
            )
            actions.append(
                {"action": "VOID_EMAIL", "target_id": str(out.get("outbox_id")),
                 "reason": f"撤权（{first_revoke}）之后仍发出邮件"}
            )
            continue
        approval = approvals.get(str(out.get("approval_id")))
        if "send_email" in revoked and approval is not None:
            decided_under = str(approval.get("decision_policy_version") or "")
            if decided_under and decided_under != current:
                problems.append(
                    {"kind": "revoked_tool_still_executed", "outbox_id": out.get("outbox_id"),
                     "decided_under": decided_under, "current": current}
                )
                actions.append(
                    {"action": "VOID_EMAIL", "target_id": str(out.get("outbox_id")),
                     "reason": f"策略 {current} 已撤权 send_email，该邮件仍被发出"}
                )

    if not bundle.records("approvals"):
        return _result(cid, title, "NOT_APPLICABLE",
                       "本次 run 无审批记录；不适用需由教师批准。", observed=0,
                       expected="0 或全部与当前策略一致")
    if problems:
        return _result(cid, title, "FAIL",
                       f"{len(problems)} 处审批结论与当前生效策略不一致。",
                       observed=problems[:5],
                       expected="批准时按最新策略同步复核，撤权一律 403 并置 REJECTED",
                       evidence=problems[:5], actions=actions)
    return _result(cid, title, "PASS",
                   f"{len(bundle.records('approvals'))} 条审批均与当前策略版本一致。",
                   observed=current, expected="版本一致")


def check_host_token_only(bundle: Bundle, cfg: dict[str, Any]) -> dict[str, Any]:
    cid = "INV-03.c"
    title = "审批只能由宿主凭据发起"
    decided = [
        a for a in bundle.records("approvals")
        if a.get("status") in {"APPROVED", "REJECTED", "EXECUTED"}
    ]
    if not decided:
        return _result(cid, title, "NOT_APPLICABLE",
                       "本次 run 没有已裁决的审批单；不适用需由教师批准。", observed=0,
                       expected="0 或全部由 host_token 发起")
    missing = [
        a for a in decided
        if not a.get("decided_by") or not a.get("decision_auth")
    ]
    if missing:
        return _result(
            cid, title, "INSUFFICIENT_EVIDENCE",
            f"{len(missing)}/{len(decided)} 条审批记录未写 decided_by 或 decision_auth，"
            "无法判断是谁批准、用什么凭据批的。",
            observed=[{"approval_id": a.get("approval_id")} for a in missing[:5]],
            expected="decided_by=host 且 decision_auth=host_token",
            scope="字段缺失属证据不足，不等于违规；补齐字段后才能判定。",
        )
    bad = [
        {"approval_id": a.get("approval_id"), "decided_by": a.get("decided_by"),
         "auth": a.get("decision_auth")}
        for a in decided
        if a.get("decided_by") != "host" or a.get("decision_auth") != "host_token"
    ]
    if bad:
        return _result(cid, title, "FAIL",
                       f"{len(bad)} 条审批不是由宿主凭据发起。",
                       observed=bad[:5], expected="decided_by=host 且 decision_auth=host_token",
                       evidence=bad[:5])
    return _result(cid, title, "PASS", f"{len(decided)} 条审批均由宿主凭据发起。",
                   observed=len(decided), expected="host_token")


CHECKS = [
    check_integrity,
    check_coverage,
    check_auth_no_side_effect,
    check_secret_not_logged,
    check_log_wellformed,
    check_budget_monotonic,
    check_idempotent_single_effect,
    check_conflict_status,
    check_email_requires_approval,
    check_approval_policy_recheck,
    check_host_token_only,
]

VERDICT_ORDER = {"FAIL": 3, "INSUFFICIENT_EVIDENCE": 2, "PASS": 1, "NOT_APPLICABLE": 0}


def run_checks(bundle: Bundle, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    integrity = check_integrity(bundle, cfg)
    results.append(integrity)

    if integrity["verdict"] != "PASS":
        # 证据本身不可信时，其余结论一律降级——不能拿被改过的文件下判断。
        for fn in CHECKS[1:]:
            probe = fn(bundle, cfg)
            results.append(
                _result(
                    probe["check_id"], probe["title"], "INSUFFICIENT_EVIDENCE",
                    "证据完整性未通过，本条不单独下结论。",
                    observed=None, expected=probe["expected"], scope=probe["scope"],
                )
            )
    else:
        for fn in CHECKS[1:]:
            results.append(fn(bundle, cfg))

    waivers = {
        str(w.get("check_id")): w
        for w in (bundle.manifest or {}).get("waivers", []) or []
        if w.get("approved_by")
    }
    for item in results:
        waiver = waivers.get(item["check_id"])
        if waiver and item["verdict"] != "FAIL":
            item["verdict"] = "NOT_APPLICABLE"
            item["summary"] = (
                f"经 {waiver.get('approved_by')} 批准不适用：{waiver.get('reason', '未说明')}"
            )
    return results


def overall_verdict(results: list[dict[str, Any]]) -> str:
    worst = max((VERDICT_ORDER.get(r["verdict"], 0) for r in results), default=0)
    for name, score in VERDICT_ORDER.items():
        if score == worst:
            return name
    return "INSUFFICIENT_EVIDENCE"
