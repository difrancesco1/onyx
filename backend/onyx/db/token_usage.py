import datetime

from sqlalchemy import cast
from sqlalchemy import Date
from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy.orm import Session

from onyx.configs.constants import MessageType
from onyx.db.models import ChatMessage
from onyx.db.models import ToolCall


def fetch_token_usage_analytics(
    db_session: Session,
    start: datetime.datetime,
    end: datetime.datetime,
) -> list[tuple[int, int, int, int, datetime.date]]:
    """
    Gets daily token usage analytics within the given time range.
    Includes both chat message tokens and tool call tokens.

    Returns tuples of:
        (total_tokens, chat_tokens, tool_tokens, message_count, date)
    """
    # Query for chat message tokens (assistant messages only)
    chat_query = (
        select(
            func.coalesce(func.sum(ChatMessage.token_count), 0).label("chat_tokens"),
            func.count(ChatMessage.id).label("message_count"),
            cast(ChatMessage.time_sent, Date).label("date"),
        )
        .where(
            ChatMessage.time_sent >= start,
            ChatMessage.time_sent <= end,
            ChatMessage.message_type == MessageType.ASSISTANT,
        )
        .group_by(cast(ChatMessage.time_sent, Date))
    )

    # Query for tool call tokens (only top-level tool calls with parent_chat_message_id)
    # We join with ChatMessage to get the date from time_sent
    tool_query = (
        select(
            func.coalesce(func.sum(ToolCall.tool_call_tokens), 0).label("tool_tokens"),
            cast(ChatMessage.time_sent, Date).label("date"),
        )
        .join(ChatMessage, ToolCall.parent_chat_message_id == ChatMessage.id)
        .where(
            ChatMessage.time_sent >= start,
            ChatMessage.time_sent <= end,
            ToolCall.parent_chat_message_id.isnot(None),
        )
        .group_by(cast(ChatMessage.time_sent, Date))
    )

    # Execute both queries
    chat_results = {
        row.date: (row.chat_tokens, row.message_count)
        for row in db_session.execute(chat_query).all()
    }
    tool_results = {row.date: row.tool_tokens for row in db_session.execute(tool_query).all()}

    # Merge results by date
    all_dates = set(chat_results.keys()) | set(tool_results.keys())
    merged_results = []

    for date in sorted(all_dates):
        chat_tokens, message_count = chat_results.get(date, (0, 0))
        tool_tokens = tool_results.get(date, 0)
        total_tokens = chat_tokens + tool_tokens
        merged_results.append((total_tokens, chat_tokens, tool_tokens, message_count, date))

    return merged_results
