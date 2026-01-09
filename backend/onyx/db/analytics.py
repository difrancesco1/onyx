import datetime

from sqlalchemy import cast
from sqlalchemy import Date
from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy.orm import Session

from onyx.configs.constants import MessageType
from onyx.db.models import ChatMessage
from onyx.db.models import ChatSession
from onyx.db.models import ToolCall


def fetch_token_usage_analytics(
    db_session: Session,
    start: datetime.datetime,
    end: datetime.datetime,
) -> tuple[int, int, int, int]:
    """
    Gets total token usage analytics within the given time range.
    Returns tuple of (chat_message_tokens, tool_call_tokens, total_tokens, total_messages).

    Includes both:
    - Chat message tokens (from assistant responses)
    - Tool call tokens (from tool invocations)
    """
    # Query for chat message tokens (assistant responses only)
    chat_message_query = (
        select(
            func.coalesce(func.sum(ChatMessage.token_count), 0),
            func.count(ChatMessage.id),
        )
        .where(
            ChatMessage.time_sent >= start,
            ChatMessage.time_sent <= end,
            ChatMessage.message_type == MessageType.ASSISTANT,
        )
    )
    chat_result = db_session.execute(chat_message_query).one()
    chat_message_tokens = int(chat_result[0])
    total_messages = int(chat_result[1])

    # Query for tool call tokens
    tool_call_query = (
        select(func.coalesce(func.sum(ToolCall.tool_call_tokens), 0))
        .join(ChatSession, ToolCall.chat_session_id == ChatSession.id)
        .where(
            ChatSession.time_created >= start,
            ChatSession.time_created <= end,
        )
    )
    tool_call_tokens = int(db_session.execute(tool_call_query).scalar() or 0)

    total_tokens = chat_message_tokens + tool_call_tokens

    return (chat_message_tokens, tool_call_tokens, total_tokens, total_messages)


def fetch_daily_token_usage_analytics(
    db_session: Session,
    start: datetime.datetime,
    end: datetime.datetime,
) -> list[tuple[datetime.date, int, int, int, int]]:
    """
    Gets daily token usage analytics within the given time range.
    Returns list of tuples: (date, chat_message_tokens, tool_call_tokens, total_tokens, message_count).
    """
    # Query for daily chat message tokens
    chat_message_query = (
        select(
            cast(ChatMessage.time_sent, Date),
            func.coalesce(func.sum(ChatMessage.token_count), 0),
            func.count(ChatMessage.id),
        )
        .where(
            ChatMessage.time_sent >= start,
            ChatMessage.time_sent <= end,
            ChatMessage.message_type == MessageType.ASSISTANT,
        )
        .group_by(cast(ChatMessage.time_sent, Date))
        .order_by(cast(ChatMessage.time_sent, Date))
    )
    chat_results = {
        row[0]: (int(row[1]), int(row[2]))
        for row in db_session.execute(chat_message_query).all()
    }

    # Query for daily tool call tokens
    tool_call_query = (
        select(
            cast(ChatSession.time_created, Date),
            func.coalesce(func.sum(ToolCall.tool_call_tokens), 0),
        )
        .join(ChatSession, ToolCall.chat_session_id == ChatSession.id)
        .where(
            ChatSession.time_created >= start,
            ChatSession.time_created <= end,
        )
        .group_by(cast(ChatSession.time_created, Date))
        .order_by(cast(ChatSession.time_created, Date))
    )
    tool_results = {
        row[0]: int(row[1]) for row in db_session.execute(tool_call_query).all()
    }

    # Merge results by date
    all_dates = sorted(set(chat_results.keys()) | set(tool_results.keys()))
    daily_usage = []
    for date in all_dates:
        chat_tokens, message_count = chat_results.get(date, (0, 0))
        tool_tokens = tool_results.get(date, 0)
        total_tokens = chat_tokens + tool_tokens
        daily_usage.append((date, chat_tokens, tool_tokens, total_tokens, message_count))

    return daily_usage
