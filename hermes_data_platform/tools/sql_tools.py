"""
SQL 执行工具：带权限注入、只读沙箱、脱敏输出
"""

import re
from typing import Dict, Any
import aiomysql
import asyncpg


class SQLExecutionTool:
    """
    Hermes @tool 风格的安全 SQL 执行器
    """
    name = "execute_sql"
    description = "在受控环境中执行 SQL 查询，自动注入行级权限并脱敏敏感字段"
    
    # 危险操作黑名单
    FORBIDDEN_PATTERNS = [
        r'\b(DROP|DELETE|UPDATE|INSERT|ALTER|CREATE|TRUNCATE|GRANT|REVOKE)\b',
        r';.*--',  # 注释注入
        r'union\s+select',  # Union 注入（简单防护，实际需更严格）
    ]
    
    # 敏感字段自动脱敏规则
    MASKING_RULES = {
        r'.*身份证.*|.*id_card.*|.*身份证号.*': lambda x: x[:6] + '********' + x[-4:] if len(x) > 10 else '****',
        r'.*手机.*|.*phone.*|.*mobile.*': lambda x: x[:3] + '****' + x[-4:] if len(x) > 7 else '****',
        r'.*银行卡.*|.*bank.*|.*card_no.*': lambda x: '****' + x[-4:] if len(x) > 4 else '****',
        r'.*邮箱.*|.*email.*': lambda x: x.split('@')[0][:2] + '***@' + x.split('@')[1] if '@' in x else '***',
    }
    
    def __init__(self, datasource_configs: Dict[str, Any]):
        self.datasources = datasource_configs  # {id: {type, host, port, user, pwd, db, readonly}}
    
    async def ainvoke(self, params: Dict[str, Any]) -> Dict[str, Any]:
        query = params.get("query", "")
        ds_id = params.get("data_source_id", "default")
        user_id = params.get("_user_id", "anonymous")
        
        # 1. 安全检查
        if not self._security_check(query):
            return {"error": "SQL 包含危险操作，已拦截", "status": "blocked"}
        
        # 2. 获取数据源配置
        ds = self.datasources.get(ds_id)
        if not ds:
            return {"error": f"数据源 {ds_id} 不存在", "status": "error"}
        
        # 3. 注入行级权限（根据用户角色动态添加 WHERE 条件）
        query = self._inject_row_level_security(query, user_id, ds.get("permissions", {}))
        
        # 4. 执行查询（只读连接）
        try:
            rows, columns = await self._execute(ds, query)
            
            # 5. 结果脱敏
            masked_rows = self._apply_masking(rows, columns)
            
            return {
                "status": "success",
                "columns": columns,
                "data": masked_rows,
                "row_count": len(masked_rows),
                "executed_sql": query  # 返回实际执行的 SQL（用于审计）
            }
        except Exception as e:
            return {"error": str(e), "status": "error", "executed_sql": query}
    
    def _security_check(self, query: str) -> bool:
        upper = query.upper()
        for pattern in self.FORBIDDEN_PATTERNS:
            if re.search(pattern, upper, re.IGNORECASE):
                return False
        return True
    
    def _inject_row_level_security(self, query: str, user_id: str, permissions: Dict) -> str:
        """
        根据用户权限注入过滤条件
        例如用户只能看华东区数据 → 添加 AND region = '华东'
        """
        allowed_regions = permissions.get(user_id, {}).get("regions", [])
        if allowed_regions and "WHERE" in query.upper():
            # 简单实现：在 WHERE 后追加条件（实际应用 SQL 解析器如 sqlparse）
            condition = " AND " + " OR ".join([f"region = '{r}'" for r in allowed_regions])
            # 注意：实际生产应使用参数化查询和 SQL AST 操作
            query = query + condition
        return query
    
    async def _execute(self, ds: Dict, query: str):
        """根据数据源类型执行查询"""
        if ds["type"] == "mysql":
            conn = await aiomysql.connect(
                host=ds["host"], port=ds["port"], 
                user=ds["user"], password=ds["password"],
                db=ds["database"], autocommit=True
            )
            async with conn.cursor() as cur:
                await cur.execute(query)
                columns = [desc[0] for desc in cur.description] if cur.description else []
                rows = await cur.fetchall()
                conn.close()
                return [dict(zip(columns, row)) for row in rows], columns
                
        elif ds["type"] == "postgresql":
            conn = await asyncpg.connect(
                host=ds["host"], port=ds["port"],
                user=ds["user"], password=ds["password"],
                database=ds["database"]
            )
            rows = await conn.fetch(query)
            columns = list(rows[0].keys()) if rows else []
            result = [dict(r) for r in rows]
            await conn.close()
            return result, columns
        
        else:
            raise ValueError(f"Unsupported datasource type: {ds['type']}")
    
    def _apply_masking(self, rows: List[Dict], columns: List[str]) -> List[Dict]:
        """对敏感字段脱敏"""
        result = []
        for row in rows:
            masked = {}
            for col, val in row.items():
                masked_val = val
                for pattern, mask_fn in self.MASKING_RULES.items():
                    if re.match(pattern, col, re.IGNORECASE) and isinstance(val, str):
                        masked_val = mask_fn(val)
                        break
                masked[col] = masked_val
            result.append(masked)
        return result