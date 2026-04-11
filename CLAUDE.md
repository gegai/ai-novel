# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

**墨写 NovelAI** — AI 辅助小说创作平台，FastAPI + React 前后端分离，单管理员账号，JWT 认证。核心学习目标是 LangChain Agent 技术栈（LCEL Chain、RAG、Function Call、Tool Calling）。

## 常用命令

```bash
# 后端
cd backend
pip install -e ".[dev]"
uvicorn app.main:app --reload        # http://localhost:8000，API 文档 /api/docs
pytest tests/ -v                     # 全部测试
pytest tests/unit/test_rag_service.py -v  # 单个测试文件

# 前端
cd frontend
npm install
npm run dev      # http://localhost:5173
npm run build    # tsc + vite build
npm run lint
npm run test     # vitest
npm run test:ui  # vitest with UI

# Docker（推荐，一键启动）
cp backend/.env.example .env   # 填入 OPENAI_API_KEY 和 ADMIN_PASSWORD
docker compose up --build
```

## 架构分层

### 后端（严格单向依赖）

```
API 路由 (app/api/v1/) → Service (app/services/) → Repository (app/repositories/) → Model (app/models/)
```

- **路由层**：只做参数接收、权限校验、调用 Service/Repo、返回结果。禁止在路由中写业务逻辑。
- **依赖注入**：所有路由的 `Depends` 必须从 `app/api/deps.py` import，禁止在路由文件中直接 import DB 或 Service。
- **Repository 层**：继承 `BaseRepository[M, C, U]`（泛型 CRUD：get/list/create/update/delete）。特殊查询作为额外方法添加。
- **模型层**：所有 SQLModel 定义集中在 `app/models/__init__.py`（14 张表）。命名约定：`XxxBase`（共享字段）/ `Xxx`（表，含 `table=True`）/ `XxxCreate` / `XxxUpdate` / `XxxRead`。

### AI 服务层（`app/services/ai/`）

`LangChainService` 是唯一 AI 入口，封装四种调用模式：

| 方法 | 说明 |
|---|---|
| `generate(prompt)` | LCEL 非流式：`llm \| StrOutputParser` |
| `stream(prompt)` | 流式，返回 `AsyncGenerator[str]`，用于 SSE |
| `generate_structured(prompt, Schema)` | Function Call，返回 Pydantic 实例 |
| `run_with_tools(prompt, tools)` | ReAct Agent，`AgentExecutor` 多轮工具调用 |
| `stream_with_tools(prompt, tools)` | 带工具的流式生成 |

每次请求从 `AdminConfig` 单行表读取 AI 配置构建 `LangChainService`：
```python
config = await admin_repo.get()
ai = LangChainService(provider=config.ai_provider, model=config.ai_model, api_key=config.ai_api_key, ...)
```

**LangChain Tools**（`app/services/ai/skills/__init__.py`）：
- `GenerateOutlineTool(ai_service, outline_repo, project_repo)` — 生成/续写大纲
- `AnalyzeChapterTool(ai_service, chapter_repo, foreshadow_repo)` — 章节剧情分析（结构化输出）
- `SearchMemoryTool(memory_service)` — RAG 语义检索
- `GetCharactersTool(character_repo)` — 获取角色信息

Tool 依赖通过构造函数注入，使用 `object.__setattr__` 绕过 Pydantic 只读限制。

### 章节生成流水线（`app/services/chapter/`）

`ChapterGenerationService.generate_stream()` 执行步骤：
1. 加载章节和项目
2. `build_chapter_context()` 构建 RTCO 上下文：P0（大纲 + 上章末500字衔接锚点）、P1（角色档案）、P2（RAG 记忆检索相关度>0.6 + 未回收伏笔提醒）
3. 选择模板：`chapter_generation`（one-to-many 模式）或 `chapter_generation_simple`（one-to-one 模式）
4. 流式 LLM 输出，每 200 字更新一次进度
5. 保存章节内容，异步触发 `_analyze_in_background()`（分析完成后同步伏笔表 + 写入 ChromaDB）

**SSE 事件格式**（前后端统一约定）：
```
data: {"type":"progress","message":"...","progress":20}
data: {"type":"chunk","content":"生成的文字"}
data: {"type":"done","value":3200}
data: {"type":"error","message":"..."}
```

### RAG 记忆系统（`app/services/memory/rag_service.py`）

- ChromaDB（持久化）存向量，SQLite `story_memories` 表存元数据，双写保持同步
- 每个项目对应一个 ChromaDB collection，命名 `project_{id[:8]}`
- embedding 模型（`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`，约 400MB）通过 `@lru_cache` 全局单例加载
- `rag_service = RAGService()` 模块级全局单例，避免重复加载模型
- 相似度计算：余弦距离转换为 `score = 1 - distance/2`，默认过滤 `score < 0.6`

### Prompt 模板系统（`app/prompts/`）

- Jinja2 `.jinja2` 文件，通过 `prompt_loader.render(key, **kwargs)` 渲染
- `prompt_loader` 全局单例（`loader.py`），支持读写（前端 Prompt 编辑器可实时修改模板文件）
- **新增模板**需同时在 `loader.py` 的 `TEMPLATE_META` 字典中注册元数据（name/category/variables）

### 前端（`frontend/src/`）

- **Feature-based 结构**：每个功能模块在 `features/<name>/` 下，含页面组件 + CSS Module
- **API 调用**：统一通过 `api/client.ts` 的 `apiFetch<T>` 和 `apiStream<T>`，不直接使用 fetch
- **认证 Token**：`client.ts` 自动从 `localStorage['auth']` 读取 Zustand 持久化 token，登录请求用 `FormData`，其余用 JSON
- **SSE 接收**：
  ```typescript
  for await (const event of apiStream<SseEvent>('/chapters/xxx/generate')) {
    if (event.type === 'chunk') setContent(prev => prev + event.content)
    if (event.type === 'done')  setWordCount(event.value)
  }
  ```
- **CSS**：每个组件同名 `.module.css`，颜色使用 CSS 变量（`var(--accent)`），不硬编码。暗色模式通过 `document.documentElement.setAttribute('data-theme', 'dark')` 触发

## 当前待完善的功能

以下功能数据模型和 Repository 均已存在，**后端路由或前端页面尚未实现**：

| 功能 | 后端状态 | 前端状态 |
|---|---|---|
| 写作风格管理 | 缺 `app/api/v1/writing_styles.py` | 缺 `features/styles/` |
| 职业体系 | 缺 `app/api/v1/careers.py` | 缺 `features/careers/` |
| MCP 插件管理 | 缺 `app/api/v1/mcp.py` | 缺 `features/mcp/` |
| 章节分析结果展示 | API 已有 `GET /chapters/{id}/analysis` | 缺 `features/analysis/` |
| 向导式创作流程 | 各 API 已有，缺串联逻辑 | 缺 `features/wizard/` |

`ProjectDetailLayout.tsx` 中上述路由目前用 `PlaceholderPage` 占位。

## 常见开发任务

### 新增后端路由模块（以写作风格为例）

1. 参考 `projects.py` 创建 `backend/app/api/v1/writing_styles.py`
2. 在 `backend/app/main.py` 中注册路由（`WritingStyleRepository` 和 `StyleRepoDep` 在 `repositories/__init__.py` 和 `deps.py` 中已有）

### 新增前端页面

1. 创建 `frontend/src/features/<name>/<Page>.tsx` 和对应 `.module.css`
2. 在 `ProjectDetailLayout.tsx` 中将 `PlaceholderPage` 替换为新页面，并在 `NAV_ITEMS` 中添加导航项

### 新增 LangChain Tool

在 `app/services/ai/skills/__init__.py` 中参考已有 Tool 实现，构造函数注入依赖用 `object.__setattr__`，只实现 `_arun`（异步版本），`_run` 抛 `NotImplementedError`。

## 数据持久化路径

| 数据 | 路径 |
|---|---|
| SQLite 数据库 | `backend/data/novel_ai.db` |
| ChromaDB 向量库 | `backend/data/chroma/` |
| Embedding 模型缓存 | `backend/data/embedding/` |
