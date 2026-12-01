"""把对组的 evidence 包拉下来，作为外部目标样本（不改他的仓库，只读）。

用法：
    python scripts/fetch_external.py

产物：external/target-v0.1/{manifest.json, audit.jsonl, sqlite-snapshot.json, pytest-v0.1.txt}
"""

from __future__ import annotations

import hashlib
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "external" / "target-v0.1"
BASE = "https://raw.githubusercontent.com/lingjj59/agent_tool_gateway/main/evidence/v0.1/"

FILES = ["manifest.json", "audit.jsonl", "sqlite-snapshot.json", "pytest-v0.1.txt"]


def fetch(name: str) -> bytes:
    req = urllib.request.Request(BASE + name, headers={"User-Agent": "afterguard-adapter"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        data = fetch(name)
        (OUT / name).write_bytes(data)
        print(f"{name:<24} {len(data):>7} bytes")


if __name__ == "__main__":
    main()
