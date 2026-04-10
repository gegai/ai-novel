"""
RAG 服务单元测试。
使用 pytest 的 tmp_path fixture 进行真实 ChromaDB 测试。
"""
import pytest
import pytest_asyncio

from app.services.memory.rag_service import RAGService


@pytest_asyncio.fixture
async def rag(tmp_path):
    """使用临时目录的 RAGService 实例，测试后自动清理。"""
    from app.core.config import settings
    original = settings.chroma_persist_dir

    # 临时覆盖 ChromaDB 目录
    settings.chroma_persist_dir = str(tmp_path / "chroma")
    service = RAGService()
    yield service

    settings.chroma_persist_dir = original


class TestRAGService:
    async def test_add_and_search_memory(self, rag: RAGService):
        """添加记忆后能通过语义检索找到。"""
        project_id = "test_project_001"

        # 添加记忆
        await rag.add_memory(
            project_id=project_id,
            memory_id="mem_001",
            content="林烬在废墟中发现了一块神秘的玉牌，感受到一股强大的力量",
            memory_type="plot_point",
            title="发现玉牌",
            chapter_number=1,
        )

        # 语义搜索（用相关但不完全相同的词语）
        results = await rag.search(
            query="主角得到了一件神奇的宝物",
            project_id=project_id,
            top_k=3,
            min_score=0.0,  # 测试时放宽阈值
        )

        assert len(results) >= 1
        assert results[0].memory_type == "plot_point"
        assert "玉牌" in results[0].content or results[0].score > 0.3

    async def test_search_empty_collection(self, rag: RAGService):
        """空 collection 搜索返回空列表，不报错。"""
        results = await rag.search(
            query="任何查询",
            project_id="empty_project",
            top_k=5,
        )
        assert results == []

    async def test_batch_add_memories(self, rag: RAGService):
        """批量添加记忆。"""
        project_id = "test_batch_project"
        memories = [
            {
                "id": f"mem_{i}",
                "content": f"这是第{i+1}个记忆内容，描述了故事中的重要情节",
                "memory_type": "plot_point",
                "chapter_number": i + 1,
            }
            for i in range(3)
        ]

        ids = await rag.batch_add_memories(project_id, memories)
        assert len(ids) == 3

        # 验证能搜索到
        results = await rag.search(
            query="故事情节", project_id=project_id, top_k=5, min_score=0.0
        )
        assert len(results) >= 1

    async def test_min_score_filter(self, rag: RAGService):
        """min_score 过滤：无关内容不应出现在结果中。"""
        project_id = "test_filter"
        await rag.add_memory(
            project_id=project_id,
            memory_id="mem_x",
            content="天空是蓝色的，云朵是白色的",
            memory_type="world_detail",
            chapter_number=1,
        )

        # 用完全不相关的查询，高阈值应过滤掉
        results = await rag.search(
            query="数学公式和物理定律",
            project_id=project_id,
            top_k=5,
            min_score=0.8,  # 高阈值
        )
        # 这条记忆相关度应该不够高
        assert len(results) == 0

    async def test_delete_project_memories(self, rag: RAGService):
        """删除项目后搜索返回空。"""
        project_id = "delete_test_project"
        await rag.add_memory(
            project_id=project_id,
            memory_id="del_mem_001",
            content="这条记忆即将被删除",
            memory_type="plot_point",
            chapter_number=1,
        )

        await rag.delete_project_memories(project_id)

        results = await rag.search(
            query="记忆", project_id=project_id, top_k=5, min_score=0.0
        )
        assert results == []
