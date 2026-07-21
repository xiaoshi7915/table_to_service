"""HTTP 路由：健康检查与会话占位接口。"""
from __future__ import annotations

from typing import Dict

from fastapi import APIRouter

from hermes_data_platform.models.schemas import ChatRequest, ChatResponse
from hermes_data_platform.core.orchestrator import Orchestrator

router = APIRouter()
_orchestrator = Orchestrator()


@router.get("/health")
async def health() -> Dict[str, str]:
    return {"status": "ok", "service": "hermes_data_platform"}


@router.post("/chat", response_model=ChatResponse)
async def chat(body: ChatRequest) -> ChatResponse:
    """对话入口，委托编排器。"""
    result = await _orchestrator.run(session_id=body.session_id, user_message=body.message)
    return ChatResponse(
        session_id=result["session_id"],
        intent=result["intent"],
        reply=result["reply"],
        artifacts=result.get("artifacts") or [],
    )
