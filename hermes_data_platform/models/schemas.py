"""API 请求/响应模型。"""
from typing import Any, List

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    session_id: str = Field(..., description="会话 ID")
    message: str = Field(..., description="用户输入")


class ChatResponse(BaseModel):
    session_id: str
    intent: str
    reply: str
    artifacts: List[Any] = Field(default_factory=list)
