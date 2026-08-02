"""Orchestrator Agent — intent classification and routing.

Uses deterministic keyword matching (regex + embedding similarity) for routing,
NOT LLM-decided control flow. This is a key design decision: explicit routing
is more reliable than having the LLM decide which agent to call next.
"""


import logging
from typing import Any


from app.agents.state import AgentState

logger = logging.getLogger(__name__)

# Intent routing keywords (same as graph.py patterns)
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


async def orchestrator_node(state: AgentState) -> dict[str, Any]:
    """Orchestrator node: classify intent and route to the appropriate agent.

    This is the entry point of every agent run. It examines the user's message
    and determines which specialized agent should handle it.

    Design decision: Uses explicit conditional routing, NOT LLM-based routing.
    The LLM is used for reasoning WITHIN each agent, not for control flow.
    """
    from app.agents.graph import classify_intent

    messages = state.get("messages", [])
    if not messages:
        return {"current_intent": "chat", "next_agent": "chat"}

    # Get the last user message
    last_user_msg = None
    for msg in reversed(messages):
        if (isinstance(msg, dict) and msg.get("role") == "human"):
            last_user_msg = msg.get("content", "")
            break

    if not last_user_msg:
        return {"current_intent": "chat", "next_agent": "chat"}

    # --- Step 1: Deterministic keyword classification ---
    intent = classify_intent(last_user_msg)

    # --- Step 2: Context-aware adjustments ---
    # If images are attached and intent is unclear, default to inspect
    image_keys = state.get("image_keys", [])
    if image_keys and intent == "chat":
        intent = "inspect"
        logger.info("Images attached, routing to Inspector Agent")

    # If previous inspection result exists, suggest report
    if state.get("inspector_result") and intent == "chat":
        # Check if user might want a report
        report_hints = ["report", "download", "save", "document", "报告", "导出"]
        if any(h in last_user_msg.lower() for h in report_hints):
            intent = "generate_report"

    # --- Step 3: Log the routing decision ---
    logger.info(
        "Orchestrator routing: intent=%s, has_images=%s",
        intent,
        bool(image_keys),
    )

    # --- Step 4: Generate a transition message ---
    transition_messages = {
        "inspect": "正在使用计算机视觉系统检测图像中的缺陷。",
        "query_knowledge": "正在从知识库中检索相关质量标准和规范。",
        "generate_report": "正在为您生成全面的质检报告。",
        "chat": None,  # Will be handled by chat node
    }

    result: dict[str, Any] = {
        "current_intent": intent,
        "next_agent": intent,
    }

    if intent != "chat":
        result["messages"] = [{"role": "assistant", "content": transition_messages.get(intent, ""})]

    return result
