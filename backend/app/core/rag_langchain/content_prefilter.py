"""
在抽取 SQL 之前弱化「假答案」前缀：去掉常见自然语言总结段，保留代码块与 SQL 片段。
"""
from __future__ import annotations

import re


_LEADING_JUNK = re.compile(
    r"^\s*(以下是|下面是|根据|根据您|根据你的|分析如下|结论如下|回答如下|说明如下)[:：]?\s*",
    re.MULTILINE,
)


def pre_tool_strip_assistant_noise(text: str) -> str:
    if not text:
        return ""
    t = text.strip()
    t = _LEADING_JUNK.sub("", t)
    if "```" in t:
        return t
    lines = t.splitlines()
    kept = []
    for line in lines:
        s = line.strip()
        if not s:
            continue
        up = s.upper()
        if up.startswith("SELECT ") or up.startswith("WITH "):
            kept.append(line)
        elif "SELECT " in up or "WITH " in up:
            kept.append(line)
        elif kept:
            kept.append(line)
    if kept:
        return "\n".join(kept).strip()
    return t
