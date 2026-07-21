"""
MCP Client：Agent 通过此客户端统一调用所有 MCP Server
支持服务发现、负载均衡、熔断、缓存
"""

import json
import asyncio
from typing import Dict, Any, List, Optional
from dataclasses import dataclass


@dataclass
class MCPServerEndpoint:
    name: str
    url: str  # http://localhost:8001/mcp 或内部地址
    capabilities: List[str]
    health_status: str = "unknown"


class MCPClient:
    """
    Agent 侧的 MCP 客户端。职责：
    1. 维护所有 MCP Server 的注册表
    2. 根据方法名路由到正确的 Server
    3. 统一错误处理、重试、超时
    4. 结果缓存（Schema 类请求可缓存）
    """
    
    def __init__(self):
        self.servers: Dict[str, MCPServerEndpoint] = {}
        self._cache: Dict[str, Any] = {}  # 简单内存缓存
        self._circuit_breakers: Dict[str, dict] = {}  # 熔断状态
    
    def register_server(self, endpoint: MCPServerEndpoint):
        """注册 MCP Server"""
        self.servers[endpoint.name] = endpoint
        self._circuit_breakers[endpoint.name] = {
            "failures": 0,
            "last_failure": None,
            "open": False
        }
    
    async def call(self, server_name: str, method: str, params: Dict, 
                   timeout: int = 30, use_cache: bool = False) -> Dict[str, Any]:
        """
        调用指定 MCP Server 的方法
        """
        server = self.servers.get(server_name)
        if not server:
            return {"error": f"MCP Server {server_name} not registered"}
        
        # 检查熔断
        cb = self._circuit_breakers[server_name]
        if cb["open"]:
            if cb["last_failure"] and (asyncio.get_event_loop().time() - cb["last_failure"]) < 60:
                return {"error": f"Circuit breaker open for {server_name}"}
            cb["open"] = False  # 半开尝试
        
        # 缓存检查
        cache_key = f"{server_name}:{method}:{hash(json.dumps(params, sort_keys=True))}"
        if use_cache and cache_key in self._cache:
            return self._cache[cache_key]
        
        # 实际 HTTP 调用（简化示例，实际可用 httpx/aiohttp）
        try:
            # 模拟异步调用
            result = await self._http_call(server.url, method, params, timeout)
            
            # 成功重置熔断
            cb["failures"] = 0
            
            # 缓存
            if use_cache:
                self._cache[cache_key] = result
            
            return result
            
        except Exception as e:
            cb["failures"] += 1
            cb["last_failure"] = asyncio.get_event_loop().time()
            if cb["failures"] >= 5:
                cb["open"] = True
            return {"error": str(e), "status": "error"}
    
    async def _http_call(self, url: str, method: str, params: Dict, timeout: int) -> Dict:
        """实际 HTTP 调用（需替换为真实实现）"""
        import aiohttp
        async with aiohttp.ClientSession() as session:
            payload = {
                "jsonrpc": "2.0",
                "method": method,
                "params": params,
                "id": 1
            }
            async with session.post(
                f"{url}/mcp", 
                json=payload,
                timeout=aiohttp.ClientTimeout(total=timeout)
            ) as resp:
                return await resp.json()
    
    async def discover_schema(self, server_name: str, entity: str) -> Dict[str, Any]:
        """
        自动发现实体 Schema（用于 Agent 动态感知数据源结构）
        """
        return await self.call(server_name, "schema", {"table": entity}, use_cache=True)
    
    async def execute_sql(self, server_name: str, sql: str, limit: int = 1000) -> Dict[str, Any]:
        """便捷方法：执行 SQL"""
        return await self.call(server_name, "query", {"sql": sql, "limit": limit})
    
    async def get_sample(self, server_name: str, table: str, size: int = 100) -> Dict[str, Any]:
        """便捷方法：获取样本数据"""
        return await self.call(server_name, "sample", {"table": table, "size": size})