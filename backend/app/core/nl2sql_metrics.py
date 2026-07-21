"""
问数链路可观测指标（进程内计数器，用于基线对比与告警采样）。
"""
from __future__ import annotations

import threading
from typing import Any, Dict


_lock = threading.Lock()
_counters: Dict[str, float] = {
    "nl2sql_requests": 0,
    "data_intent_passed": 0,
    "non_data_intent_short_circuit": 0,
    "forced_tool_attempts": 0,
    "forced_tool_success": 0,
    "forced_tool_fallback_json": 0,
    "forced_tool_missing": 0,
    "retrieval_empty_terminology": 0,
    "retrieval_empty_sql_examples": 0,
    "retrieval_empty_knowledge": 0,
    "retrieval_nonempty_terminology": 0,
    "retrieval_nonempty_sql_examples": 0,
    "retrieval_nonempty_knowledge": 0,
    "sql_security_blocks": 0,
    "sql_permission_blocks": 0,
    "sql_schema_ast_blocks": 0,
    "sql_executions_success": 0,
    "sql_executions_failed": 0,
    "audit_rows_written": 0,
}


def _inc(key: str, n: float = 1.0) -> None:
    with _lock:
        _counters[key] = _counters.get(key, 0.0) + n


def record_nl2sql_request() -> None:
    _inc("nl2sql_requests")


def record_data_intent(passed: bool) -> None:
    if passed:
        _inc("data_intent_passed")
    else:
        _inc("non_data_intent_short_circuit")


def record_forced_tool_attempt() -> None:
    _inc("forced_tool_attempts")


def record_forced_tool_outcome(outcome: str) -> None:
    if outcome == "tool":
        _inc("forced_tool_success")
    elif outcome == "json_fallback":
        _inc("forced_tool_fallback_json")
    else:
        _inc("forced_tool_missing")


def record_retrieval_lane(lane: str, empty: bool) -> None:
    if lane == "terminology":
        _inc("retrieval_empty_terminology" if empty else "retrieval_nonempty_terminology")
    elif lane == "sql_examples":
        _inc("retrieval_empty_sql_examples" if empty else "retrieval_nonempty_sql_examples")
    elif lane == "knowledge":
        _inc("retrieval_empty_knowledge" if empty else "retrieval_nonempty_knowledge")


def record_sql_security_block() -> None:
    _inc("sql_security_blocks")


def record_sql_permission_block() -> None:
    _inc("sql_permission_blocks")


def record_sql_schema_ast_block() -> None:
    _inc("sql_schema_ast_blocks")


def record_nl2sql_query_execution(success: bool) -> None:
    _inc("sql_executions_success" if success else "sql_executions_failed")


def record_audit_written() -> None:
    _inc("audit_rows_written")


def get_snapshot() -> Dict[str, Any]:
    with _lock:
        snap = dict(_counters)
    req = snap.get("nl2sql_requests", 0) or 0
    tool_att = snap.get("forced_tool_attempts", 0) or 0
    tool_ok = snap.get("forced_tool_success", 0) or 0
    lanes = (
        snap.get("retrieval_empty_terminology", 0)
        + snap.get("retrieval_empty_sql_examples", 0)
        + snap.get("retrieval_empty_knowledge", 0)
    )
    nonempty = (
        snap.get("retrieval_nonempty_terminology", 0)
        + snap.get("retrieval_nonempty_sql_examples", 0)
        + snap.get("retrieval_nonempty_knowledge", 0)
    )
    snap["derived_tool_call_rate"] = (tool_ok / tool_att) if tool_att else None
    snap["derived_empty_retrieval_rate"] = (lanes / (lanes + nonempty)) if (lanes + nonempty) else None
    snap["derived_sql_block_rate"] = (
        (snap.get("sql_security_blocks", 0) + snap.get("sql_permission_blocks", 0) + snap.get("sql_schema_ast_blocks", 0))
        / req
        if req
        else None
    )
    return snap


def reset_counters() -> None:
    with _lock:
        for k in list(_counters.keys()):
            _counters[k] = 0.0
