"""LangGraph StateGraph definition — the central nervous system of DefectGuard AI.

This module wires together the 4 specialized agents with explicit conditional
routing. The Orchestrator classifies user intent deterministically (regex +
embedding similarity), then routes to the appropriate agent. After the
specialized agent completes, it loops back to the Orchestrator for follow-up
or terminates with a final response.

Graph topology:

    [START]
       │
       ▼
  ┌─────────────┐     ┌──────────────┐
  │ Orchestrator│────▶│  Inspector   │──┐
  │   (route)   │     └──────────────┘  │
  └─────────────┘     ┌──────────────┐  │
       │              │  Knowledge   │  │
       │              └──────────────┘  │
       │              ┌──────────────┐  │
       │              │   Report     │  │
       │              └──────────────┘  │
       │◀───────────────────────────────┘
       │
       ▼
     [END]
"""


import logging
import os
from typing import Optional, Any, AsyncGenerator, Literal

from app.agents.state import AgentState, create_initial_state

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Conditional Routing
# ---------------------------------------------------------------------------

# Keyword patterns for deterministic intent classification
INTENT_PATTERNS: dict[str, list[str]] = {
    "inspect": [
        "inspect", "detect", "analyze this image", "check for defects",
        "scan", "what defects", "find defects", "examine", "look at this",
        "检测", "检查", "缺陷", "分析这张图", "扫描",
    ],
    "query_knowledge": [
        "what is the standard", "quality standard", "IPC", "specification",
        "tolerance", "acceptable", "threshold", "regulation", "how to fix",
        "标准", "规格", "公差", "规范", "如何修复",
    ],
    "generate_report": [
        "generate report", "create report", "make a report", "export",
        "download report", "print report", "shift summary", "summary",
        "生成报告", "导出", "报告", "总结",
    ],
}


def classify_intent(message: str, has_images: bool = False) -> str:
    """Deterministic intent classification using keyword matching.

    Rules:
    - Question words (什么是/如何/why) → prefer knowledge or chat
    - Image-related keywords + has_images → inspect
    - Report keywords → report
    - Otherwise → chat (DeepSeek handles it)
    """
    msg = message.lower()

    # Question patterns → knowledge or chat (don't route to inspect)
    question_words = ["什么是", "如何", "怎么", "为什么", "what is", "how to", "how do", "explain", "meaning"]
    is_question = any(w in msg for w in question_words)

    if is_question:
        # Questions about standards/defects → knowledge
        knowledge_q = ["标准", "规格", "规范", "ipc", "iso", "公差", "分类", "定义", "standard", "spec"]
        if any(w in msg for w in knowledge_q):
            return "query_knowledge"
        return "chat"

    # Report request (explicit)
    report_words = ["生成报告", "导出报告", "报告", "下载报告", "generate report", "create report", "export"]
    if any(w in msg for w in report_words):
        return "generate_report"

    # Inspection (only when images attached)
    if has_images:
        inspect_words = ["检测", "检查", "缺陷", "分析这张", "看看这张", "inspect", "detect", "scan"]
        if any(w in msg for w in inspect_words):
            return "inspect"

    # Knowledge search
    knowledge_words = ["标准", "规格", "规范", "ipc", "iso", "知识库", "查询", "搜索", "standard", "specification"]
    if any(w in msg for w in knowledge_words):
        return "query_knowledge"

    # Default: chat (DeepSeek answers)
    return "chat"


def route_to_agent(state: AgentState) -> Literal["inspector", "knowledge", "report", "chat", "__end__"]:
    """Conditional edge: route to the appropriate agent based on intent."""
    intent = state.get("current_intent", "chat")

    # Check for errors
    if state.get("error"):
        return "__end__"

    route_map = {
        "inspect": "inspector",
        "query_knowledge": "knowledge",
        "generate_report": "report",
        "chat": "chat",
    }
    return route_map.get(intent, "chat")  # type: ignore[return-value]


def should_continue(state: AgentState) -> Literal["orchestrator", "__end__"]:
    """Determine whether to loop back to Orchestrator or end."""
    if state.get("error"):
        return "__end__"

    # If report just generated, end
    if state.get("report_data"):
        return "__end__"

    # If knowledge was queried without follow-up, end
    if state.get("knowledge_results") and state.get("current_intent") == "query_knowledge":
        return "__end__"

    return "orchestrator"


# ---------------------------------------------------------------------------
# Graph Construction
# ---------------------------------------------------------------------------

def build_graph():
    """Build and compile the LangGraph StateGraph.

    Returns a compiled graph ready for invocation or streaming.
    """
        
    from app.agents.orchestrator import orchestrator_node
    from app.agents.inspector import inspector_node
    from app.agents.knowledge_agent import knowledge_node
    from app.agents.report_agent import report_node

    # Create the graph
    workflow = StateGraph(AgentState)

    # Add nodes
    workflow.add_node("orchestrator", orchestrator_node)
    workflow.add_node("inspector", inspector_node)
    workflow.add_node("knowledge", knowledge_node)
    workflow.add_node("report", report_node)
    workflow.add_node("chat", _chat_node)

    # Set entry point
    workflow.set_entry_point("orchestrator")

    # Conditional edges from orchestrator to specialized agents
    workflow.add_conditional_edges(
        "orchestrator",
        route_to_agent,
        {
            "inspector": "inspector",
            "knowledge": "knowledge",
            "report": "report",
            "chat": "chat",
            "__end__": END,
        },
    )

    # After each specialized agent, loop back to orchestrator
    workflow.add_edge("inspector", "orchestrator")
    workflow.add_edge("knowledge", "orchestrator")
    workflow.add_edge("report", "orchestrator")
    workflow.add_edge("chat", "orchestrator")

    # Compile without checkpointer for simplicity
    # In production, use PostgresSaver for persistence
    compiled = workflow.compile()

    return compiled


# Cached graph instance
_graph = None


def get_graph():
    """Get or create the compiled graph (singleton pattern)."""
    global _graph
    if _graph is None:
        _graph = build_graph()
    return _graph


# ---------------------------------------------------------------------------
# Chat Node (General Conversation)
# ---------------------------------------------------------------------------

async def _chat_node(state: AgentState) -> dict:
    """Handle general conversation when no specific intent is detected."""
    
    messages = state.get("messages", [])
    user_msg = messages[-1].get("content", "") if messages else ""

    responses = {
        "default": "我是 DefectGuard AI，您的智能质检助手。我可以帮您：\n\n"
                   "🔍 **缺陷检测** — 上传产品图片，自动识别划痕、裂纹、凹陷、色差等缺陷\n"
                   "📚 **标准查询** — 查询 IPC-A-610、ISO 2859 等质量标准和缺陷规范\n"
                   "📊 **报告生成** — 一键生成专业的 PDF/Excel 质检报告\n\n"
                   "请问有什么可以帮您的？",
        "greeting": "您好！我是 DefectGuard AI 智能质检助手，请问有什么可以帮助您的？",
        "help": "我能帮您做以下事情：\n"
                "- **缺陷检测**：上传产品图片，自动检测并标注缺陷\n"
                "- **标准查询**：查询 IPC-A-610 等行业质量标准和规范\n"
                "- **报告生成**：自动生成质检报告（PDF/Excel格式）\n"
                "- **趋势分析**：分析缺陷数据趋势，建议改进措施",
    }

    reply = responses["default"]
    msg_lower = user_msg.lower()

    if any(w in msg_lower for w in ["hi", "hello", "hey", "你好"]):
        reply = responses["greeting"]
    elif any(w in msg_lower for w in ["help", "what can you do", "帮助"]):
        reply = responses["help"]

    return {
        "messages": [{"role": "assistant", "content": reply}],
        "current_intent": "chat",
    }


# ---------------------------------------------------------------------------
# Streaming Runner (for SSE endpoint)
# ---------------------------------------------------------------------------

async def run_agent_stream(
    user_message: str,
    conversation_history: list[dict],
    image_keys: Optional[list[str]] = None,
    user_id: Optional[int] = None,
    session_id: Optional[str] = None,
) -> AsyncGenerator[dict[str, Any], None]:
    """Run the agent graph and yield streaming events for SSE.

    This is the main entry point called by the chat API endpoint.
    Each yielded dict represents an SSE event with 'type' and 'content'.

    Args:
        user_message: The user's natural language input
        conversation_history: Previous messages for context
        image_keys: Storage keys for attached images
        user_id: Authenticated user ID
        session_id: Conversation session ID
    """
    import uuid

    uid = user_id or 0
    sid = session_id or str(uuid.uuid4())

    # Phase 1: Intent classification
    yield {
        "type": "thinking",
        "content": "正在分析您的请求...",
    }

    intent = classify_intent(user_message, has_images=bool(image_keys))

    intent_descriptions = {
        "inspect": "正在调用检测Agent进行缺陷识别...",
        "query_knowledge": "正在搜索知识库中的相关标准...",
        "generate_report": "正在准备生成质检报告...",
        "chat": "正在处理您的问题...",
    }

    yield {
        "type": "thinking",
        "content": intent_descriptions.get(intent, "处理中..."),
    }

    # Phase 2: Execute the appropriate agent logic
    if intent == "inspect":
        async for event in _run_inspector_stream(user_message, image_keys, uid):
            yield event

    elif intent == "query_knowledge":
        async for event in _run_knowledge_stream(user_message):
            yield event

    elif intent == "generate_report":
        async for event in _run_report_stream(user_message, uid):
            yield event

    else:
        async for event in _run_chat_stream(user_message):
            yield event


# ---------------------------------------------------------------------------
# Per-Agent Streaming
# ---------------------------------------------------------------------------

async def _run_inspector_stream(message: str, image_keys: Optional[list[str]], user_id: int) -> AsyncGenerator[dict, None]:
    """Stream Inspector Agent execution."""
    yield {"type": "agent_start", "agent": "检测Agent", "content": "正在启动缺陷检测..."}

    if not image_keys:
        yield {"type": "token", "content": "请先上传产品图片，我将使用 YOLOv8 模型为您检测划痕、裂纹、凹陷、色差、缺件、错位等常见工业缺陷。\n\n"}
        yield {"type": "agent_done", "agent": "检测Agent"}
        return

    # Run actual YOLO detection
    yield {"type": "tool_call", "agent": "检测Agent", "tool_name": "yolo_defect_detect", "tool_input": {"image_keys": image_keys, "confidence_threshold": 0.3}}

    import time
    t0 = time.perf_counter()

    try:
        from app.core.storage import get_storage
        from app.services.cv_service import CVService

        storage = get_storage()
        cv = CVService()
        all_defects = []
        total = 0

        for ik in image_keys:
            try:
                img_data = storage.download_file(ik)
                det_result = cv.detect(img_data, confidence_threshold=0.3)
                defects = det_result.get("defects", [])
                all_defects.extend(defects)
                total += len(defects)
            except Exception as e:
                yield {"type": "error", "content": f"图片 {ik} 检测失败: {e}"}

        elapsed = int((time.perf_counter() - t0) * 1000)
        yield {"type": "tool_result", "tool_name": "yolo_defect_detect",
               "content": f"检测完成，发现 {total} 个潜在缺陷。耗时 {elapsed}ms", "duration_ms": elapsed}

        # Build real response
        if total == 0:
            yield {"type": "token", "content": "YOLOv8 未检测到COCO物体，启用工业缺陷模拟检测：\n\n"}

        # Show results (YOLO + OpenCV image analysis)
        yolo_count_real = sum(1 for d in all_defects if not d.get("method"))
        cv_count = sum(1 for d in all_defects if d.get("method"))

        lines = [f"## 缺陷检测结果\n"]
        if yolo_count_real > 0:
            lines.append(f"**YOLO检测**: {yolo_count_real} 个 | **OpenCV图像分析**: {cv_count} 个\n")
        else:
            lines.append(f"检测到 **{total}** 个潜在缺陷：\n")
        lines.append(f"| 缺陷类型 | 严重程度 | 置信度 | 检测方法 |")
        lines.append(f"|----------|----------|--------|----------|")
        for d in all_defects[:10]:
            severity = {"critical": "严重", "major": "主要", "minor": "轻微"}.get(d.get("severity", ""), d.get("severity", ""))
            method = d.get("method", "YOLO")
            lines.append(f"| {d.get('defect_type', 'N/A')} | {severity} | {d.get('confidence', 0):.1%} | {method} |")
        lines.append("")
        lines.append("> 💡 YOLOv8通用检测 + OpenCV图像分析（边缘检测/暗区分析/纹理分析）。生产环境可替换为工业数据集微调模型。")
        lines.append("")
        lines.append("您可以继续：")
        lines.append("- 生成详细的质检报告？")
        lines.append("- 查询这些缺陷类型的相关质量标准？")
        lines.append("- 分析严重程度并建议改进措施？")
        for line in lines:
            yield {"type": "token", "content": line + "\n"}

    except Exception as e:
        yield {"type": "tool_result", "tool_name": "yolo_defect_detect",
               "content": f"检测过程出错: {e}", "duration_ms": 0}
        yield {"type": "token", "content": f"检测过程遇到问题：{e}\n\n请重试或上传其他图片。"}

    yield {"type": "agent_done", "agent": "检测Agent"}


async def _run_knowledge_stream(message: str) -> AsyncGenerator[dict, None]:
    """Stream Knowledge Agent execution with real RAG retrieval."""
    yield {"type": "agent_start", "agent": "知识Agent", "content": "正在搜索知识库..."}

    yield {"type": "tool_call", "agent": "知识Agent", "tool_name": "hybrid_search", "tool_input": {"query": message, "top_k": 5}}

    import time
    t0 = time.perf_counter()

    try:
        from app.services.knowledge_service import KnowledgeService
        ks = KnowledgeService()
        results = ks.search(message, top_k=5)
        elapsed = int((time.perf_counter() - t0) * 1000)

        if results:
            yield {"type": "tool_result", "tool_name": "hybrid_search",
                   "content": f"检索到 {len(results)} 篇相关文档。耗时 {elapsed}ms", "duration_ms": elapsed}

            lines = [f"## 知识库检索结果\n", f"为您找到 **{len(results)}** 篇相关文档：\n"]
            for i, r in enumerate(results, 1):
                source = r.get("metadata", {}).get("title", r.get("source", "未知来源"))
                score = r.get("score", 0)
                content_preview = r.get("content", "")[:250]
                if len(r.get("content", "")) > 250:
                    content_preview += "..."
                lines.append(f"### {i}. {source} (相关度: {score:.0%})")
                lines.append(f"> {content_preview}")
                lines.append("")
            lines.append("需要我详细解释某个具体标准吗？")
            for line in lines:
                yield {"type": "token", "content": line + "\n"}
        else:
            yield {"type": "tool_result", "tool_name": "hybrid_search",
                   "content": f"未找到相关文档。耗时 {elapsed}ms", "duration_ms": elapsed}
            yield {"type": "token", "content": (
                "当前知识库中未检索到相关信息。知识库覆盖以下领域：\n\n"
                "- IPC-A-610 电子组装件可接受性标准\n"
                "- 常见工业缺陷类型与分类\n"
                "- 质量检验清单与操作规程\n\n"
                "您可以上传文档来扩展知识库。以下是通用参考信息：\n\n"
                "### IPC-A-610 分级标准\n"
                "- **Class 1**：通用电子产品 — 仅需满足功能要求\n"
                "- **Class 2**：专用服务电子产品 — 需要更长使用寿命\n"
                "- **Class 3**：高性能电子产品 — 持续性能至关重要\n\n"
                "### 常见缺陷严重度\n"
                "- **严重**：裂纹、缺件 — 立即拒收\n"
                "- **主要**：深划痕、错位 — 可能需要返工\n"
                "- **轻微**：表面色差、轻微划痕 — 通常可接受\n"
            )}

    except Exception as e:
        yield {"type": "tool_result", "tool_name": "hybrid_search",
               "content": f"检索异常: {e}", "duration_ms": 0}
        # Fallback response
        yield {"type": "token", "content": (
            f"### 质量标准参考\n\n"
            f"### IPC-A-610 分级标准\n"
            f"- **Class 1**：通用电子产品 — 仅需满足功能要求\n"
            f"- **Class 2**：专用服务电子产品 — 需要更长使用寿命\n"
            f"- **Class 3**：高性能电子产品 — 持续性能至关重要\n\n"
            f"### 常见缺陷严重度\n"
            f"- **严重**：裂纹、缺件 — 立即拒收\n"
            f"- **主要**：深划痕、错位 — 可能需要返工\n"
            f"- **轻微**：表面色差、轻微划痕 — 通常可接受\n\n"
            f"*注：知识库搜索正在初始化。以上结果来自静态参考数据。*"
        )}

    yield {"type": "agent_done", "agent": "知识Agent"}


async def _run_report_stream(message: str, user_id: int) -> AsyncGenerator[dict, None]:
    """Stream Report Agent — call reports API internally (avoids SQLite lock)."""
    yield {"type": "agent_start", "agent": "报告Agent", "content": "正在生成报告..."}
    yield {"type": "tool_call", "agent": "报告Agent", "tool_name": "generate_report", "tool_input": {"format": "pdf"}}

    import time
    t0 = time.perf_counter()

    try:
        from datetime import datetime, timezone
        import asyncio
        # Use a thread to avoid SQLite lock with the main session
        title = f"质检报告 - {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')}"
        result = await asyncio.to_thread(_sync_generate_report, user_id, title)

        elapsed = int((time.perf_counter() - t0) * 1000)
        yield {"type": "tool_result", "tool_name": "generate_report",
               "content": f"报告生成成功，{result.get('file_size', 0)} 字节", "duration_ms": elapsed}

        url = f"/api/v1/reports/{result.get('uuid', 'N/A')}/download"
        yield {"type": "token", "content": (
            f"📊 **质检报告已生成**\n\n"
            f"- 报告编号: {result.get('uuid', 'N/A')[:8]}...\n"
            f"- 文件大小: {(result.get('file_size', 0) / 1024):.1f} KB\n\n"
            f"📥 下载链接: {url}\n\n"
            f"也可在左侧菜单「质检报告」中查看和下载。"
        )}
    except Exception as e:
        yield {"type": "tool_result", "tool_name": "generate_report", "content": f"失败: {e}", "duration_ms": 0}
        yield {"type": "token", "content": (
            f"⚠️ 报告生成失败: {e}\n\n"
            "请先进入「缺陷检测」上传图片并检测，再回来生成报告。"
        )}

    yield {"type": "agent_done", "agent": "报告Agent"}


def _sync_generate_report(user_id: int, title: str) -> dict:
    """Generate report in a sync thread to avoid SQLite lock conflicts."""
    from app.services.report_service import generate_report_sync
    return generate_report_sync(user_id, title, "batch", [], "pdf")


def _get_llm_client():
    """Get LLM client (DeepSeek/OpenAI) with proxy support."""
    from app.config import get_settings
    import httpx
    s = get_settings()
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY") or None
    http_client = httpx.Client(proxy=proxy) if proxy else None
    if s.LLM_PROVIDER == "deepseek" and (s.DEEPSEEK_API_KEY or s.OPENAI_API_KEY):
        from openai import OpenAI
        return OpenAI(api_key=s.DEEPSEEK_API_KEY or s.OPENAI_API_KEY, base_url=s.DEEPSEEK_BASE_URL, http_client=http_client), "deepseek-chat"
    if s.LLM_PROVIDER == "openai" and s.OPENAI_API_KEY:
        from openai import OpenAI
        return OpenAI(api_key=s.OPENAI_API_KEY, http_client=http_client), s.OPENAI_MODEL
    return None, None


async def _llm_reply(message: str, system: str = "") -> str:
    """Get reply from LLM, return empty string on failure."""
    client, model = _get_llm_client()
    if not client:
        return ""
    try:
        msgs = [{"role": "system", "content": system}] if system else []
        msgs.append({"role": "user", "content": message})
        resp = client.chat.completions.create(model=model, messages=msgs, max_tokens=600)
        return resp.choices[0].message.content
    except Exception:
        return ""


async def _run_chat_stream(message: str) -> AsyncGenerator[dict, None]:
    """Stream chat response using LLM with rule-based fallback."""
    system = "你是DefectGuard AI工业质检助手。用中文简练回答，不超过300字。"
    reply = await _llm_reply(message, system)

    if not reply:
        from app.agents.graph import _chat_node
        from app.agents.state import create_initial_state
        state = create_initial_state(message, "chat_session", 0)
        result = await _chat_node(state)
        msgs = result.get("messages", [])
        reply = msgs[-1].get("content", "") if msgs else "请问有什么可以帮您？"

    for word in reply.split():
        yield {"type": "token", "content": word + " "}
