"""Chat schemas for the multi-agent conversation interface."""


from datetime import datetime
from typing import Optional, Any

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    """User chat message request."""

    content: str = Field(min_length=1)
    conversation_id: Optional[str] = None
    image_keys: Optional[list[str]] = None  # Reference to previously uploaded images
    metadata: Optional[dict[str, Any]] = None


class AgentToolCall(BaseModel):
    """Tool call made by an agent during processing."""

    agent: str
    tool_name: str
    tool_input: dict[str, Any]
    tool_output: Optional[str] = None
    duration_ms: Optional[int] = None


class ChatResponse(BaseModel):
    """Chat message in response (non-streaming)."""

    id: str
    conversation_id: str
    role: str  # user, assistant, tool
    content: str
    tool_calls: Optional[list[AgentToolCall]] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ConversationSummary(BaseModel):
    """Summary of a conversation for listing."""

    uuid: str
    title: Optional[str]
    message_count: int
    last_message_at: datetime
    is_active: bool

    class Config:
        from_attributes = True


class ConversationDetail(BaseModel):
    """Full conversation detail with messages."""

    uuid: str
    title: Optional[str]
    messages: list[ChatResponse]
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True
