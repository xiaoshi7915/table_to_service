# 智能问数 + 服务平台

面向数据资产「可服务化 + 可对话分析」的一站式系统：先把业务库里的表/SQL **快速封装成可调用的 REST API**，再在同一套工作台里用大模型+RAG完成 **自然语言问数 → 可执行 SQL → 可视化图表 → 归档到仪表板/沉淀为接口**。

---

## 业务视角

### 产品定位与价值

| 主线 | 解决什么问题 | 典型产出 |
|------|----------------|----------|
| **数据表转接口** | BI/报表之外，需要将稳定查询以服务形式开放给上下游系统 | 带鉴权与文档的 REST 接口、参数化 SQL、可调用的代理路径 |
| **智能问数（NL2SQL）** | 业务人员不熟 SQL，但需要自助探查指标与趋势 | 推荐问题、对话式分析、自动生成 SQL/ECharts、结果导出 |

附加能力串联两条主线：**数据探查**（结构与质量巡检类能力，服务知识库）、**大屏仪表板**（把问数或分析结果固化展示）。

### 适用角色（简化）

- **平台管理员**：用户与登录、数据源、模型与知识库配置、风控与审计相关策略（详见 `docs/ADMIN_MANUAL.md`）。
- **数据/接口开发者**：配置专家模式或图形模式接口、调试执行、查阅自动生成的接口说明。
- **业务分析人员**：使用智能问数与历史会话、导出数据、拼装个人或团队大屏。

### 核心业务对象（可读作「领域内名词」）

- **数据源**：多套 MySQL / PostgreSQL / SQLite / SQL Server / Oracle 连接；与平台自身元数据库分离。
- **接口配置**：专家模式（手写 SQL）与图形模式（选表字段生成 SQL）；经解析后对外开放为 REST。
- **问数会话 / 图表 / 仪表板**：对话过程可复用；图表可导出；看板可多页拼装。
- **知识增强**：术语表、SQL 样例、业务知识库与提示词——共同支撑 RAG 与生成质量。

---

## 技术视角

### 架构概要

前端（Vue）经 `/api` 访问 FastAPI；后端连接 **本地元数据库**（存用户、配置、会话等）与用户配置的 **多套目标库**（跑业务 SQL）；问数链路在 LangChain / LangGraph 工作流中完成 schema 摄取、向量/关键词混合检索与安全校验后调用 LLM，可选 Redis 做缓存。

```mermaid
flowchart LR
  subgraph client [前端]
    UI[Vue3 + Element Plus]
  end
  subgraph api [后端 FastAPI]
    R1[认证与配置 API]
    R2[接口执行与文档]
    R3[问数 NL2SQL + RAG]
    R4[探查 / 导出]
  end
  subgraph data [数据层]
    META[(本地 MySQL/PG 元数据)]
    SRC[(多套目标数据源)]
    VECT[(PostgreSQL pgvector 可选)]
    CACHE[(Redis 可选)]
  end
  UI -->|JWT /api/v1| R1
  UI --> R2
  UI --> R3
  UI --> R4
  R1 --> META
  R2 --> META
  R2 --> SRC
  R3 --> META
  R3 --> SRC
  R3 --> VECT
  R3 --> CACHE
```

更细的分层与检索流程见 [docs/TECHNICAL_ARCHITECTURE.md](docs/TECHNICAL_ARCHITECTURE.md) 与 [docs/SQL_METADATA_RETRIEVAL_FLOW.md](docs/SQL_METADATA_RETRIEVAL_FLOW.md)。

### 前端技术栈

- **Vue 3**、**Vue Router**、**Pinia**、**Element Plus**
- **Vite** 构建（代码分割：`vue-vendor` / Element Plus / ECharts 等分包）
- **ECharts** 图表、**Axios** 请求（统一 `baseURL: /api/v1`）

说明：仓库内页面与路由为 **JavaScript（`.vue` + `.js`）**。

### 后端技术栈

- **Python 3.11+**、**FastAPI**、**Pydantic v2**
- **SQLAlchemy / SQLModel**、**Alembic**（演进迁移与 `app.core.migrations` 启动自检）
- 目标库连接器：**PyMySQL**、**psycopg2**、**pyodbc** 等（按库类型）
- 安全与治理：**JWT**（python-jose）、**bcrypt / passlib**、**slowapi** 限流、SQL 解析与校验（**sqlparse**、**sqlglot**）
- 问数链路：**LangChain**、**LangGraph**；向量相关 **pgvector**、**sentence-transformers**；**rank_bm25** 等混合检索组件
- 可选 **Redis** 缓存（见 `backend/app/core/config.py`）

### LLM 接入

后端在 `backend/app/core/llm/` 中按厂商拆分客户端并通过工厂组装，适配 OpenAI 兼容及部分国内接口（如通义、DeepSeek、Kimi、GLM 等），具体以环境与「AI 模型配置」为准；详见 [docs/AI_MODEL_CONFIG.md](docs/AI_MODEL_CONFIG.md)。

### 后端 API 路由模块（`backend/app/api/v1/`）

| 模块 | 职责 |
|------|------|
| `auth` | 登录与 JWT |
| `database_configs` / `table_configs` | 数据源与表/SQL 元数据侧配置 |
| `interface_configs` / `interface_executor` / `interface_proxy` | 接口定义、试运行、动态代理挂载 |
| `api_docs` | 聚合生成的接口文档数据 |
| `ai_models` / `terminologies` / `sql_examples` / `prompts` / `knowledge` | 问数相关模型与知识 |
| `chat` / `chat_schema` / `chat_recommendations` / `chat_export` | 对话、schema 辅助、推荐、导出 |
| `dashboards` | 仪表板 CRUD 与渲染数据 |
| `probe_tasks` / `probe_results` / `probe_export` | 数据探查任务与结果导出 |

路由注册顺序见下列代码引用。

```177:199:backend/app/main.py
# 注册路由
# 注意：interface_proxy 必须最后注册，因为它使用通配符路径
app.include_router(auth.router)
app.include_router(database_configs.router)
app.include_router(table_configs.router)
app.include_router(api_docs.router)
app.include_router(interface_configs.router)
app.include_router(interface_executor.router)
# 智能问数功能API
app.include_router(ai_models.router)  # AI模型配置
app.include_router(terminologies.router)  # 术语库
app.include_router(sql_examples.router)  # SQL示例库
app.include_router(prompts.router)  # 自定义提示词
app.include_router(knowledge.router)  # 业务知识库
app.include_router(chat.router)  # 对话API
app.include_router(chat_schema.router)  # 对话Schema API
app.include_router(chat_recommendations.router)  # 对话推荐API
app.include_router(chat_export.router)  # 对话导出API
app.include_router(dashboards.router)  # 仪表板API
app.include_router(probe_tasks.router)  # 探查任务API
app.include_router(probe_results.router)  # 探查结果API
app.include_router(probe_export.router)  # 探查结果导出API
app.include_router(interface_proxy.router)  # 动态接口代理，必须最后注册
```

### 前端页面与路由（与菜单对应）

路由定义于 `frontend/src/router/index.js`，主要包括：工作台 `Dashboard`、数据源 `DatabaseConfig`、接口清单/配置 `InterfaceList`/`InterfaceConfig`、API 文档 `ApiDocs`、问数 `Chat`/历史 `ChatHistory`、模型与术语等配置页、`DashboardList`/`DashboardView`/`DashboardEdit`、`DataProbe`/探查结果等。

---

## 仓库结构（精简）

```
table_to_service/
├── backend/                 # FastAPI 应用
│   ├── app/
│   │   ├── main.py          # 应用入口与路由挂载
│   │   ├── api/v1/          # REST 路由
│   │   ├── core/             # 配置、数据库、RAG、探查、限流等
│   │   └── models.py         # 数据模型
│   ├── scripts/              # 初始化与辅助脚本
│   ├── migrations/           # 一次性/历史迁移脚本
│   └── requirements.txt
├── frontend/                 # Vue 3  SPA
│   ├── src/views/           # 页面
│   ├── src/api/             # 按域划分的接口封装
│   └── vite.config.js       # 开发端口、/api 代理
├── docs/                     # 用户与技术文档（见文末索引）
├── docker-compose.yml       # API + MySQL 示例编排
├── Dockerfile               # 仅后端镜像（构建见 compose）
├── service_manager.sh / s    # 本机进程启停封装
└── README.md
```

---

## 环境要求

- **Python** 3.11+
- **Node.js** 16+（推荐 18+）
- **MySQL 8.0+** 或 **PostgreSQL**（作为**平台本地元数据库** `LOCAL_DB_*`）
- 可选：**Redis**、带 **pgvector** 的 **PostgreSQL**（问数向量检索增强时使用）

---

## 快速开始（本地）

### 1. 获取代码与环境变量

```bash
git clone https://github.com/xiaoshi7915/table_to_service.git
cd table_to_service
```

在 **`backend/` 目录或项目根目录** 放置 `.env`（应用会按该顺序加载），必填项与安全项请参考 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)。仓库若未附带 `.env.example`，请以部署文档中的变量说明为准。

### 2. 后端（虚拟环境 + 依赖）

```bash
cd backend
python3 -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
# 若使用 uv：`uv pip install -r requirements.txt`
```

初始化管理员账号（脚本以仓库内为准，常见为）：

```bash
python scripts/create_admin.py
```

### 3. 前端

```bash
cd ../frontend
npm install
```

### 4. 启动

**方式 A：脚本（若已适配本机路径）**

```bash
cd ..
./s start      # 启动
./s stop
./s restart
./s status
```

说明详见 [服务管理说明.md](服务管理说明.md)。

**方式 B：手动**

- 后端：`cd backend && source venv/bin/activate && python -m uvicorn app.main:app --host 0.0.0.0 --port <端口>`
- 前端：`cd frontend && npm run dev`

默认情况下，前端开发服务器在 **`http://localhost:3003`**，并通过 Vite 将 **`/api` 代理到 `http://localhost:8300`**（可在 `frontend/vite.config.js` 修改）。后端默认监听端口见环境变量 **`API_HOST` / `API_PORT`/`PORT`**（`backend/app/core/config.py`）。

### Docker Compose（后端 + MySQL 示例）

```bash
docker compose up -d --build
```

Compose 中将 API 暴露在 **8000**（见 `docker-compose.yml`），需自备与容器内后端一致的 `.env` 挂载与数据库口令；生产环境的 Nginx、HTTPS、前后端拆分部署仍以 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) 为准。

---

## 使用流程（产品与操作）

1. **登录**：默认账号请以初始化脚本输出或管理员文档为准；**首次登录务必修改默认密码**。  
2. **配置数据源**：在「数据源配置」中添加目标库连接。  
3. **创建接口**：在「数据表转接口」中使用专家模式或图形模式生成接口，并在「接口清单 / API 文档」中调试与分发。  
4. **启用智能问数**：在「AI 模型 / 术语 / SQL 示例 / 知识库 / 提示词」中完成配置后，进入「智能问数」会话；可导出、加入仪表板或由问数结果生成服务模式（以当前版本 UI 为准）。  
5. **数据探查**（可选）：使用探查模块了解结构或质量问题，其结果可反哺知识沉淀。

图文版步骤见 [docs/USER_MANUAL.md](docs/USER_MANUAL.md)。

---

## 安全与合规（摘要）

- SQL 注入防护：参数化、标识符转义、关键字与语义校验（设计与实现说明见技术架构文档及接口层校验代码）。  
- 认证：JWT；敏感配置与连接串不落日志（见 `log_sanitizer` 等模块）。  
- 治理：限流、可选 IP 策略、审计、数据脱敏等（能力随版本以实际配置页为准）。

---

## 观测与排障（问数）

问数链路基线与进程内指标说明见 [docs/NL2SQL_BASELINE.md](docs/NL2SQL_BASELINE.md)；登录态下可查阅 `GET /api/v1/chat/nl2sql-metrics`（以当前 OpenAPI `/docs` 为准）。

---

## 文档索引

| 文档 | 内容 |
|------|------|
| [docs/USER_MANUAL.md](docs/USER_MANUAL.md) | 最终用户操作 |
| [docs/ADMIN_MANUAL.md](docs/ADMIN_MANUAL.md) | 管理与配置 |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | 部署拓扑与变量 |
| [docs/TECHNICAL_ARCHITECTURE.md](docs/TECHNICAL_ARCHITECTURE.md) | 架构与组件 |
| [docs/SQL_METADATA_RETRIEVAL_FLOW.md](docs/SQL_METADATA_RETRIEVAL_FLOW.md) | 元数据与检索流程 |
| [docs/AI_MODEL_CONFIG.md](docs/AI_MODEL_CONFIG.md) | 模型与密钥配置 |
| [docs/NGINX_SSL_CONFIG.md](docs/NGINX_SSL_CONFIG.md) | Nginx / SSL 示例 |
| 在线 OpenAPI | 后端 `/docs`、`/redoc`（需先启动后端） |

---

## 贡献与许可

欢迎提交 Issue 与 Pull Request。

**License:** MIT  

**作者:** mr stone  

Copyright © 2026 mr stone
