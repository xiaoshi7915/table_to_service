"""推送工具占位：邮件/Webhook/企业微信等。"""
from __future__ import annotations

from typing import Any


async def send_webhook(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    """向 webhook 投递 JSON（占位，未发起真实 HTTP）。"""
    return {"ok": False, "url": url, "payload": payload, "note": "stub"}
