# 智能问数链路基线与指标（冻结说明）

本文描述当前后端问数主路径、关键采集点与进程内指标定义，便于与改造方案对照与回归对比。

## 主路径（冻结基线）

1. **入口**：`POST /api/v1/chat/sessions/{session_id}/messages`（`backend/app/api/v1/chat.py`）。
2. **意图网关**（可配置 `NL2SQL_INTENT_GATE_ENABLED`）：非数据类极短问候等直接返回引导语，不进入 RAG。
3. **问题改写**：`QuestionRewriter`（规则引擎）。
4. **检索**：术语 / SQL 示例 / 业务知识三路；有 pgvector 时用混合检索，否则 **BM25 降级**，不再被空检索器整体覆盖。
5. **RAG 工作流**：`RAGWorkflow`（`rag_workflow.py`）加载 Schema、合并上下文、生成 SQL、**AST 表字段校验**、执行 SQL。
6. **强制工具**（可配置 `NL2SQL_FORCE_TOOL_ENABLED`，且仅对 OpenAI 兼容客户端如 DeepSeek/Kimi）：优先 `query_database` 工具 + `tool_choice`；失败则 **JSON 兜底** 再回落到原 LangChain 文本生成。
7. **执行与合规**：`SQLExecutor` — 安全关键字门禁、**会话已选表表级权限**、审计表 `nl2sql_audit_logs` 落库（在提供 `audit_db` 时）。

## 关键指标（进程内）

由 `app/core/nl2sql_metrics.py` 维护，可通过 `GET /api/v1/chat/nl2sql-metrics` 查看快照（需登录）。

| 指标键 | 含义 |
|--------|------|
| `nl2sql_requests` | 进入完整问数主流程的请求次数（意图通过后、改写后计数） |
| `data_intent_passed` / `non_data_intent_short_circuit` | 意图网关通过 / 短路次数 |
| `forced_tool_attempts` / `forced_tool_success` / `forced_tool_fallback_json` / `forced_tool_missing` | 强制工具路径尝试与结果 |
| `retrieval_empty_*` / `retrieval_nonempty_*` | 三路检索各 lane 是否为空文档（单次请求各记一次） |
| `sql_security_blocks` | 安全规则拦截（如非 SELECT、危险关键字） |
| `sql_permission_blocks` | 表级权限拦截（引用未勾选表） |
| `sql_schema_ast_blocks` | sqlglot Schema 校验失败 |
| `sql_executions_success` / `sql_executions_failed` | 执行成功 / 失败（含权限与安全提前返回） |
| `audit_rows_written` | 审计表写入条数 |
| **派生** `derived_tool_call_rate` | `forced_tool_success / forced_tool_attempts` |
| **派生** `derived_empty_retrieval_rate` | 空检索 lane 次数 / 总 lane 次数 |
| **派生** `derived_sql_block_rate` | 各类拦截之和 / `nl2sql_requests` |

> 说明：指标为**进程内内存计数**，重启归零；生产环境可配合外部监控系统定期拉取 `/nl2sql-metrics`。

## 证据链

RAG 轨迹写入 `ChatMessage.rag_metadata`（JSON），接口返回 `evidence_chain` 字段；前端对话页可展开「检索与工具证据链」查看。
