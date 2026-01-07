"""
Chat Analytics API

Provides aggregate chat statistics including message counts, feedback ratios,
token usage, and persona usage with period-over-period comparison.
"""

from datetime import datetime
from datetime import timedelta
from datetime import timezone
from typing import Any

from fastapi import APIRouter
from fastapi import Depends
from fastapi import Query
from sqlalchemy.orm import Session

from onyx.auth.users import current_admin_user
from onyx.db.chat import get_chat_analytics_for_period
from onyx.db.engine.sql_engine import get_session
from onyx.db.models import User
from onyx.server.manage.models import ChatAnalyticsResponse
from onyx.server.manage.models import PeriodComparison
from onyx.server.manage.models import PersonaUsageStat

router = APIRouter(prefix="/manage")

def _calculate_percent_change(current: float, previous: float) -> float | None:
    """
    Calculate percentage change from previous to current value.
    Returns None if previous is 0 to avoid division by zero.
    """
    if previous == 0:
        return None
    return round((current - previous) / previous * 100, 2)


def _calculate_feedback_score(positive: int, negative: int) -> float | None:
    """
    Calculate feedback score as positive / total.
    Returns None if there's no feedback.
    """
    total = positive + negative
    if total == 0:
        return None
    return round(positive / total, 4)


def _calculate_feedback_score_change(
    current_score: float | None, previous_score: float | None
) -> float | None:
    """
    Calculate percentage change between two feedback scores.
    Returns None if either score is None or previous is 0.
    """
    if current_score is None or previous_score is None:
        return None
    if previous_score == 0:
        return None
    return round((current_score - previous_score) / previous_score * 100, 2)


def _get_analytics_date_ranges(
    days: int,
) -> tuple[datetime, datetime, datetime, datetime]:
    """
    Calculate current and previous period date ranges.

    Returns:
        Tuple of (current_start, current_end, previous_start, previous_end)
    """
    end_date = datetime.now(tz=timezone.utc)
    start_date = end_date - timedelta(days=days)
    prev_end = start_date
    prev_start = prev_end - timedelta(days=days)
    return start_date, end_date, prev_start, prev_end


def _build_period_comparison(
    current_stats: dict[str, Any],
    previous_stats: dict[str, Any],
    prev_start: datetime,
    prev_end: datetime,
) -> PeriodComparison:
    """
    Build a PeriodComparison object from current and previous period stats.
    """
    current_feedback_score = _calculate_feedback_score(
        current_stats["positive_feedback"],
        current_stats["negative_feedback"],
    )
    previous_feedback_score = _calculate_feedback_score(
        previous_stats["positive_feedback"],
        previous_stats["negative_feedback"],
    )

    feedback_score_change_pct = _calculate_feedback_score_change(
        current_feedback_score, previous_feedback_score
    )

    return PeriodComparison(
        period_start=prev_start,
        period_end=prev_end,
        total_sessions=previous_stats["total_sessions"],
        total_messages=previous_stats["total_messages"],
        total_tokens=previous_stats["total_tokens"],
        positive_feedback=previous_stats["positive_feedback"],
        negative_feedback=previous_stats["negative_feedback"],
        sessions_change_pct=_calculate_percent_change(
            current_stats["total_sessions"], previous_stats["total_sessions"]
        ),
        messages_change_pct=_calculate_percent_change(
            current_stats["total_messages"], previous_stats["total_messages"]
        ),
        tokens_change_pct=_calculate_percent_change(
            current_stats["total_tokens"], previous_stats["total_tokens"]
        ),
        feedback_score_change_pct=feedback_score_change_pct,
    )


def _convert_to_persona_usage_stats(
    raw_personas: list[dict[str, Any]],
) -> list[PersonaUsageStat]:
    """Convert raw persona data from DB query to PersonaUsageStat objects."""
    return [
        PersonaUsageStat(
            persona_id=p["persona_id"],
            persona_name=p["persona_name"],
            session_count=p["session_count"],
        )
        for p in raw_personas
    ]


def _build_analytics_response(
    current_stats: dict[str, Any],
    start_date: datetime,
    end_date: datetime,
    comparison: PeriodComparison,
) -> ChatAnalyticsResponse:
    """Build the final ChatAnalyticsResponse from processed stats."""
    feedback_score = _calculate_feedback_score(
        current_stats["positive_feedback"],
        current_stats["negative_feedback"],
    )

    return ChatAnalyticsResponse(
        period_start=start_date,
        period_end=end_date,
        total_sessions=current_stats["total_sessions"],
        total_messages=current_stats["total_messages"],
        total_tokens=current_stats["total_tokens"],
        positive_feedback=current_stats["positive_feedback"],
        negative_feedback=current_stats["negative_feedback"],
        feedback_score=feedback_score,
        messages_by_date=current_stats["messages_by_date"],
        top_personas=_convert_to_persona_usage_stats(current_stats["top_personas"]),
        comparison=comparison,
    )

@router.get("/admin/chat-analytics")
def get_chat_analytics(
    days: int = Query(default=30, ge=1, le=365, description="Number of days to analyze"),
    _: User = Depends(current_admin_user),
    db_session: Session = Depends(get_session),
) -> ChatAnalyticsResponse:
    """
    Get aggregate chat analytics for the specified time period.

    Returns statistics including message counts, feedback ratios, token usage,
    and top personas. Also includes comparison metrics against the equivalent
    previous period (e.g., if days=7, compares last 7 days vs the 7 days before).
    """
    start_date, end_date, prev_start, prev_end = _get_analytics_date_ranges(days)

    current_stats = get_chat_analytics_for_period(db_session, start_date, end_date)
    previous_stats = get_chat_analytics_for_period(db_session, prev_start, prev_end)

    # Build comparison with percentage changes
    comparison = _build_period_comparison(
        current_stats, previous_stats, prev_start, prev_end
    )

    return _build_analytics_response(current_stats, start_date, end_date, comparison)

