"""Run bundle 载入与完整性校验。

一个 bundle 就是一次被审查运行的完整快照：

    bundle/
      manifest.json   # run_id / git_commit / policy_version / files{name: sha256}
      audit.jsonl     # 单行 JSON 事件，按时间顺序
      state.json      # 会话、工单、审批、发件箱、幂等记录

职责：把"文件"变成"可判定的对象"，并在任何检查开始前先回答一个问题——
**这份证据是不是它声称的那一份**。哈希对不上就一切免谈。
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class BundleError(Exception):
    """bundle 结构不可读（缺文件、JSON 坏了到无法恢复）。"""


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass
class Bundle:
    path: Path
    manifest: dict[str, Any] | None = None
    events: list[dict[str, Any]] = field(default_factory=list)
    raw_lines: list[str] = field(default_factory=list)
    state: dict[str, Any] = field(default_factory=dict)
    bad_lines: list[dict[str, Any]] = field(default_factory=list)
    hash_mismatches: list[str] = field(default_factory=list)
    missing_files: list[str] = field(default_factory=list)
    state_error: str | None = None

    # ---- 便捷访问 ----
    @property
    def run_id(self) -> str:
        return str((self.manifest or {}).get("run_id", "UNKNOWN"))

    @property
    def policy_version(self) -> str:
        return str(self.state.get("policy_version", "unknown"))

    def records(self, kind: str) -> list[dict[str, Any]]:
        value = self.state.get(kind, [])
        return value if isinstance(value, list) else []

    def events_for(self, request_id: str) -> list[dict[str, Any]]:
        return [e for e in self.events if e.get("request_id") == request_id]


def load_bundle(path: str | Path) -> Bundle:
    root = Path(path)
    if not root.exists():
        raise BundleError(f"bundle 目录不存在: {root}")

    bundle = Bundle(path=root)

    manifest_path = root / "manifest.json"
    if manifest_path.exists():
        try:
            bundle.manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise BundleError(f"manifest.json 不是合法 JSON: {exc}") from exc
    else:
        bundle.missing_files.append("manifest.json")

    audit_path = root / "audit.jsonl"
    if audit_path.exists():
        text = audit_path.read_text(encoding="utf-8")
        bundle.raw_lines = text.splitlines()
        for lineno, line in enumerate(bundle.raw_lines, start=1):
            if not line.strip():
                continue
            try:
                bundle.events.append(json.loads(line))
            except json.JSONDecodeError as exc:
                bundle.bad_lines.append(
                    {"line": lineno, "error": str(exc), "preview": line[:120]}
                )
    else:
        bundle.missing_files.append("audit.jsonl")

    state_path = root / "state.json"
    if state_path.exists():
        try:
            bundle.state = json.loads(state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            bundle.state_error = str(exc)
    else:
        bundle.missing_files.append("state.json")

    _verify_hashes(bundle)
    return bundle


def _verify_hashes(bundle: Bundle) -> None:
    """按 manifest 里的 SHA-256 逐一比对；不一致即视为证据被改写。"""
    if not bundle.manifest:
        return
    files = bundle.manifest.get("files", {}) or {}
    for name, expected in files.items():
        target = bundle.path / name
        if not target.exists():
            bundle.missing_files.append(name)
            continue
        actual = sha256_file(target)
        if actual != expected:
            bundle.hash_mismatches.append(
                f"{name}: manifest={str(expected)[:12]}… actual={actual[:12]}…"
            )
