# 墨写 NovelAI

AI 辅助小说创作平台，基于 FastAPI + React 构建，前后端分离架构。

## 技术栈

**后端**
- FastAPI 0.121 + uvicorn
- SQLModel + SQLite + Alembic
- LangChain 0.2（LCEL Chain、Tool Calling、RAG）
- ChromaDB + sentence-transformers（向量记忆）
- Jinja2（Prompt 模板管理）
- JWT 认证（单管理员账号）

**前端**
- React 18 + TypeScript（strict mode）
- Vite + CSS Modules
- Zustand（状态管理）
- SSE 流式接收（章节实时生成）

## 快速启动

### 方式一：Docker Compose（推荐）

```bash
# 1. 复制配置文件
cp backend/.env.example .env

# 2. 编辑 .env，至少填入 API Key
#    OPENAI_API_KEY=sk-...
#    ADMIN_PASSWORD=your-password

# 3. 启动
docker compose up --build

# 访问：http://localhost （前端）
# API：http://localhost:8000/api/docs
```

### 方式二：本地开发

```bash
# 后端
cd backend
cp .env.example .env          # 编辑填入 API Key
pip install -e ".[dev]"
uvicorn app.main:app --reload  # http://localhost:8000

# 前端（新终端）
cd frontend
npm install
npm run dev                    # http://localhost:5173
```

## 项目结构

```
novel-ai/
├── backend/
│   ├── app/
│   │   ├── api/v1/           # 路由层（薄路由）
│   │   ├── core/             # 配置、安全、数据库
│   │   ├── models/           # SQLModel 数据模型
│   │   ├── repositories/     # 数据访问层
│   │   ├── services/
│   │   │   ├── ai/           # LangChain 服务 + Tools
│   │   │   ├── chapter/      # 章节生成（RTCO上下文）
│   │   │   └── memory/       # ChromaDB RAG
│   │   └── prompts/          # Jinja2 模板（可前端编辑）
│   └── tests/
└── frontend/
    └── src/
        ├── api/              # fetch 封装（Bearer + SSE）
        ├── app/              # 路由 + 布局
        ├── features/         # 功能模块
        │   ├── auth/         # 登录
        │   ├── chapters/     # 章节管理 + AI生成
        │   ├── characters/   # 角色档案
        │   ├── foreshadows/  # 伏笔管理
        │   ├── outline/      # 大纲
        │   ├── projects/     # 项目列表/详情
        │   ├── prompts/      # Prompt 编辑器
        │   └── settings/     # AI 配置
        └── styles/           # 全局 CSS 变量（宣纸色板）
```

## LangChain Agent 技术

项目以学习为目的，集成了主要的 Agent 技术：

| 技术 | 位置 | 说明 |
|------|------|------|
| LCEL Chain | `langchain_service.py` | `prompt | llm | parser` 管道 |
| Function Call | `generate_structured()` | 结构化 JSON 输出 |
| Tool Calling | `run_with_tools()` | ReAct Agent 多轮调用 |
| RAG | `rag_service.py` | ChromaDB 向量检索 |
| Fine-grained Tools | `skills/__init__.py` | GenerateOutlineTool、AnalyzeChapterTool、SearchMemoryTool、GetCharactersTool |
| Streaming | `stream()` / `stream_with_tools()` | 流式输出 + 工具调用 |

## 运行测试

```bash
cd backend
pytest tests/ -v
```

## 默认账号

- 用户名：`admin`（可在 .env 中修改 `ADMIN_USERNAME`）
- 密码：`admin123`（可在 .env 中修改 `ADMIN_PASSWORD`）

**首次登录后请立即在设置页修改密码。**
