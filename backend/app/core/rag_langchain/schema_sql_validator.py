"""
使用 sqlglot 对 SQL 做 AST 级表名校验；列名校验在可解析时尽力而为。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple

from loguru import logger

try:
    import sqlglot
    from sqlglot import exp
except ImportError:
    sqlglot = None
    exp = None


def _dialect(db_type: Optional[str]) -> str:
    if not db_type:
        return "mysql"
    t = db_type.lower()
    if "postgres" in t:
        return "postgres"
    if "sqlserver" in t or "mssql" in t:
        return "tsql"
    if "oracle" in t:
        return "oracle"
    if "sqlite" in t:
        return "sqlite"
    return "mysql"


def _schema_tables(schema_info: Dict[str, Any]) -> Dict[str, Set[str]]:
    out: Dict[str, Set[str]] = {}
    for table in schema_info.get("tables") or []:
        name = (table.get("name") or "").strip()
        if not name:
            continue
        cols: Set[str] = set()
        for c in table.get("columns") or []:
            cn = (c.get("name") or "").strip()
            if cn:
                cols.add(cn.lower())
        out[name.lower()] = cols
    return out


def validate_sql_tables_and_columns(
    sql: str,
    db_type: Optional[str],
    schema_info: Dict[str, Any],
    selected_tables: Optional[List[str]] = None,
) -> Tuple[bool, Optional[str]]:
    """
    Returns:
        (ok, error_message)
    """
    if not sql or not sql.strip():
        return False, "SQL 为空"
    if sqlglot is None:
        logger.warning("sqlglot 未安装，跳过 AST schema 校验")
        return True, None
    read = _dialect(db_type)
    try:
        parsed = sqlglot.parse_one(sql, read=read)
    except Exception as exc:
        return False, f"SQL 语法解析失败（sqlglot）: {exc}"

    schema = _schema_tables(schema_info)
    if not schema:
        return True, None

    allowed_tables = {t.lower() for t in (selected_tables or []) if t}
    if allowed_tables:
        schema = {k: v for k, v in schema.items() if k in allowed_tables}

    tables_in_sql: Set[str] = set()
    for node in parsed.find_all(exp.Table):
        name = (node.name or "").strip()
        if name:
            tables_in_sql.add(name.lower())

    for tname in tables_in_sql:
        if tname not in schema:
            return False, f"SQL 引用了未授权或未知的表: {tname}"

    for node in parsed.find_all(exp.Column):
        col = (node.name or "").strip()
        if not col or col == "*":
            continue
        table_ref = (node.table or "").strip().lower() if node.table else ""
        if table_ref:
            if table_ref not in tables_in_sql:
                continue
            colset = schema.get(table_ref)
            if colset is not None and col.lower() not in colset:
                return False, f"字段 {table_ref}.{col} 不在已加载的表结构中"
        else:
            candidate_tables = tables_in_sql or set(schema.keys())
            ok_any = False
            for tn in candidate_tables:
                colset = schema.get(tn)
                if colset is not None and col.lower() in colset:
                    ok_any = True
                    break
            if not ok_any and len(candidate_tables) == 1:
                only = next(iter(candidate_tables))
                colset = schema.get(only)
                if colset is not None and col.lower() not in colset:
                    return False, f"字段 {col} 不在表 {only} 的结构中"
    return True, None
