"""把仓库里的关键 Markdown 生成一个单文件 HTML，供浏览器阅读（零依赖）。

    python scripts/build_preview.py  -> preview.html
"""

from __future__ import annotations

import html
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

DOCS = [
    ("review/对抗组检查报告.md", "对抗组检查报告（提交用主报告）"),
    ("review/README.md", "review 目录说明（对抗材料 / 自身材料）"),
    ("README.md", "仓库说明"),
    ("DEMO.md", "现场演示脚本"),
    ("review/defense-cheat-sheet.md", "一页速查卡"),
    ("review/defense-brief.md", "答辩提纲"),
    ("brief/project-brief.md", "需求（brief）"),
    ("design/specification.md", "规约（spec）"),
    ("design/acceptance-matrix.md", "验收矩阵"),
    ("review/adr-001-pre-vs-post.md", "ADR-001 取舍"),
    ("review/v0.1-realdata-check.md", "对组 v0.1 真实数据核验"),
    ("review/e1-review-card.md", "对组 E1 复核卡"),
    ("review/self-redteam.md", "自审报告"),
    ("review/v0.2-fix-report.md", "v0.2 修复报告"),
    ("review/calibration-report.md", "K1–K6 校准"),
    ("review/e2-c02-implementation.md", "E2 · C-02 实施"),
    ("review/ai-usage-disclosure.md", "AI 使用披露"),
    ("release/known-limitations.md", "已知限制（诚实缺口）"),
]


def inline(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"<span class='lnk'>\1</span>", text)
    return text


def md_to_html(md: str) -> str:
    out: list[str] = []
    in_code = False
    in_list = False
    table: list[list[str]] = []

    def flush_table() -> None:
        nonlocal table
        if not table:
            return
        rows = [r for r in table if not re.match(r"^\s*\|?\s*:?-{2,}", r)]
        if rows:
            out.append("<table>")
            for i, row in enumerate(rows):
                cells = [c.strip() for c in row.strip().strip("|").split("|")]
                tag = "th" if i == 0 else "td"
                out.append("<tr>" + "".join(f"<{tag}>{inline(c)}</{tag}>" for c in cells) + "</tr>")
            out.append("</table>")
        table = []

    for line in md.splitlines():
        s = line.rstrip()
        if s.startswith("```"):
            flush_table()
            if in_list:
                out.append("</ul>"); in_list = False
            out.append("<pre><code>" if not in_code else "</code></pre>")
            in_code = not in_code
            continue
        if in_code:
            out.append(html.escape(line))
            continue
        if s.startswith("|") and s.endswith("|"):
            table.append(s)
            continue
        flush_table()
        if in_list and not s.startswith("- ") and not re.match(r"^\d+\. ", s):
            out.append("</ul>"); in_list = False
        if s.startswith("#"):
            level = len(s) - len(s.lstrip("#"))
            out.append(f"<h{min(level,4)}>{inline(s.lstrip('# ').strip())}</h{min(level,4)}>")
        elif s.startswith("> "):
            out.append(f"<blockquote>{inline(s[2:])}</blockquote>")
        elif s.startswith("- "):
            if not in_list:
                out.append("<ul>"); in_list = True
            out.append(f"<li>{inline(s[2:])}</li>")
        elif re.match(r"^\d+\. ", s):
            if not in_list:
                out.append("<ul>"); in_list = True
            out.append(f"<li>{inline(re.sub(r'^\\d+\\. ', '', s))}</li>")
        elif s.startswith("---"):
            out.append("<hr>")
        elif s.strip() == "":
            pass
        else:
            out.append(f"<p>{inline(s)}</p>")
    flush_table()
    if in_list:
        out.append("</ul>")
    if in_code:
        out.append("</code></pre>")
    return "\n".join(out)


def main() -> None:
    parts = [
        "<!doctype html><html lang='zh'><head><meta charset='utf-8'>",
        "<title>agent-gateway-afterguard 汇报预览</title><style>",
        "body{font-family:'Microsoft YaHei',Consolas,sans-serif;max-width:980px;margin:0 auto;padding:24px;line-height:1.7;color:#1a1a1a}",
        "h1{border-bottom:2px solid #333;padding-bottom:6px}h2{border-bottom:1px solid #ccc;margin-top:36px}",
        "table{border-collapse:collapse;width:100%;margin:12px 0}th,td{border:1px solid #bbb;padding:6px 10px;text-align:left;vertical-align:top}th{background:#f0f4f8}",
        "pre{background:#f5f5f5;padding:12px;overflow:auto;border-radius:4px}code{background:#eef;padding:1px 4px;border-radius:3px}",
        "blockquote{border-left:4px solid #8ab;margin:8px 0;padding:4px 12px;background:#f7fbfd}",
        ".doc{margin-top:56px;border-top:3px solid #8ab;padding-top:8px}.tag{color:#666;font-size:13px}",
        "</style></head><body><h1>agent-gateway-afterguard — 汇报预览</h1>",
        "<p class='tag'>由 scripts/build_preview.py 生成；内容取自仓库原文，未作二次改写。</p>",
        "<h2>目录</h2><ul>",
    ]
    for rel, title in DOCS:
        parts.append(f"<li><a href='#{html.escape(rel)}'>{html.escape(title)}</a> <span class='tag'>{html.escape(rel)}</span></li>")
    parts.append("</ul>")
    for rel, title in DOCS:
        path = ROOT / rel
        if not path.exists():
            continue
        parts.append(f"<div class='doc' id='{html.escape(rel)}'><p class='tag'>{html.escape(rel)}</p>")
        parts.append(f"<h1>{html.escape(title)}</h1>")
        parts.append(md_to_html(path.read_text(encoding="utf-8")))
        parts.append("</div>")
    parts.append("</body></html>")
    (ROOT / "preview.html").write_bytes("\n".join(parts).encode("utf-8"))
    print("written:", ROOT / "preview.html")


if __name__ == "__main__":
    main()
