"""Tests for token usage analytics API endpoint."""

from datetime import date
from datetime import datetime
from datetime import timedelta
from datetime import timezone
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from onyx.server.analytics.api import get_token_usage_analytics
from onyx.server.analytics.api import TokenUsageResponse


class TestGetTokenUsageAnalytics:
    """Tests for the token usage analytics endpoint."""

    def test_returns_correct_response_structure(self) -> None:
        """Test that endpoint returns properly structured response."""
        mock_session = MagicMock()
        mock_user = MagicMock()

        with (
            patch(
                "onyx.server.analytics.api.fetch_token_usage_analytics",
                return_value=(1000, 500, 1500, 50),
            ),
            patch(
                "onyx.server.analytics.api.fetch_daily_token_usage_analytics",
                return_value=[
                    (date(2024, 1, 1), 400, 200, 600, 20),
                    (date(2024, 1, 2), 600, 300, 900, 30),
                ],
            ),
        ):
            result = get_token_usage_analytics(
                start=datetime(2024, 1, 1, tzinfo=timezone.utc),
                end=datetime(2024, 1, 31, tzinfo=timezone.utc),
                _=mock_user,
                db_session=mock_session,
            )

            assert isinstance(result, TokenUsageResponse)
            assert result.chat_message_tokens == 1000
            assert result.tool_call_tokens == 500
            assert result.total_tokens == 1500
            assert result.total_messages == 50
            assert len(result.daily_usage) == 2

    def test_daily_usage_breakdown(self) -> None:
        """Test that daily usage data is correctly formatted."""
        mock_session = MagicMock()
        mock_user = MagicMock()

        daily_data = [
            (date(2024, 1, 1), 100, 50, 150, 5),
            (date(2024, 1, 2), 200, 100, 300, 10),
            (date(2024, 1, 3), 300, 150, 450, 15),
        ]

        with (
            patch(
                "onyx.server.analytics.api.fetch_token_usage_analytics",
                return_value=(600, 300, 900, 30),
            ),
            patch(
                "onyx.server.analytics.api.fetch_daily_token_usage_analytics",
                return_value=daily_data,
            ),
        ):
            result = get_token_usage_analytics(
                start=datetime(2024, 1, 1, tzinfo=timezone.utc),
                end=datetime(2024, 1, 3, tzinfo=timezone.utc),
                _=mock_user,
                db_session=mock_session,
            )

            assert len(result.daily_usage) == 3

            # Check first day
            day1 = result.daily_usage[0]
            assert day1.date == date(2024, 1, 1)
            assert day1.chat_message_tokens == 100
            assert day1.tool_call_tokens == 50
            assert day1.total_tokens == 150
            assert day1.total_messages == 5

            # Check last day
            day3 = result.daily_usage[2]
            assert day3.date == date(2024, 1, 3)
            assert day3.chat_message_tokens == 300
            assert day3.tool_call_tokens == 150
            assert day3.total_tokens == 450
            assert day3.total_messages == 15

    def test_default_date_range(self) -> None:
        """Test that default date range is 30 days when not specified."""
        mock_session = MagicMock()
        mock_user = MagicMock()

        with (
            patch(
                "onyx.server.analytics.api.fetch_token_usage_analytics",
                return_value=(0, 0, 0, 0),
            ) as mock_fetch,
            patch(
                "onyx.server.analytics.api.fetch_daily_token_usage_analytics",
                return_value=[],
            ),
        ):
            # Call without specifying start/end
            result = get_token_usage_analytics(
                start=None,
                end=None,
                _=mock_user,
                db_session=mock_session,
            )

            # Verify that fetch was called
            mock_fetch.assert_called_once()
            call_args = mock_fetch.call_args[0]

            # Start should be approximately 30 days ago
            start_arg = call_args[1]
            end_arg = call_args[2]

            # The difference should be approximately 30 days
            time_diff = end_arg - start_arg
            assert 29 <= time_diff.days <= 31

    def test_handles_empty_results(self) -> None:
        """Test that endpoint handles empty results gracefully."""
        mock_session = MagicMock()
        mock_user = MagicMock()

        with (
            patch(
                "onyx.server.analytics.api.fetch_token_usage_analytics",
                return_value=(0, 0, 0, 0),
            ),
            patch(
                "onyx.server.analytics.api.fetch_daily_token_usage_analytics",
                return_value=[],
            ),
        ):
            result = get_token_usage_analytics(
                start=datetime(2024, 1, 1, tzinfo=timezone.utc),
                end=datetime(2024, 1, 31, tzinfo=timezone.utc),
                _=mock_user,
                db_session=mock_session,
            )

            assert result.chat_message_tokens == 0
            assert result.tool_call_tokens == 0
            assert result.total_tokens == 0
            assert result.total_messages == 0
            assert result.daily_usage == []

    def test_custom_date_range(self) -> None:
        """Test that custom date range is passed correctly to fetchers."""
        mock_session = MagicMock()
        mock_user = MagicMock()

        custom_start = datetime(2024, 6, 1, tzinfo=timezone.utc)
        custom_end = datetime(2024, 6, 30, tzinfo=timezone.utc)

        with (
            patch(
                "onyx.server.analytics.api.fetch_token_usage_analytics",
                return_value=(0, 0, 0, 0),
            ) as mock_total,
            patch(
                "onyx.server.analytics.api.fetch_daily_token_usage_analytics",
                return_value=[],
            ) as mock_daily,
        ):
            get_token_usage_analytics(
                start=custom_start,
                end=custom_end,
                _=mock_user,
                db_session=mock_session,
            )

            # Verify both functions received the correct date range
            mock_total.assert_called_once_with(mock_session, custom_start, custom_end)
            mock_daily.assert_called_once_with(mock_session, custom_start, custom_end)
