"""Chat API endpoints with SSE streaming for multi-agent interaction.

This is the PRIMARY user interaction surface. The SSE streaming endpoint
connects the user's natural-language query to the LangGraph multi-agent
system and streams back agent responses in real time.
"""


import asyncio
import json
import logging
from typing import AsyncGenerator

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.conversation import Conversation, Message, MessageRole
from app.models.user import User
from app.schemas.chat import ChatMessage, ChatResponse, ConversationDetail, ConversationSummary
from app.schemas.common import PaginatedResponse

logger = logging.getLogger(__name__)
router = APIRouter()


# ---------------------------------------------------------------------------
# Helper: Build an SSE event from agent stream output
# ---------------------------------------------------------------------------
def _format_sse_event(event_type: str, data: dict) -> dict:
    """Format an SSE event dict for sse-starlette."""
    return {"event": event_type, "data": json.dumps(data, ensure_ascii=False)}


# ---------------------------------------------------------------------------
# POST /chat/stream — SSE streaming chat (CORE ENDPOINT)
# ---------------------------------------------------------------------------
@router.post("/stream")
async def chat_stream(
    request: ChatMessage,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Stream agent responses via Server-Sent Events.

    Events emitted:
    - `thinking`     : The orchestrator is deciding which agent to route to
    - `agent_start`  : A specialized agent has started processing
    - `token`        : A single text token from the agent's response
    - `tool_call`    : An agent is calling a tool (e.g., YOLO inference, KB search)
    - `tool_result`  : Result from a tool call
    - `agent_done`   : An agent has finished processing
    - `done`         : Full response complete (includes conversation_id)
    - `error`        : An error occurred
    """

    async def event_generator() -> AsyncGenerator[dict, None]:
        try:
            # 1. Find or create conversation
            conv = None
            if request.conversation_id:
                result = await db.execute(
                    select(Conversation).where(
                        Conversation.uuid == request.conversation_id,
                        Conversation.user_id == current_user.id,
                    )
                )
                conv = result.scalar_one_or_none()

            if conv is None:
                conv = Conversation(
                    user_id=current_user.id,
                    title=request.content[:100] if request.content else "New conversation",
                )
                db.add(conv)
                await db.flush()
                await db.refresh(conv)

            # 2. Save user message and commit to release DB lock
            user_msg = Message(
                conversation_id=conv.id,
                role=MessageRole.USER,
                content=request.content,
            )
            db.add(user_msg)
            await db.flush()

            history_result = await db.execute(
                select(Message)
                .where(Message.conversation_id == conv.id)
                .order_by(Message.created_at)
                .limit(50)
            )
            messages = history_result.scalars().all()

            # Commit now to release SQLite lock before streaming
            await db.commit()

            # 3. Run the agent with streaming (DB lock released)
            yield _format_sse_event("thinking", {"message": "正在分析您的请求..."})

            try:
                from app.agents.graph import run_agent_stream

                assistant_content = ""
                tool_calls_log = []

                async for stream_event in run_agent_stream(
                    user_message=request.content,
                    conversation_history=[
                        {"role": m.role.value, "content": m.content} for m in messages
                    ],
                    image_keys=request.image_keys,
                    user_id=current_user.id,
                    session_id=conv.uuid,
                ):
                    event_type = stream_event.get("type", "token")

                    if event_type == "thinking":
                        yield _format_sse_event("thinking", {"message": stream_event.get("content", "")})
                    elif event_type == "agent_start":
                        yield _format_sse_event("agent_start", {"agent": stream_event.get("agent", ""), "message": stream_event.get("content", "")})
                    elif event_type == "token":
                        assistant_content += stream_event.get("content", "")
                        yield _format_sse_event("token", {"content": stream_event.get("content", "")})
                    elif event_type == "tool_call":
                        tool_calls_log.append(stream_event)
                        yield _format_sse_event("tool_call", {
                            "agent": stream_event.get("agent", ""),
                            "tool_name": stream_event.get("tool_name", ""),
                            "tool_input": stream_event.get("tool_input", {}),
                        })
                    elif event_type == "tool_result":
                        yield _format_sse_event("tool_result", {
                            "tool_name": stream_event.get("tool_name", ""),
                            "result": stream_event.get("content", ""),
                            "duration_ms": stream_event.get("duration_ms"),
                        })
                    elif event_type == "agent_done":
                        yield _format_sse_event("agent_done", {"agent": stream_event.get("agent", "")})
                    elif event_type == "error":
                        yield _format_sse_event("error", {"message": stream_event.get("content", "")})

                # 5. Save assistant message (new session since old one was committed)
                from app.core.database import async_session_factory as _asf
                async with _asf() as save_db:
                    assistant_msg = Message(
                        conversation_id=conv.id,
                        role=MessageRole.ASSISTANT,
                        content=assistant_content,
                        tool_calls=tool_calls_log if tool_calls_log else None,
                    )
                    save_db.add(assistant_msg)
                    await save_db.flush()
                    await save_db.commit()
                    yield _format_sse_event("done", {
                        "conversation_id": conv.uuid,
                        "message_id": assistant_msg.uuid,
                    })

            except ImportError:
                # Agent module not yet loaded — return placeholder in Chinese
                yield _format_sse_event("token", {
                    "content": "【Agent 模块正在初始化中，多Agent 系统将在 Phase 3 实现后可用】"
                })
                yield _format_sse_event("done", {"conversation_id": conv.uuid})

            except Exception as e:
                logger.exception("Agent streaming error")
                yield _format_sse_event("error", {"message": str(e)})

        except Exception as e:
            logger.exception("Chat stream error")
            yield _format_sse_event("error", {"message": f"Internal error: {str(e)}"})

    return EventSourceResponse(event_generator())


# ---------------------------------------------------------------------------
# Conversation Management (CRUD)
# ---------------------------------------------------------------------------
@router.get("/conversations")
async def list_conversations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    page: int = 1,
    page_size: int = 20,
) -> dict:
    """List conversations for the current user."""
    offset = (page - 1) * page_size

    result = await db.execute(
        select(Conversation)
        .where(Conversation.user_id == current_user.id, Conversation.is_active == True)
        .order_by(Conversation.updated_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    convs = result.scalars().all()

    items = []
    for c in convs:
        msg_count = await db.execute(select(Message).where(Message.conversation_id == c.id))
        count = len(msg_count.scalars().all())
        items.append(ConversationSummary(
            uuid=c.uuid,
            title=c.title,
            message_count=count,
            last_message_at=c.updated_at,
            is_active=c.is_active,
        ))

    return {"items": items, "page": page, "page_size": page_size}


@router.get("/conversations/{conversation_uuid}", response_model=ConversationDetail)
async def get_conversation(
    conversation_uuid: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConversationDetail:
    """Get a full conversation with all messages."""
    result = await db.execute(
        select(Conversation).where(
            Conversation.uuid == conversation_uuid,
            Conversation.user_id == current_user.id,
        )
    )
    conv = result.scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    messages_result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conv.id)
        .order_by(Message.created_at)
    )
    msgs = messages_result.scalars().all()

    return ConversationDetail(
        uuid=conv.uuid,
        title=conv.title,
        messages=[ChatResponse(
            id=m.uuid,
            conversation_id=conv.uuid,
            role=m.role.value,
            content=m.content,
            tool_calls=m.tool_calls,
            created_at=m.created_at,
        ) for m in msgs],
        is_active=conv.is_active,
        created_at=conv.created_at,
    )


@router.delete("/conversations/{conversation_uuid}")
async def delete_conversation(
    conversation_uuid: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Soft-delete a conversation."""
    result = await db.execute(
        select(Conversation).where(
            Conversation.uuid == conversation_uuid,
            Conversation.user_id == current_user.id,
        )
    )
    conv = result.scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    conv.is_active = False
    await db.flush()
    return {"message": "对话已删除"}
