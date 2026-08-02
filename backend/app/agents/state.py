"""AgentState for multi-agent collaboration. No langgraph dependency."""

from typing import Any, Optional, TypedDict


class AgentState(TypedDict, total=False):
    """Shared state across all agents in the DefectGuard AI system."""

    messages: list[Any]
    session_id: str
    user_id: int
    current_intent: str
    next_agent: str
    inspector_result: Any
    knowledge_results: list[dict[str, Any]]
    report_data: Any
    image_keys: Optional[list[str]]
    tool_calls_made: list[dict[str, Any]]
    error: Optional[str]


def create_initial_state(
    user_message: str,
    session_id: str,
    user_id: int,
    image_keys: Optional[list[str]] = None,
) -> dict:
    """Create the initial state for a new agent run."""
    return {
        "messages": [{"role": "human", "content": user_message}],
        "session_id": session_id,
        "user_id": user_id,
        "current_intent": "",
        "next_agent": "",
        "inspector_result": None,
        "knowledge_results": [],
        "report_data": None,
        "image_keys": image_keys or [],
        "tool_calls_made": [],
        "error": None,
    }
