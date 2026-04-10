"""
RAG 向量记忆服务。

使用 ChromaDB 存储向量，sentence-transformers 生成 embedding。
提供语义检索接口，供 SearchMemoryTool 和章节生成上下文构建使用。

设计：
- 单例模式：embedding 模型只加载一次（约 400MB）
- 每个项目对应 ChromaDB 中的一个 collection
- SQLite 存储元数据，ChromaDB 存储向量
"""
import asyncio
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import chromadb
from chromadb.config import Settings as ChromaSettings
from sentence_transformers import SentenceTransformer

from app.core.config import settings


@dataclass
class MemorySearchResult:
    """向量检索结果，附带相关度分数。"""
    id: str
    content: str
    memory_type: str
    title: str | None
    chapter_number: int | None
    score: float          # 相似度分数，0-1，越高越相关


@lru_cache(maxsize=1)
def _load_embedding_model() -> SentenceTransformer:
    """
    加载 sentence-transformers 模型（单例，整个应用只加载一次）。
    使用 lru_cache 确保多次调用不重复加载。
    """
    model = SentenceTransformer(settings.embedding_model)
    return model


class RAGService:
    """
    向量记忆检索服务。

    每个项目在 ChromaDB 中有独立的 collection（命名：project_{project_id[:8]}）。
    """

    def __init__(self) -> None:
        # 确保持久化目录存在
        settings.chroma_path.mkdir(parents=True, exist_ok=True)

        # 初始化 ChromaDB 客户端（持久化模式）
        self._chroma = chromadb.PersistentClient(
            path=str(settings.chroma_path),
            settings=ChromaSettings(anonymized_telemetry=False),
        )

    @property
    def _model(self) -> SentenceTransformer:
        """懒加载 embedding 模型。"""
        return _load_embedding_model()

    def _get_collection(self, project_id: str) -> chromadb.Collection:
        """
        获取或创建项目的 ChromaDB collection。
        collection 名称使用项目 ID 前 8 位，避免名称过长。
        """
        collection_name = f"project_{project_id[:8]}"
        return self._chroma.get_or_create_collection(
            name=collection_name,
            # 使用余弦相似度（适合文本语义相似度）
            metadata={"hnsw:space": "cosine"},
        )

    def _embed(self, texts: list[str]) -> list[list[float]]:
        """
        生成文本的 embedding 向量。
        在线程池中运行（sentence-transformers 是同步的）。
        """
        embeddings = self._model.encode(texts, normalize_embeddings=True)
        return embeddings.tolist()

    async def add_memory(
        self,
        project_id: str,
        memory_id: str,
        content: str,
        memory_type: str,
        title: str | None = None,
        chapter_number: int | None = None,
    ) -> str:
        """
        添加一条记忆到向量数据库。

        Args:
            project_id: 项目 ID
            memory_id: 记忆 ID（与 SQLite 中 StoryMemory.id 对应）
            content: 记忆内容文本（用于生成 embedding）
            memory_type: 记忆类型（plot_point/character_event/foreshadow 等）
            title: 可选标题
            chapter_number: 来源章节序号

        Returns:
            ChromaDB 文档 ID
        """
        collection = self._get_collection(project_id)

        # 在线程池中运行同步的 embedding 生成
        loop = asyncio.get_event_loop()
        embeddings = await loop.run_in_executor(None, self._embed, [content])

        metadata: dict = {"memory_type": memory_type, "project_id": project_id}
        if title:
            metadata["title"] = title
        if chapter_number is not None:
            metadata["chapter_number"] = chapter_number

        # ChromaDB 的文档 ID 使用 memory_id
        collection.upsert(
            ids=[memory_id],
            embeddings=embeddings,
            documents=[content],
            metadatas=[metadata],
        )
        return memory_id

    async def batch_add_memories(
        self,
        project_id: str,
        memories: list[dict],
    ) -> list[str]:
        """
        批量添加记忆（更高效，避免多次网络往返）。

        Args:
            project_id: 项目 ID
            memories: 记忆列表，每条包含 id/content/memory_type/title/chapter_number

        Returns:
            添加成功的 ID 列表
        """
        if not memories:
            return []

        collection = self._get_collection(project_id)
        contents = [m["content"] for m in memories]

        loop = asyncio.get_event_loop()
        embeddings = await loop.run_in_executor(None, self._embed, contents)

        ids = [m["id"] for m in memories]
        metadatas = [
            {
                "memory_type": m["memory_type"],
                "project_id": project_id,
                "title": m.get("title") or "",
                "chapter_number": m.get("chapter_number") or 0,
            }
            for m in memories
        ]

        collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=contents,
            metadatas=metadatas,
        )
        return ids

    async def search(
        self,
        query: str,
        project_id: str,
        top_k: int = 5,
        min_score: float = 0.6,
        memory_type: str | None = None,
    ) -> list[MemorySearchResult]:
        """
        语义检索最相关的记忆。

        Args:
            query: 查询文本
            project_id: 项目 ID（只在该项目的记忆中搜索）
            top_k: 返回最多 top_k 条结果
            min_score: 最低相似度阈值，低于此值的结果被过滤
            memory_type: 可选过滤记忆类型

        Returns:
            按相关度排序的结果列表（最相关在前）
        """
        collection = self._get_collection(project_id)

        # 检查 collection 是否为空
        if collection.count() == 0:
            return []

        # 生成查询向量
        loop = asyncio.get_event_loop()
        query_embeddings = await loop.run_in_executor(None, self._embed, [query])

        # 构建过滤条件
        where: dict = {"project_id": project_id}
        if memory_type:
            where["memory_type"] = memory_type

        results = collection.query(
            query_embeddings=query_embeddings,
            n_results=min(top_k, collection.count()),
            where=where,
            include=["documents", "metadatas", "distances"],
        )

        # ChromaDB 返回的 distances 是余弦距离（0=完全相同，2=完全相反）
        # 转换为相似度分数：score = 1 - distance/2
        search_results = []
        ids = results["ids"][0]
        documents = results["documents"][0]
        metadatas = results["metadatas"][0]
        distances = results["distances"][0]

        for doc_id, doc, meta, dist in zip(ids, documents, metadatas, distances):
            score = 1.0 - dist / 2.0
            if score < min_score:
                continue
            search_results.append(
                MemorySearchResult(
                    id=doc_id,
                    content=doc,
                    memory_type=meta.get("memory_type", ""),
                    title=meta.get("title") or None,
                    chapter_number=meta.get("chapter_number") or None,
                    score=score,
                )
            )

        return search_results

    async def delete_chapter_memories(self, project_id: str, chapter_id: str) -> int:
        """
        删除某章节的所有记忆向量。
        在删除章节时调用，保持向量库与数据库一致。

        Returns:
            删除的记录数
        """
        collection = self._get_collection(project_id)

        # ChromaDB 按 metadata 过滤删除
        results = collection.get(where={"chapter_id": chapter_id})
        if not results["ids"]:
            return 0

        collection.delete(ids=results["ids"])
        return len(results["ids"])

    async def delete_project_memories(self, project_id: str) -> None:
        """删除整个项目的向量 collection（项目删除时调用）。"""
        collection_name = f"project_{project_id[:8]}"
        try:
            self._chroma.delete_collection(collection_name)
        except Exception:
            pass  # collection 不存在时忽略


# 全局单例（避免重复加载 embedding 模型）
rag_service = RAGService()
