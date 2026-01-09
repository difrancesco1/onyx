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
    Includes both chat message tokens and tool call tokens in a single query.

    Returns tuples of:
        (total_tokens, chat_tokens, tool_tokens, message_count, date)
    """
    query = (
        select(
            (
                func.coalesce(func.sum(ChatMessage.token_count), 0)
                + func.coalesce(func.sum(ToolCall.tool_call_tokens), 0)
            ).label("total_tokens"),
            func.coalesce(func.sum(ChatMessage.token_count), 0).label("chat_tokens"),
            func.coalesce(func.sum(ToolCall.tool_call_tokens), 0).label("tool_tokens"),
            func.count(func.distinct(ChatMessage.id)).label("message_count"),
            cast(ChatMessage.time_sent, Date).label("date"),
        )
        .outerjoin(ToolCall, ToolCall.parent_chat_message_id == ChatMessage.id)
        .where(
            ChatMessage.time_sent >= start,
            ChatMessage.time_sent <= end,
            ChatMessage.message_type == MessageType.ASSISTANT,
        )
        .group_by(cast(ChatMessage.time_sent, Date))
        .order_by(cast(ChatMessage.time_sent, Date))
    )

    return [
        (row.total_tokens, row.chat_tokens, row.tool_tokens, row.message_count, row.date)
        for row in db_session.execute(query).all()
    ]
