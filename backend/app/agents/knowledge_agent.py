"""Knowledge Agent — RAG-powered quality standards and defect knowledge retrieval.

Uses hybrid retrieval (semantic + BM25) over ChromaDB to answer questions
about IPC-A-610 standards, defect specifications, and corrective actions.
"""


import logging
from typing import Any


from app.agents.state import AgentState

logger = logging.getLogger(__name__)


async def knowledge_node(state: AgentState) -> dict[str, Any]:
    """Knowledge Agent node: search the RAG knowledge base and provide cited answers.

    This agent:
    1. Extracts the user's query
    2. Performs hybrid search over ChromaDB
    3. Formats results with source citations
    4. Provides context-aware follow-up suggestions
    """
    messages = state.get("messages", [])

    # Get the user's question
    user_message = ""
    for msg in reversed(messages):
        if (isinstance(msg, dict) and msg.get("role") == "human"):
            user_message = msg.get("content", "")
            break

    try:
        # Search the knowledge base
        from app.services.knowledge_service import KnowledgeService

        ks = KnowledgeService()
        results = ks.search(user_message, top_k=5)

        if not results:
            response = (
                "我搜索了知识库，但未找到相关的具体信息。"
                "当前知识库覆盖以下内容：\n\n"
                "- IPC-A-610 电子组装件可接受性标准\n"
                "- 常见工业缺陷类型与分类\n"
                "- 质量检验清单与操作规程\n"
                "- ISO 2859 抽样检验方案\n\n"
                "您可以上传更多文档来扩展知识库，或向我咨询通用质检问题。"
            )
            return {
                "messages": [{"role": "assistant", "content": response}],
                "knowledge_results": [],
            }

        # Format results
        lines = [
            f"## 📚 知识库检索结果",
            f"",
            f"为您找到 **{len(results)}** 篇相关文档：",
            f"",
        ]

        for i, r in enumerate(results, 1):
            source = r.get("metadata", {}).get("title", r.get("source", "未知来源"))
            score = r.get("score", 0)
            content_preview = r.get("content", "")[:300]
            if len(r.get("content", "")) > 300:
                content_preview += "..."

            lines.append(f"### {i}. {source} (相关度: {score:.0%})")
            lines.append(f"> {content_preview}")
            lines.append("")

        lines.append("---")
        lines.append("💡 **来源说明**：以上结果来自已索引的质量标准和缺陷知识库。需要我详细解释某个具体内容，或换个关键词重新搜索吗？")

        response = "\n".join(lines)

        return {
            "messages": [{"role": "assistant", "content": response}],
            "knowledge_results": results,
        }

    except Exception as e:
        logger.exception("Knowledge Agent error")

        # Fallback: provide useful static knowledge
        response = (
            f"## 📚 质量标准参考\n\n"
            f"以下是我了解的常见质检知识：\n\n"
            f"### IPC-A-610 分级标准\n"
            f"- **Class 1**：通用电子产品 — 仅需满足功能要求\n"
            f"- **Class 2**：专用服务电子产品 — 需要更长使用寿命\n"
            f"- **Class 3**：高性能电子产品 — 持续性能至关重要\n\n"
            f"### 常见缺陷严重度\n"
            f"- **严重**：裂纹、缺件 — 立即拒收\n"
            f"- **主要**：深划痕、错位 — 可能需要返工\n"
            f"- **轻微**：表面色差、轻微划痕 — 通常可接受\n\n"
            f"*注：知识库搜索正在初始化。以上结果来自静态参考数据。*"
        )

        return {
            "messages": [{"role": "assistant", "content": response}],
            "knowledge_results": [],
        }
