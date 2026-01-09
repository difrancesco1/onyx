import datetime
from typing import List

from fastapi import APIRouter
from fastapi import Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from onyx.auth.users import current_admin_user
from onyx.db.engine.sql_engine import get_session
from onyx.db.models import User
from onyx.db.token_usage import fetch_token_usage_analytics

router = APIRouter(prefix="/analytics")

_DEFAULT_LOOKBACK_DAYS = 30


class DailyTokenUsageResponse(BaseModel):
    date: datetime.datetime
    total_tokens: int
    chat_tokens: int
    tool_tokens: int
    total_messages: int


class TokenUsageResponse(BaseModel):
    daily_usage: List[DailyTokenUsageResponse]
    total_tokens: int
    total_chat_tokens: int
    total_tool_tokens: int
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
    Includes daily breakdown with both chat message tokens and tool call tokens.
    """
    start = start or (
        datetime.datetime.now(tz=datetime.timezone.utc)
        - datetime.timedelta(days=_DEFAULT_LOOKBACK_DAYS)
    )
    end = end or datetime.datetime.now(tz=datetime.timezone.utc)

    daily_data = fetch_token_usage_analytics(db_session, start, end)
    daily_usage = [
        DailyTokenUsageResponse(
            date=datetime.datetime.combine(date, datetime.datetime.min.time()),
            total_tokens=total_tokens,
            chat_tokens=chat_tokens,
            tool_tokens=tool_tokens,
            total_messages=message_count,
        )
        for total_tokens, chat_tokens, tool_tokens, message_count, date in daily_data
    ]

    total_tokens = sum(d.total_tokens for d in daily_usage)
    total_chat_tokens = sum(d.chat_tokens for d in daily_usage)
    total_tool_tokens = sum(d.tool_tokens for d in daily_usage)
    total_messages = sum(d.total_messages for d in daily_usage)

    return TokenUsageResponse(
        daily_usage=daily_usage,
        total_tokens=total_tokens,
        total_chat_tokens=total_chat_tokens,
        total_tool_tokens=total_tool_tokens,
        total_messages=total_messages,
    )
