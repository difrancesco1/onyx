import datetime
from typing import List

from fastapi import APIRouter
from fastapi import Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from onyx.auth.users import current_admin_user
from onyx.db.analytics import fetch_daily_token_usage_analytics
from onyx.db.analytics import fetch_token_usage_analytics
from onyx.db.engine.sql_engine import get_session
from onyx.db.models import User
from onyx.server.utils import PUBLIC_API_TAGS

router = APIRouter(prefix="/analytics", tags=PUBLIC_API_TAGS)


_DEFAULT_LOOKBACK_DAYS = 30


class DailyTokenUsageResponse(BaseModel):
    date: datetime.date
    chat_message_tokens: int
    tool_call_tokens: int
    total_tokens: int
    total_messages: int


class TokenUsageResponse(BaseModel):
    daily_usage: List[DailyTokenUsageResponse]
    chat_message_tokens: int
    tool_call_tokens: int
    total_tokens: int
    total_messages: int


@router.get("/admin/token-usage")
def get_token_usage_analytics(
    start: datetime.datetime | None = None,
    end: datetime.datetime | None = None,
    _: User | None = Depends(current_admin_user),
    db_session: Session = Depends(get_session),
) -> TokenUsageResponse:
    """
    Returns LLM token usage analytics for the organization.
    Includes both chat message tokens and tool call tokens for monitoring AI costs.
    """
    start = start or (
        datetime.datetime.utcnow() - datetime.timedelta(days=_DEFAULT_LOOKBACK_DAYS)
    )
    end = end or datetime.datetime.utcnow()

    # Fetch total token usage
    chat_message_tokens, tool_call_tokens, total_tokens, total_messages = (
        fetch_token_usage_analytics(db_session, start, end)
    )

    # Fetch daily token usage breakdown
    daily_data = fetch_daily_token_usage_analytics(db_session, start, end)
    daily_usage = [
        DailyTokenUsageResponse(
            date=date,
            chat_message_tokens=chat_tokens,
            tool_call_tokens=tool_tokens,
            total_tokens=total,
            total_messages=msg_count,
        )
        for date, chat_tokens, tool_tokens, total, msg_count in daily_data
    ]

    return TokenUsageResponse(
        daily_usage=daily_usage,
        chat_message_tokens=chat_message_tokens,
        tool_call_tokens=tool_call_tokens,
        total_tokens=total_tokens,
        total_messages=total_messages,
    )
