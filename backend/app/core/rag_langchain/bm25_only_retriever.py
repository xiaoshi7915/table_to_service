"""
无向量库时的 BM25 检索降级，保证术语 / SQL 示例 / 业务知识三路仍可检索。
"""
from __future__ import annotations

from typing import List
from loguru import logger

try:
    from langchain_community.retrievers import BM25Retriever
    from langchain_core.documents import Document
    try:
        from langchain_core.retrievers import BaseRetriever
    except ImportError:
        from langchain.schema import BaseRetriever
except ImportError:
    from langchain.retrievers import BM25Retriever
    from langchain.schema import BaseRetriever, Document


class BM25OnlyRetriever(BaseRetriever):
    """仅关键词（BM25）检索，不依赖 pgvector。"""

    def __init__(self, documents: List[Document], k: int = 8):
        self._documents = documents
        self._k = k
        self._inner = None
        if documents:
            try:
                self._inner = BM25Retriever.from_documents(documents)
                self._inner.k = k
            except Exception as exc:
                logger.warning("BM25OnlyRetriever 初始化失败: %s", exc)

    def _get_relevant_documents(self, query: str) -> List[Document]:
        if not self._inner:
            return []
        try:
            return self._inner.get_relevant_documents(query)
        except Exception as exc:
            logger.warning("BM25 检索失败: %s", exc)
            return []

    async def _aget_relevant_documents(self, query: str) -> List[Document]:
        return self._get_relevant_documents(query)
