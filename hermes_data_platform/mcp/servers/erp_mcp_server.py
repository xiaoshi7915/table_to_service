"""
ERP/CRM MCP Server：封装企业业务系统 API（如 SAP、Salesforce、用友、金蝶）
提供标准接口：query / entity / sync / webhook
"""

import aiohttp
import json
from typing import Dict, Any, List


class ERPMCPServer:
    """
    ERP/CRM 系统 MCP Server。通过统一适配器屏蔽不同系统的 API 差异。
    支持 OAuth2 / API Key / 自定义认证。
    """
    
    def __init__(self, server_name: str, config: Dict[str, Any]):
        self.server_name = server_name
        self.config = config  # {base_url, auth_type, credentials, entity_mappings}
        self.session = None
    
    async def _get_session(self):
        if self.session is None:
            self.session = aiohttp.ClientSession()
        return self.session
    
    async def handle_request(self, method: str, params: Dict) -> Dict[str, Any]:
        handlers = {
            "query": self.query_entities,
            "get": self.get_entity,
            "create": self.create_entity,
            "update": self.update_entity,
            "schema": self.get_entity_schema,
            "metadata": self.get_system_metadata,
        }
        handler = handlers.get(method)
        if not handler:
            return {"error": f"Method {method} not supported by ERP MCP Server"}
        return await handler(params)
    
    async def _make_request(self, endpoint: str, method: str = "GET", 
                           payload: Dict = None) -> Dict[str, Any]:
        """统一 HTTP 请求封装，处理认证"""
        session = await self._get_session()
        url = f"{self.config['base_url']}{endpoint}"
        headers = {"Content-Type": "application/json"}
        
        # 认证注入
        if self.config["auth_type"] == "bearer":
            headers["Authorization"] = f"Bearer {self.config['credentials']['token']}"
        elif self.config["auth_type"] == "apikey":
            headers["X-API-Key"] = self.config["credentials"]["api_key"]
        elif self.config["auth_type"] == "basic":
            # aiohttp 使用 auth 参数
            pass
        
        try:
            if method == "GET":
                async with session.get(url, headers=headers) as resp:
                    return await resp.json()
            elif method == "POST":
                async with session.post(url, headers=headers, json=payload) as resp:
                    return await resp.json()
        except Exception as e:
            return {"error": str(e), "status": "error"}
    
    async def query_entities(self, params: Dict) -> Dict[str, Any]:
        """
        通用实体查询。params 包含：
        - entity: 实体名（如 customer, order, product）
        - filters: 过滤条件 [{field, operator, value}]
        - fields: 返回字段列表
        - limit: 数量限制
        """
        entity = params.get("entity")
        filters = params.get("filters", [])
        fields = params.get("fields", [])
        limit = params.get("limit", 100)
        
        # 映射到具体 ERP 的 API
        mapping = self.config.get("entity_mappings", {}).get(entity, {})
        api_endpoint = mapping.get("query_endpoint", f"/api/v1/{entity}")
        
        # 构建查询参数
        query_params = {"limit": limit}
        for f in filters:
            query_params[f"{f['field']}__{f['operator']}"] = f['value']
        if fields:
            query_params["fields"] = ",".join(fields)
        
        # 转换为具体系统的查询格式
        result = await self._make_request(
            f"{api_endpoint}?{self._encode_params(query_params)}"
        )
        
        # 标准化输出格式
        return {
            "status": "success",
            "entity": entity,
            "rows": result.get("data", result.get("records", [])),
            "total": result.get("total", len(result.get("data", []))),
            "server": self.server_name
        }
    
    async def get_entity_schema(self, params: Dict) -> Dict[str, Any]:
        """获取实体字段定义（用于 NL2API 的 Schema 感知）"""
        entity = params.get("entity")
        mapping = self.config.get("entity_mappings", {}).get(entity, {})
        
        # 优先使用缓存的 schema，否则实时获取
        cached_schema = mapping.get("schema")
        if cached_schema:
            return {"status": "success", "entity": entity, "schema": cached_schema}
        
        # 实时获取（如 Salesforce Describe API）
        schema_endpoint = mapping.get("schema_endpoint", f"/api/v1/{entity}/schema")
        result = await self._make_request(schema_endpoint)
        
        # 标准化为统一 Schema 格式
        standardized = self._standardize_schema(result, entity)
        return {"status": "success", "entity": entity, "schema": standardized}
    
    def _standardize_schema(self, raw_schema: Dict, entity: str) -> List[Dict]:
        """将不同 ERP 的 Schema 格式统一为标准格式"""
        # Salesforce 风格
        if "fields" in raw_schema:
            return [
                {
                    "name": f["name"],
                    "type": f["type"],
                    "label": f.get("label", ""),
                    "required": f.get("required", False),
                    "reference_to": f.get("referenceTo", []),
                    "description": f.get("inlineHelpText", "")
                }
                for f in raw_schema["fields"]
            ]
        # 通用风格
        return raw_schema.get("fields", [])
    
    def _encode_params(self, params: Dict) -> str:
        from urllib.parse import urlencode
        return urlencode(params)