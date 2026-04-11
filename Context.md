# NovelAI 项目上下文文档

> 将此文件交给 AI 助手（Claude / Copilot / Cursor 等），它就能完整了解项目状态，直接继续开发。
> 建议放在项目根目录：`novel-ai/CONTEXT.md`

---

## 一、项目概述

**项目名称**：墨写 NovelAI  
**定位**：AI 辅助小说创作平台，前后端分离，单管理员账号  
**核心学习目标**：LangChain Agent 技术栈（LCEL Chain、RAG、Function Call、Tool Calling、MCP）

### 技术栈

| 层 | 技术 |
|---|---|
| 后端框架 | FastAPI 0.121 + uvicorn |
| 数据库 | SQLModel + SQLite + aiosqlite |
| 迁移 | 无 Alembic（SQLModel 直接 create_all） |
| AI | LangChain 0.2（LCEL、Tool Calling、RAG） |
| 向量库 | ChromaDB + sentence-transformers |
| Prompt | Jinja2 模板文件（.jinja2） |
| 认证 | JWT Bearer token，单管理员 |
| 前端框架 | React 18 + TypeScript strict |
| 构建 | Vite 6 |
| UI | Ant Design 5（少量，主要自写 CSS Module） |
| 状态管理 | Zustand 5（含 persist） |
| 流式通信 | 自实现 SSE（fetch + ReadableStream） |
| 部署 | Docker Compose（前端 Nginx + 后端 FastAPI） |

---

## 二、项目目录结构（完整）

```
novel-ai/
├── README.md
├── .gitignore
├── docker-compose.yml              ← postgres服务 + app服务
│
├── backend/
│   ├── .env.example                ← 复制为 .env 后填入 API Key
│   ├── pyproject.toml              ← 依赖定义（pip install -e ".[dev]"）
│   ├── Dockerfile
│   │
│   ├── app/
│   │   ├── main.py                 ← FastAPI 入口，lifespan 建表+建管理员
│   │   ├── __init__.py
│   │   │
│   │   ├── core/
│   │   │   ├── config.py           ← pydantic-settings，从 .env 读取
│   │   │   ├── security.py         ← JWT create/decode + bcrypt
│   │   │   └── database.py         ← SQLModel 引擎 + get_session()
│   │   │
│   │   ├── models/
│   │   │   └── __init__.py         ← 所有表定义在这一个文件里（12张表）
│   │   │                             AdminConfig, Project, Outline, Chapter,
│   │   │                             Character, Career, CharacterCareer,
│   │   │                             CharacterRelationship, Foreshadow,
│   │   │                             StoryMemory, PlotAnalysis, WritingStyle,
│   │   │                             MCPPlugin, BatchGenerationTask
│   │   │
│   │   ├── repositories/
│   │   │   ├── base.py             ← 泛型 BaseRepository[M,C,U]：get/list/create/update/delete
│   │   │   └── __init__.py         ← 所有具体 Repository：
│   │   │                             AdminConfigRepository（单行表，upsert）
│   │   │                             ProjectRepository, OutlineRepository,
│   │   │                             ChapterRepository, CharacterRepository,
│   │   │                             ForeshadowRepository, StoryMemoryRepository,
│   │   │                             PlotAnalysisRepository, WritingStyleRepository,
│   │   │                             MCPPluginRepository, BatchTaskRepository
│   │   │
│   │   ├── api/
│   │   │   ├── deps.py             ← 【唯一依赖注入入口】所有 Depends 从这里 import
│   │   │   │                         SessionDep, CurrentUser（JWT验证）
│   │   │   │                         ProjectRepoDep, ChapterRepoDep, ...等所有 Annotated 别名
│   │   │   └── v1/
│   │   │       ├── auth.py         ← POST /auth/login, GET /auth/me, POST /auth/change-password
│   │   │       │                     + ensure_admin_exists()（lifespan 调用）
│   │   │       ├── projects.py     ← CRUD: GET/POST /projects, GET/PATCH/DELETE /projects/{id}
│   │   │       ├── outlines.py     ← CRUD + POST /outlines/generate（SSE）
│   │   │       │                     + POST /outlines/{id}/expand（展开为多章，SSE）
│   │   │       │                     + POST /outlines/reorder（批量排序）
│   │   │       ├── chapters.py     ← CRUD + POST /{id}/generate（SSE）
│   │   │       │                     + POST /{id}/analyze
│   │   │       │                     + POST /batch/start, GET /batch/{id}/stream（SSE）
│   │   │       │                     + POST /batch/{id}/cancel
│   │   │       ├── characters.py   ← CRUD + POST /characters/generate（SSE）
│   │   │       │                     + POST /characters/relationships
│   │   │       │                     + GET /characters/project/{id}/relationships
│   │   │       ├── foreshadows.py  ← CRUD + POST /{id}/resolve（标记已回收）
│   │   │       ├── careers.py      ← CRUD: GET/POST /careers, GET/PATCH/DELETE /careers/{id}
│   │   │       ├── mcp.py          ← CRUD: GET/POST /mcp, GET/PATCH/DELETE /mcp/{id}
│   │   │       ├── inspiration.py  ← POST /inspiration/generate-options（步骤选项生成，带重试）
│   │   │       │                     POST /inspiration/refine-options（根据反馈重新生成）
│   │   │       │                     POST /inspiration/quick-generate（智能补全缺失字段）
│   │   │       ├── prompts.py      ← GET /prompts, GET/PUT /prompts/{key}
│   │   │       └── settings.py     ← GET/PATCH /settings/ai, POST /settings/ai/test
│   │   │
│   │   ├── services/
│   │   │   ├── ai/
│   │   │   │   ├── langchain_service.py   ← 核心 AI 服务
│   │   │   │   │   LangChainService(provider, model, api_key, ...)
│   │   │   │   │   .generate(prompt)              → str（非流式）
│   │   │   │   │   .stream(prompt)                → AsyncGenerator[str]（流式）
│   │   │   │   │   .generate_structured(prompt, Schema) → Schema实例（Function Call）
│   │   │   │   │   .run_with_tools(prompt, tools)  → str（ReAct Agent）
│   │   │   │   │   .stream_with_tools(prompt, tools) → AsyncGenerator[str]
│   │   │   │   │
│   │   │   │   └── skills/
│   │   │   │       └── __init__.py        ← 4 个细粒度 LangChain Tool：
│   │   │   │           GenerateOutlineTool(ai_service, outline_repo, project_repo)
│   │   │   │           AnalyzeChapterTool(ai_service, chapter_repo, foreshadow_repo)
│   │   │   │           SearchMemoryTool(memory_service)
│   │   │   │           GetCharactersTool(character_repo)
│   │   │   │
│   │   │   ├── chapter/
│   │   │   │   ├── context.py      ← RTCO 上下文构建
│   │   │   │   │   build_chapter_context(chapter, project, session, rag_service) → ChapterContext
│   │   │   │   │   P0层：大纲 + 衔接锚点500字 + 上章摘要
│   │   │   │   │   P1层：角色完整档案
│   │   │   │   │   P2层：RAG记忆检索(相关度>0.6) + 未回收伏笔提醒
│   │   │   │   │
│   │   │   │   └── generator.py    ← ChapterGenerationService(session, ai, rag)
│   │   │   │       .generate_stream(chapter_id, target_word_count) → SSE AsyncGenerator
│   │   │   │       .analyze_chapter(chapter_id) → JSON str
│   │   │   │       .batch_generate(task_id) → SSE AsyncGenerator
│   │   │   │       内部 SSE 格式：_sse_progress/_sse_chunk/_sse_done/_sse_error
│   │   │   │
│   │   │   └── memory/
│   │   │       └── rag_service.py  ← RAGService（单例 rag_service）
│   │   │           .add_memory(project_id, memory_id, content, memory_type, ...)
│   │   │           .batch_add_memories(project_id, memories: list[dict])
│   │   │           .search(query, project_id, top_k=5, min_score=0.6) → list[MemorySearchResult]
│   │   │           .delete_chapter_memories(project_id, chapter_id)
│   │   │           .delete_project_memories(project_id)
│   │   │
│   │   └── prompts/
│   │       ├── loader.py           ← PromptLoader（全局单例 prompt_loader）
│   │       │   .render(key, **kwargs) → str
│   │       │   .get_content(key) → str（读文件）
│   │       │   .save_content(key, content)（写文件）
│   │       │   .list_templates() → list[TemplateInfo]
│   │       │   TEMPLATE_META 字典定义所有模板的名称/分类/变量说明
│   │       │
│   │       ├── world_building.jinja2
│   │       ├── outline_create.jinja2
│   │       ├── chapter_generation.jinja2       ← 1:N 模式，含 P0/P1/P2 分层
│   │       ├── chapter_generation_simple.jinja2 ← 1:1 模式
│   │       ├── chapter_regeneration.jinja2
│   │       ├── characters_batch.jinja2
│   │       ├── single_character.jinja2
│   │       ├── plot_analysis.jinja2            ← Function Call 结构化输出
│   │       ├── career_system.jinja2
│   │       ├── inspiration_title.jinja2
│   │       ├── inspiration_description.jinja2
│   │       ├── inspiration_theme.jinja2
│   │       ├── inspiration_genre.jinja2
│   │       └── inspiration_quick_complete.jinja2
│   │
│   └── tests/
│       ├── conftest.py             ← pytest fixtures：session（内存DB）、client、auth_client
│       │                             sample_project_data, sample_chapter_data
│       ├── unit/
│       │   ├── test_security.py    ← JWT、密码哈希测试
│       │   ├── test_prompt_loader.py
│       │   └── test_rag_service.py
│       └── integration/
│           ├── test_api.py         ← 认证 + 项目 API 完整流程测试
│           └── test_chapters_prompts.py
│
└── frontend/
    ├── index.html
    ├── package.json
    ├── tsconfig.json               ← strict: true
    ├── vite.config.ts              ← 路径别名 @/ → src/，/api 代理到 :8000
    ├── vitest.config.ts
    ├── Dockerfile
    ├── nginx.conf                  ← SPA路由 + /api 反向代理 + SSE 超时300s
    │
    └── src/
        ├── main.tsx                ← React 入口，挂载 <AppRouter>
        ├── styles/
        │   └── globals.css         ← 设计 Token（CSS变量）
        │       --paper/--paper-warm/--paper-deep（宣纸色）
        │       --ink/--ink-80/--ink-60/--ink-30/--ink-12（墨色）
        │       --accent（朱砂红 #c4523a）
        │       --gold（琥珀金 #b8922a）
        │       --font-serif/--font-sans/--font-mono
        │       [data-theme="dark"] 覆盖所有颜色变量
        │
        ├── api/
        │   └── client.ts           ← apiFetch<T>(path, options)（JSON请求，自动带token）
        │                             apiStream<T>(path, body)（SSE，AsyncGenerator）
        │                             ApiError extends Error（含 status）
        │
        ├── app/
        │   ├── Router.tsx          ← BrowserRouter，/login 公开，/* 受保护 → AppLayout
        │   ├── AppLayout.tsx       ← 顶部Nav（作品/灵感/Prompt/设置）+ 路由出口
        │   └── AppLayout.module.css
        │
        └── features/
            ├── auth/
            │   ├── store.ts        ← useAuthStore（Zustand + persist）
            │   │   .token, .user
            │   │   .login(username, password)  ← POST /auth/login（form-data）
            │   │   .logout()
            │   │   .isAuthenticated()
            │   ├── LoginPage.tsx
            │   └── LoginPage.module.css
            │
            ├── projects/
            │   ├── ProjectListPage.tsx      ← 项目卡片网格，点击进入详情
            │   ├── ProjectListPage.module.css
            │   ├── ProjectDetailLayout.tsx  ← 项目内侧边栏 + 嵌套路由
            │   │   已连接真实页面：chapters/outline/writing-styles/characters/careers/world/foreshadows/analysis
            │   ├── ProjectDetailLayout.module.css
            │   ├── WorldSettingPage.tsx
            │   └── WorldSettingPage.module.css
            │
            ├── chapters/
            │   ├── ChaptersPage.tsx         ← 左列表 + 右详情，SSE流式生成
            │   └── ChaptersPage.module.css
            │
            ├── characters/
            │   ├── CharactersPage.tsx       ← 角色卡片 + 详情/编辑表单 + AI批量生成
            │   └── CharactersPage.module.css
            │
            ├── outline/
            │   ├── OutlinePage.tsx          ← 大纲列表 + AI生成 + 展开为章节
            │   └── OutlinePage.module.css
            │
            ├── foreshadows/
            │   ├── ForeshadowsPage.tsx      ← 三栏看板（planted/planned/resolved）
            │   └── ForeshadowsPage.module.css
            │
            ├── writing-styles/
            │   ├── WritingStylesPage.tsx    ← 列表 + 创建/编辑 + 系统预设初始化
            │   └── WritingStylesPage.module.css
            │
            ├── careers/
            │   ├── CareersPage.tsx          ← 主职/副职分组 + 阶段编辑器
            │   └── CareersPage.module.css
            │
            ├── analysis/
            │   ├── AnalysisPage.tsx         ← 章节列表 + 触发分析 + 结果展示
            │   └── AnalysisPage.module.css
            │
            ├── inspiration/
            │   ├── InspirationPage.tsx      ← 对话式向导（idea→title→desc→theme→genre→perspective→mode→confirm）
            │   │                              localStorage缓存(24h)、多步AI生成、反馈重新生成、创建项目
            │   └── InspirationPage.module.css
            │
            ├── prompts/
            │   ├── PromptEditor.tsx         ← 模板列表 + 编辑器 + 语法高亮 + 变量插入
            │   └── PromptEditor.module.css
            │
            └── settings/
                ├── SettingsPage.tsx         ← AI配置（provider/model/key/temperature）
                └── SettingsPage.module.css
```

---

## 三、关键设计约定

### 后端

**1. 依赖注入**
所有路由的依赖必须从 `app.api.deps` import，禁止在路由文件中直接 import 数据库或服务：
```python
from app.api.deps import CurrentUser, ProjectRepoDep, SessionDep

@router.get("/{id}")
async def get_project(id: str, _: CurrentUser, repo: ProjectRepoDep) -> ProjectRead:
    ...
```

**2. 路由层职责**
路由文件只做：参数接收 → 权限校验 → 调用 Repository/Service → 返回结果。
业务逻辑一律放 Service，数据库操作一律放 Repository。

**3. SSE 格式**
所有流式接口使用统一的 JSON 事件格式（`generator.py` 中的辅助函数）：
```python
data: {"type":"progress","message":"...","progress":20}
data: {"type":"chunk","content":"生成的文字"}
data: {"type":"done","value":3200}
data: {"type":"error","message":"..."}
```

**4. Prompt 模板**
模板存 `.jinja2` 文件，通过 `prompt_loader.render(key, **kwargs)` 调用。
新增模板需同时在 `loader.py` 的 `TEMPLATE_META` 中注册元数据。

**5. AI 服务构建**
所有需要调用 AI 的路由，从 `AdminConfig` 读取配置构建 `LangChainService`：
```python
config = await admin_repo.get()
ai = LangChainService(provider=config.ai_provider, model=config.ai_model, api_key=config.ai_api_key, ...)
```

### 前端

**1. API 调用**
所有 HTTP 请求通过 `@/api/client.ts` 的 `apiFetch` 和 `apiStream`，不直接用 fetch/axios。

**2. 认证 Token**
`client.ts` 自动从 `localStorage['auth']` 读取 Zustand 持久化的 token，注入 `Authorization: Bearer <token>`。
登录表单用 `form-data`（`FormData` 对象），其余用 JSON。

**3. CSS Module**
每个组件有同名 `.module.css`，类名直接用 CSS 变量（`var(--accent)`），不硬编码颜色。
暗色模式通过 `document.documentElement.setAttribute('data-theme', 'dark')` 触发。

**4. SSE 接收**
```typescript
for await (const event of apiStream<SseEvent>('/chapters/xxx/generate')) {
  if (event.type === 'chunk') setContent(prev => prev + event.content)
  if (event.type === 'done')  setWordCount(event.value)
}
```

---

## 四、当前完成状态

### ✅ 已完成（可直接使用）

**后端**
- 所有数据模型（12张表）
- 所有 Repository（含通用泛型基类）
- 统一依赖注入（`deps.py`）
- 认证：JWT + 单管理员 + 首次启动自动创建账号
- 项目、大纲、章节、角色、伏笔、Prompt、设置 全部 CRUD API
- AI 流式生成：章节单章生成、批量顺序生成
- 章节分析（Function Call 结构化输出）
- RAG 记忆服务（ChromaDB + embedding）
- LangChain 服务（LCEL + Function Call + Tool Calling + 流式）
- 4 个细粒度 Tool：GenerateOutlineTool、AnalyzeChapterTool、SearchMemoryTool、GetCharactersTool
- 15 个 Jinja2 Prompt 模板（含灵感模式 5 个）
- 灵感模式 API（generate-options / refine-options / quick-generate）
- Prompt 前端可读写 API
- 单元测试 + 集成测试基础结构

**前端**
- 登录页（宣纸风格）+ Zustand 认证状态
- 项目列表（卡片网格，进度条）
- 项目详情布局（侧边栏导航）
- 章节管理（列表 + SSE流式生成进度）
- 角色档案（列表 + 表单 + AI批量生成）
- 大纲页（列表 + AI生成 + 展开为章节）
- 伏笔管理（三栏看板）
- 世界观设定页
- 写作风格管理（列表 + 创建/编辑 + 系统预设初始化）
- 职业体系管理（主职/副职分组 + 阶段编辑器）
- 章节分析展示（触发分析 + hooks/伏笔/角色事件/矛盾/建议）
- 灵感创作向导（对话式步骤引导 + AI生成选项 + 反馈优化 + 缓存恢复）
- Prompt 编辑器（语法高亮 + 变量插入 + 读写文件）
- 系统设置（AI配置 + 连接测试）
- 全局 CSS Token 系统（含暗色模式）
- SSE 客户端（apiStream AsyncGenerator）

### ❌ 尚未实现

| 功能 | 优先级 | 说明 |
|---|---|---|
| Alembic 数据库迁移 | 高 | 当前用 `create_all`，生产环境需要迁移支持 |
| 章节导出（TXT/EPUB） | 低 | 新功能 |
| 向导创作 SSE 流程 | 低 | 灵感模式确认后，可选择自动触发世界观→角色→大纲的分步骤 SSE 生成流程 |

---

## 五、本地开发启动

```bash
# 1. 后端
cd backend
cp .env.example .env
# 编辑 .env，填入：
#   OPENAI_API_KEY=sk-...
#   ADMIN_PASSWORD=你的密码（默认 admin123）

pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000
# API 文档：http://localhost:8000/api/docs

# 2. 前端（新终端）
cd frontend
npm install
npm run dev
# 访问：http://localhost:5173

# 3. 运行测试
cd backend
pytest tests/ -v

# 4. Docker 一键启动
cp backend/.env.example .env  # 编辑填入 API Key
docker compose up --build
```

---

## 六、常见开发任务示例

### 新增一个后端路由模块（以写作风格为例）

1. 创建 `backend/app/api/v1/writing_styles.py`，参考 `projects.py` 结构
2. 在 `backend/app/main.py` 中注册：
   ```python
   from app.api.v1 import writing_styles
   app.include_router(writing_styles.router, prefix=PREFIX)
   ```
3. `WritingStyleRepository` 已在 `repositories/__init__.py` 中，直接用 `StyleRepoDep`

### 新增一个前端页面（以写作风格为例）

1. 创建 `frontend/src/features/styles/WritingStylesPage.tsx` 和对应 `.module.css`
2. 在 `ProjectDetailLayout.tsx` 中：
   ```tsx
   import { WritingStylesPage } from '@/features/styles/WritingStylesPage'
   // 将 PlaceholderPage 替换：
   <Route path="styles" element={<WritingStylesPage />} />
   ```
3. 在侧边栏 `NAV_ITEMS` 数组中添加导航项

### 新增 Prompt 模板

1. 在 `backend/app/prompts/` 创建 `your_template.jinja2`
2. 在 `backend/app/prompts/loader.py` 的 `TEMPLATE_META` 字典中注册：
   ```python
   "your_template": {
       "name": "模板显示名称",
       "category": "分类名",
       "variables": [
           TemplateVar("var_name", "变量说明", "示例值"),
       ],
   }
   ```

### 新增 LangChain Tool

在 `backend/app/services/ai/skills/__init__.py` 中添加：
```python
class YourToolInput(BaseModel):
    param: str = Field(description="参数说明")

class YourTool(BaseTool):
    name: str = "your_tool"
    description: str = "工具功能描述（Agent 根据此决定何时调用）"
    args_schema: Type[BaseModel] = YourToolInput
    _dependency: Any

    def __init__(self, dependency: Any) -> None:
        super().__init__()
        object.__setattr__(self, "_dependency", dependency)

    def _run(self, param: str) -> str:
        raise NotImplementedError("使用异步版本")

    async def _arun(self, param: str) -> str:
        # 实现逻辑
        return result
```

---

## 七、数据模型速查

```
AdminConfig          id="singleton"（单行）, username, hashed_password,
                     ai_provider, ai_model, ai_api_key, ai_base_url,
                     temperature, max_tokens, system_prompt

Project              id, title, description, theme, genre, target_words,
                     current_words, status, wizard_status, wizard_step,
                     outline_mode("one-to-one"/"one-to-many"),
                     world_time_period, world_location, world_atmosphere,
                     world_rules, chapter_count, character_count

Outline              id, project_id→Project, title, content, structure(JSON),
                     order_index

Chapter              id, project_id→Project, chapter_number, title,
                     content, summary, word_count, status(draft/generated/published),
                     outline_id→Outline, sub_index, expansion_plan(JSON)

Character            id, project_id→Project, name, age, gender,
                     role_type(protagonist/supporting/antagonist),
                     personality, background, appearance,
                     psychological_state(JSON), relationships(JSON),
                     is_organization

Career               id, project_id→Project, name, career_type(main/sub),
                     description, category, stages(JSON), max_stage,
                     requirements, special_abilities

CharacterCareer      id, character_id→Character, career_id→Career,
                     current_stage, notes

CharacterRelationship id, project_id→Project, source_id→Character,
                     target_id→Character, relationship_type,
                     relationship_desc, intimacy, is_bidirectional

Foreshadow           id, project_id→Project, title, content, hint_text,
                     status(planted/planned/resolved), resolution_text,
                     planted_chapter_id→Chapter, planted_chapter_number,
                     planned_resolution_chapter, is_long_term,
                     source_type(auto/manual)

StoryMemory          id, project_id→Project, chapter_id→Chapter,
                     memory_type(plot_point/character_event/world_detail/hook/foreshadow),
                     title, content, chroma_doc_id, chapter_number, importance(1-10)

PlotAnalysis         id, chapter_id→Chapter(unique), project_id→Project,
                     hooks(JSON), foreshadows_planted(JSON),
                     foreshadows_resolved(JSON), character_events(JSON),
                     contradictions(JSON), suggestions(JSON)

WritingStyle         id(int autoincrement), name, style_type(preset/custom),
                     description, prompt_content, order_index

MCPPlugin            id, plugin_name, display_name, description,
                     plugin_type(http/stdio), server_url, command,
                     args(JSON), env(JSON), headers(JSON), enabled

BatchGenerationTask  id, project_id→Project, start_chapter_number,
                     chapter_count, chapter_ids(JSON), target_word_count,
                     enable_analysis, status(pending/running/completed/failed/cancelled),
                     total_chapters, completed_chapters, failed_chapters(JSON),
                     current_chapter_id, current_chapter_number
```

---

## 八、API 端点速查

```
POST   /api/v1/auth/login                   form-data: username/password → {access_token, username}
GET    /api/v1/auth/me                       → {username, ai_provider, ai_model}
POST   /api/v1/auth/change-password         ?old_password=&new_password=

GET    /api/v1/projects                      → Project[]
POST   /api/v1/projects                      body: ProjectCreate → Project
GET    /api/v1/projects/{id}                → Project
PATCH  /api/v1/projects/{id}                body: ProjectUpdate → Project
DELETE /api/v1/projects/{id}                204

GET    /api/v1/outlines/project/{id}        → Outline[]
POST   /api/v1/outlines                     body: OutlineCreate → Outline
PATCH  /api/v1/outlines/{id}                body: OutlineUpdate → Outline
DELETE /api/v1/outlines/{id}                204
POST   /api/v1/outlines/reorder             body: [{id, order_index}]
POST   /api/v1/outlines/generate            body: {project_id, target_count} → SSE
POST   /api/v1/outlines/{id}/expand        ?target_chapters=3 → SSE

GET    /api/v1/chapters/project/{id}        → Chapter[]
POST   /api/v1/chapters                     body: ChapterCreate → Chapter
GET    /api/v1/chapters/{id}                → Chapter
PATCH  /api/v1/chapters/{id}                body: ChapterUpdate → Chapter
DELETE /api/v1/chapters/{id}                204
POST   /api/v1/chapters/{id}/generate      ?target_word_count=3000&style_id=1 → SSE
POST   /api/v1/chapters/{id}/analyze       → {hooks, foreshadows, ...}
POST   /api/v1/chapters/batch/start        body: {project_id, chapter_ids[]} → {task_id}
GET    /api/v1/chapters/batch/{id}/stream  → SSE
POST   /api/v1/chapters/batch/{id}/cancel  → {message}

GET    /api/v1/characters/project/{id}      → Character[]
POST   /api/v1/characters                   body: CharacterCreate → Character
GET    /api/v1/characters/{id}              → Character
PATCH  /api/v1/characters/{id}              body: CharacterUpdate → Character
DELETE /api/v1/characters/{id}              204
POST   /api/v1/characters/generate         body: {project_id, count} → SSE
POST   /api/v1/characters/relationships    body: RelationshipCreate → {id}
GET    /api/v1/characters/project/{id}/relationships → Relationship[]
DELETE /api/v1/characters/relationships/{id} 204

GET    /api/v1/foreshadows/project/{id}    ?status=planted → Foreshadow[]
POST   /api/v1/foreshadows                 body: ForeshadowCreate → Foreshadow
PATCH  /api/v1/foreshadows/{id}            body: ForeshadowUpdate → Foreshadow
POST   /api/v1/foreshadows/{id}/resolve    body: {resolution_text} → Foreshadow
DELETE /api/v1/foreshadows/{id}            204

GET    /api/v1/careers/project/{id}        → Career[]
POST   /api/v1/careers                     body: CareerCreate → Career
GET    /api/v1/careers/{id}                → Career
PATCH  /api/v1/careers/{id}                body: CareerUpdate → Career
DELETE /api/v1/careers/{id}                204

GET    /api/v1/mcp                         → MCPPlugin[]
POST   /api/v1/mcp                         body: MCPPluginCreate → MCPPlugin
GET    /api/v1/mcp/{id}                    → MCPPlugin
PATCH  /api/v1/mcp/{id}                    body: MCPPluginUpdate → MCPPlugin
DELETE /api/v1/mcp/{id}                    204

GET    /api/v1/chapters/{id}/analysis      → PlotAnalysis（404 若未分析）
POST   /api/v1/chapters/{id}/analyze       → PlotAnalysis

GET    /api/v1/prompts                      → TemplateInfo[]
GET    /api/v1/prompts/{key}                → TemplateInfo
PUT    /api/v1/prompts/{key}                body: {content} → TemplateInfo

GET    /api/v1/settings/ai                  → AISettingsRead（不含 api_key）
PATCH  /api/v1/settings/ai                  body: AISettingsUpdate → AISettingsRead
POST   /api/v1/settings/ai/test            → {success, response/error}

GET    /api/health                          → {status: "ok"}
GET    /api/docs                            Swagger UI
```

---

## 九、给 AI 助手的提示词模板

当你需要 AI 帮你继续开发时，可以这样描述任务：

```
我正在开发一个 AI 辅助小说创作平台（NovelAI）。
项目上下文见 CONTEXT.md，请阅读后帮我：

[描述你的具体任务，例如：]
- 实现写作风格管理的后端路由（参考 projects.py 结构）
- 新增一个 WordCountTool 用于统计并分析全文字数分布
- 修复章节生成时偶尔出现 SSE 连接中断的问题
- 为 ForeshadowsPage 添加新建伏笔的表单弹窗
```

---

*文档更新时间：第二阶段完成（2026-04-11）*  
*后端：95个文件 | 前端：35+个文件 | 测试：5个测试文件*