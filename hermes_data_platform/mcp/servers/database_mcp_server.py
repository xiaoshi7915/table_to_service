"""
Database MCP Server：统一封装 MySQL / PostgreSQL / ClickHouse / StarRocks
提供标准接口：query / schema / explain / profile
"""

import json
import asyncio
from typing import Any, Dict, List, Optional
from contextlib import asynccontextmanager

import aiomysql
import asyncpg
import aiohttp


class DatabaseMCPServer:
    """
    MCP Server 基类，所有数据库类型继承此基类实现特定连接逻辑
    """
    
    def __init__(self, server_name: str, config: Dict[str, Any]):
        self.server_name = server_name
        self.config = config
        self.capabilities = {
            "tools": ["query", "schema", "explain", "profile", "sample"],
            "resources": ["table_list", "column_stats"]
        }
    
    async def handle_request(self, method: str, params: Dict) -> Dict[str, Any]:
        """MCP 标准请求入口"""
        handlers = {
            "query": self.execute_query,
            "schema": self.get_schema,
            "explain": self.explain_query,
            "profile": self.profile_query,
            "sample": self.sample_data,
            "table_list": self.list_tables,
        }
        handler = handlers.get(method)
        if not handler:
            return {"error": f"Method {method} not supported", "status": "error"}
        return await handler(params)
    
    async def execute_query(self, params: Dict) -> Dict[str, Any]:
        """执行查询（只读）"""
        raise NotImplementedError
    
    async def get_schema(self, params: Dict) -> Dict[str, Any]:
        """获取表结构（含注释、统计信息）"""
        raise NotImplementedError
    
    async def explain_query(self, params: Dict) -> Dict[str, Any]:
        """执行计划分析"""
        raise NotImplementedError
    
    async def profile_query(self, params: Dict) -> Dict[str, Any]:
        """查询性能分析"""
        raise NotImplementedError
    
    async def sample_data(self, params: Dict) -> Dict[str, Any]:
        """获取样本数据（用于元数据推断）"""
        raise NotImplementedError
    
    async def list_tables(self, params: Dict) -> Dict[str, Any]:
        """列出所有表"""
        raise NotImplementedError


class MySQLMCPServer(DatabaseMCPServer):
    """MySQL MCP Server 实现"""
    
    @asynccontextmanager
    async def _get_conn(self):
        conn = await aiomysql.connect(
            host=self.config["host"],
            port=self.config.get("port", 3306),
            user=self.config["user"],
            password=self.config["password"],
            db=self.config["database"],
            autocommit=True,
            read_default_file=self.config.get("ssl_ca"),  # SSL 支持
        )
        try:
            yield conn
        finally:
            conn.close()
    
    async def execute_query(self, params: Dict) -> Dict[str, Any]:
        sql = params.get("sql")
        limit = params.get("limit", 1000)
        # 强制 LIMIT 防止大数据量
        if "LIMIT" not in sql.upper():
            sql = f"{sql} LIMIT {limit}"
        
        async with self._get_conn() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(sql)
                rows = await cur.fetchall()
                columns = list(rows[0].keys()) if rows else []
                return {
                    "status": "success",
                    "columns": columns,
                    "rows": rows,
                    "row_count": len(rows),
                    "server": self.server_name
                }
    
    async def get_schema(self, params: Dict) -> Dict[str, Any]:
        table_name = params.get("table")
        async with self._get_conn() as conn:
            async with conn.cursor() as cur:
                # 表注释
                await cur.execute("""
                    SELECT table_comment 
                    FROM information_schema.tables 
                    WHERE table_schema = %s AND table_name = %s
                """, (self.config["database"], table_name))
                table_comment = (await cur.fetchone() or [""])[0]
                
                # 字段信息
                await cur.execute("""
                    SELECT 
                        column_name, data_type, column_comment, 
                        is_nullable, column_default, extra
                    FROM information_schema.columns
                    WHERE table_schema = %s AND table_name = %s
                    ORDER BY ordinal_position
                """, (self.config["database"], table_name))
                columns = []
                async for row in cur:
                    columns.append({
                        "name": row[0],
                        "type": row[1],
                        "comment": row[2],
                        "nullable": row[3],
                        "default": row[4],
                        "extra": row[5]
                    })
                
                # 索引信息
                await cur.execute("""
                    SELECT index_name, column_name, non_unique
                    FROM information_schema.statistics
                    WHERE table_schema = %s AND table_name = %s
                """, (self.config["database"], table_name))
                indexes = []
                async for row in cur:
                    indexes.append({"name": row[0], "column": row[1], "non_unique": row[2]})
                
                # 外键/关联
                await cur.execute("""
                    SELECT column_name, referenced_table_name, referenced_column_name
                    FROM information_schema.key_column_usage
                    WHERE table_schema = %s AND table_name = %s 
                    AND referenced_table_name IS NOT NULL
                """, (self.config["database"], table_name))
                relations = []
                async for row in cur:
                    relations.append({
                        "column": row[0],
                        "ref_table": row[1],
                        "ref_column": row[2]
                    })
                
                return {
                    "status": "success",
                    "table_name": table_name,
                    "table_comment": table_comment,
                    "columns": columns,
                    "indexes": indexes,
                    "relations": relations,
                    "estimated_rows": await self._get_row_count(cur, table_name)
                }
    
    async def _get_row_count(self, cur, table_name: str) -> int:
        await cur.execute(f"SELECT COUNT(*) FROM {table_name}")
        row = await cur.fetchone()
        return row[0] if row else 0
    
    async def sample_data(self, params: Dict) -> Dict[str, Any]:
        table_name = params.get("table")
        sample_size = params.get("size", 100)
        async with self._get_conn() as conn:
            async with conn.cursor(aiomysql.DictCursor) as cur:
                await cur.execute(
                    f"SELECT * FROM {table_name} ORDER BY RAND() LIMIT %s", 
                    (sample_size,)
                )
                rows = await cur.fetchall()
                return {
                    "status": "success",
                    "table": table_name,
                    "sample_size": len(rows),
                    "rows": rows
                }
    
    async def list_tables(self, params: Dict) -> Dict[str, Any]:
        async with self._get_conn() as conn:
            async with conn.cursor() as cur:
                await cur.execute("""
                    SELECT table_name, table_comment, table_rows
                    FROM information_schema.tables
                    WHERE table_schema = %s AND table_type = 'BASE TABLE'
                """, (self.config["database"],))
                tables = []
                async for row in cur:
                    tables.append({
                        "name": row[0],
                        "comment": row[1],
                        "estimated_rows": row[2]
                    })
                return {"status": "success", "tables": tables}


class PostgreSQLMCPServer(DatabaseMCPServer):
    """PostgreSQL MCP Server 实现"""
    
    @asynccontextmanager
    async def _get_conn(self):
        conn = await asyncpg.connect(
            host=self.config["host"],
            port=self.config.get("port", 5432),
            user=self.config["user"],
            password=self.config["password"],
            database=self.config["database"]
        )
        try:
            yield conn
        finally:
            await conn.close()
    
    async def execute_query(self, params: Dict) -> Dict[str, Any]:
        sql = params.get("sql")
        async with self._get_conn() as conn:
            rows = await conn.fetch(sql)
            columns = list(rows[0].keys()) if rows else []
            return {
                "status": "success",
                "columns": columns,
                "rows": [dict(r) for r in rows],
                "row_count": len(rows)
            }
    
    async def get_schema(self, params: Dict) -> Dict[str, Any]:
        table_name = params.get("table")
        async with self._get_conn() as conn:
            # 列信息（含注释）
            rows = await conn.fetch("""
                SELECT 
                    a.attname as column_name,
                    pg_catalog.format_type(a.atttypid, a.atttypmod) as data_type,
                    col_description(a.attrelid, a.attnum) as comment,
                    CASE WHEN a.attnotnull THEN 'NO' ELSE 'YES' END as is_nullable
                FROM pg_catalog.pg_attribute a
                JOIN pg_catalog.pg_class c ON c.oid = a.attrelid
                JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                WHERE c.relname = $1 AND n.nspname = 'public'
                AND a.attnum > 0 AND NOT a.attisdropped
                ORDER BY a.attnum
            """, table_name)
            
            columns = [dict(r) for r in rows]
            
            # 外键
            fk_rows = await conn.fetch("""
                SELECT kcu.column_name, ccu.table_name AS foreign_table, ccu.column_name AS foreign_column
                FROM information_schema.key_column_usage kcu
                JOIN information_schema.constraint_column_usage ccu 
                    ON ccu.constraint_name = kcu.constraint_name
                WHERE kcu.table_name = $1 AND kcu.constraint_name LIKE 'fk_%'
            """, table_name)
            
            return {
                "status": "success",
                "table_name": table_name,
                "columns": columns,
                "foreign_keys": [dict(r) for r in fk_rows]
            }
    
    async def sample_data(self, params: Dict) -> Dict[str, Any]:
        table_name = params.get("table")
        sample_size = params.get("size", 100)
        async with self._get_conn() as conn:
            rows = await conn.fetch(
                f"SELECT * FROM {table_name} TABLESAMPLE SYSTEM (10) LIMIT $1", 
                sample_size
            )
            return {
                "status": "success",
                "table": table_name,
                "rows": [dict(r) for r in rows]
            }


class ClickHouseMCPServer(DatabaseMCPServer):
    """ClickHouse MCP Server（OLAP 场景）"""
    
    async def execute_query(self, params: Dict) -> Dict[str, Any]:
        sql = params.get("sql")
        host = self.config["host"]
        port = self.config.get("port", 8123)
        database = self.config["database"]
        
        url = f"http://{host}:{port}/?database={database}&default_format=JSONCompact"
        auth = aiohttp.BasicAuth(self.config["user"], self.config["password"])
        
        async with aiohttp.ClientSession() as session:
            async with session.post(url, data=sql, auth=auth) as resp:
                result = await resp.json()
                return {
                    "status": "success",
                    "columns": result.get("meta", []),
                    "rows": result.get("data", []),
                    "row_count": result.get("rows", 0),
                    "statistics": result.get("statistics", {})
                }
    
    async def get_schema(self, params: Dict) -> Dict[str, Any]:
        table_name = params.get("table")
        sql = f"DESCRIBE TABLE {table_name}"
        result = await self.execute_query({"sql": sql})
        return {
            "status": "success",
            "table_name": table_name,
            "columns": [
                {"name": row[0], "type": row[1], "default": row[2]}
                for row in result.get("rows", [])
            ]
        }