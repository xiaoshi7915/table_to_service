"""
FastAPI 主入口，提供 SSE 流式对话、审批回调、任务状态查询
"""

import json
import asyncio
from typing import Optional
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from core.orchestrator import DataPlatformOrchestrator
from core.memory import TripleMemoryStore


app = FastAPI(title="Hermes Data Platform", version="1.0.0")

# 初始化（实际应使用依赖注入和单例模式）
llm_client = None  # 初始化你的 LLM 客户端（OpenRouter / 私有化模型）
orchestrator = DataPlatformOrchestrator(llm_client)
memory_store = TripleMemoryStore()


class ChatRequest(BaseModel):
    message: str
    user_id: str
    session_id: Optional[str] = None
    requires_approval: bool = False  # 治理类任务强制审批


class ApprovalRequest(BaseModel):
    ticket_id: str
    decision: str  # approve | reject | modify
    modifications: Optional[dict] = None


@app.post("/chat")
async def chat(request: ChatRequest):
    """非流式对话接口"""
    session_id = request.session_id or f"sess_{request.user_id}_{asyncio.get_event_loop().time()}"
    result = await orchestrator.process(
        request.message, request.user_id, session_id, request.requires_approval
    )
    return result


@app.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    """SSE 流式对话接口（实时输出思考过程）"""
    session_id = request.session_id or f"sess_{request.user_id}_{asyncio.get_event_loop().time()}"
    
    async def event_generator():
        # 发送路由决策
        yield f"data: {json.dumps({'type': 'route', 'content': '正在理解您的意图...'}, ensure_ascii=False)}\n\n"
        await asyncio.sleep(0.1)
        
        # 执行并流式返回
        result = await orchestrator.process(
            request.message, request.user_id, session_id, request.requires_approval
        )
        
        # 分解结果流式推送
        if result.get("status") == "pending_approval":
            yield f"data: {json.dumps({'type': 'approval', 'content': result['approval_ticket']}, ensure_ascii=False)}\n\n"
        else:
            for agent_id, agent_result in result.get("results", {}).items():
                chunk = {
                    "type": "agent_result",
                    "agent": agent_id,
                    "content": agent_result
                }
                yield f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"
                await asyncio.sleep(0.05)
            
            yield f"data: {json.dumps({'type': 'done', 'elapsed': result.get('elapsed_seconds')}, ensure_ascii=False)}\n\n"
    
    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.post("/approve")
async def approve(request: ApprovalRequest):
    """人工审批回调"""
    result = await orchestrator.approve_task(
        request.ticket_id, request.decision, request.modifications
    )
    return result


@app.get("/memory/{user_id}")
async def get_user_memory(user_id: str, query: Optional[str] = None):
    """查询用户长期记忆（用于管理后台）"""
    if query:
        memories = memory_store.recall_long_term(user_id, query, top_k=10)
    else:
        # 返回全部
        memories = []
    return {"user_id": user_id, "memories": memories}


@app.get("/skills")
async def list_skills():
    """列出所有沉淀的技能"""
    conn = sqlite3.connect("platform_memory.db")
    c = conn.cursor()
    c.execute('SELECT skill_name, skill_type, success_rate, usage_count FROM skill_memory WHERE is_active = 1')
    skills = [{"name": r[0], "type": r[1], "success_rate": r[2], "usage_count": r[3]} for r in c.fetchall()]
    conn.close()
    return {"skills": skills}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)