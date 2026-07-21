"""
强制通过 query_database 工具产出 SQL；失败时 JSON 兜底，对应「未调用工具自动补救」。
"""
from __future__ import annotations

import asyncio
import json
from typing import Any, Dict, List, Optional, Tuple

from loguru import logger

from app.core.llm.deepseek_client import DeepSeekClient
from app.core.llm.kimi_client import KimiClient

QUERY_DATABASE_TOOL = {
    "type": "function",
    "function": {
        "name": "query_database",
        "description": "提交只读 SELECT（或 WITH...SELECT）到用户数据源执行。",
        "parameters": {
            "type": "object",
            "properties": {
                "sql": {"type": "string", "description": "完整 SQL 语句"},
            },
            "required": ["sql"],
        },
    },
}

TOOL_CHOICE = {"type": "function", "function": {"name": "query_database"}}


def supports_native_tool_calls(client: Any) -> bool:
    return isinstance(client, (DeepSeekClient, KimiClient))


def _run_coro(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    import concurrent.futures

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        fut = pool.submit(asyncio.run, coro)
        return fut.result(timeout=120)


async def _openai_style_forced_tool(
    client: Any,
    messages: List[Dict[str, str]],
    temperature: float,
    max_tokens: int,
) -> Tuple[Optional[str], str]:
    resp = await client.client.chat.completions.create(
        model=client.model_name,
        messages=messages,
        tools=[QUERY_DATABASE_TOOL],
        tool_choice=TOOL_CHOICE,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    msg = resp.choices[0].message
    calls = getattr(msg, "tool_calls", None) or []
    if calls:
        raw = calls[0].function.arguments
        data = json.loads(raw)
        sql = (data.get("sql") or "").strip()
        if sql:
            return sql, "tool"
    content = (msg.content or "").strip()
    if content:
        return None, "missing_tool"
    return None, "missing_tool"


async def _json_fallback_sql(
    client: Any,
    system: str,
    user: str,
    temperature: float,
    max_tokens: int,
) -> Optional[str]:
    messages = [
        {"role": "system", "content": system},
        {
            "role": "user",
            "content": user
            + "\n仅输出 JSON 对象，格式: {\"sql\":\"...\"} ，不要其它文字。",
        },
    ]
    resp = await client.client.chat.completions.create(
        model=client.model_name,
        messages=messages,
        temperature=min(temperature, 0.2),
        max_tokens=max_tokens,
    )
    content = resp.choices[0].message.content or ""
    content = content.strip()
    try:
        payload = json.loads(content)
        sql = (payload.get("sql") or "").strip()
        return sql or None
    except Exception:
        start = content.find("{")
        end = content.rfind("}")
        if start >= 0 and end > start:
            try:
                payload = json.loads(content[start : end + 1])
                return (payload.get("sql") or "").strip() or None
            except Exception:
                return None
        return None


def generate_sql_via_forced_tool(
    llm_client: Any,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    max_tokens: int,
) -> Tuple[Optional[str], Dict[str, Any]]:
    meta: Dict[str, Any] = {"path": "none"}
    if not supports_native_tool_calls(llm_client):
        meta["path"] = "unsupported_client"
        return None, meta

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    async def _inner():
        from app.core.nl2sql_metrics import record_forced_tool_attempt, record_forced_tool_outcome

        record_forced_tool_attempt()
        sql, outcome = await _openai_style_forced_tool(
            llm_client, messages, temperature=temperature, max_tokens=max_tokens
        )
        if sql:
            record_forced_tool_outcome("tool")
            return sql, {"path": "forced_tool", "outcome": outcome}
        record_forced_tool_outcome("missing_tool")
        fb = await _json_fallback_sql(
            llm_client,
            system_prompt,
            user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        if fb:
            record_forced_tool_outcome("json_fallback")
            return fb, {"path": "json_fallback", "outcome": "json_fallback"}
        record_forced_tool_outcome("missing_tool")
        return None, {"path": "failed", "outcome": "missing_tool"}

    try:
        sql, m = _run_coro(_inner())
        meta.update(m)
        return sql, meta
    except Exception as exc:
        logger.warning("强制工具生成 SQL 失败: %s", exc, exc_info=True)
        meta["path"] = "error"
        meta["error"] = str(exc)
        return None, meta
