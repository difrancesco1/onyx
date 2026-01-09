"""Unit tests for token usage analytics."""

from datetime import date
from datetime import datetime
from datetime import timezone
from unittest.mock import MagicMock
from unittest.mock import patch
from uuid import uuid4

import pytest

from onyx.db.analytics import fetch_daily_token_usage_analytics
from onyx.db.analytics import fetch_token_usage_analytics


class TestFetchTokenUsageAnalytics:
    """Tests for fetch_token_usage_analytics function."""

    def test_returns_zeros_when_no_data(self) -> None:
        """Test that zeros are returned when no chat messages or tool calls exist."""
        mock_session = MagicMock()
        # Mock chat message query returning (0, 0)
        mock_chat_result = MagicMock()
        mock_chat_result.__getitem__ = lambda self, key: 0 if key in (0, 1) else None
        # Mock tool call query returning 0
        mock_tool_result = 0

        def execute_side_effect(query):
            result = MagicMock()
            # Check if it's likely the chat message query (has .one() method used)
            # vs tool call query (uses .scalar())
            if hasattr(result, "one"):
                result.one.return_value = mock_chat_result
            result.scalar.return_value = mock_tool_result
            return result

        mock_session.execute.side_effect = execute_side_effect

        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 1, 31, tzinfo=timezone.utc)

        # We need to properly mock the execute calls
        mock_session.execute.return_value.one.return_value = (0, 0)
        mock_session.execute.return_value.scalar.return_value = 0

        chat_tokens, tool_tokens, total_tokens, total_messages = (
            fetch_token_usage_analytics(mock_session, start, end)
        )

        assert chat_tokens == 0
        assert tool_tokens == 0
        assert total_tokens == 0
        assert total_messages == 0

    def test_returns_correct_totals(self) -> None:
        """Test that totals are calculated correctly from chat messages and tool calls."""
        mock_session = MagicMock()

        # First call for chat messages returns (1000, 50) - 1000 tokens, 50 messages
        # Second call for tool calls returns 500 tokens
        call_count = [0]

        def execute_side_effect(query):
            result = MagicMock()
            call_count[0] += 1
            if call_count[0] == 1:
                # Chat message query
                result.one.return_value = (1000, 50)
            else:
                # Tool call query
                result.scalar.return_value = 500
            return result

        mock_session.execute.side_effect = execute_side_effect

        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 1, 31, tzinfo=timezone.utc)

        chat_tokens, tool_tokens, total_tokens, total_messages = (
            fetch_token_usage_analytics(mock_session, start, end)
        )

        assert chat_tokens == 1000
        assert tool_tokens == 500
        assert total_tokens == 1500  # 1000 + 500
        assert total_messages == 50

    def test_handles_none_values(self) -> None:
        """Test that None values from database are handled as zeros."""
        mock_session = MagicMock()

        call_count = [0]

        def execute_side_effect(query):
            result = MagicMock()
            call_count[0] += 1
            if call_count[0] == 1:
                # Chat message query with None token sum
                result.one.return_value = (None, 0)
            else:
                # Tool call query with None
                result.scalar.return_value = None
            return result

        mock_session.execute.side_effect = execute_side_effect

        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 1, 31, tzinfo=timezone.utc)

        chat_tokens, tool_tokens, total_tokens, total_messages = (
            fetch_token_usage_analytics(mock_session, start, end)
        )

        # The function should handle None by using coalesce or explicit handling
        assert chat_tokens == 0
        assert tool_tokens == 0
        assert total_tokens == 0


class TestFetchDailyTokenUsageAnalytics:
    """Tests for fetch_daily_token_usage_analytics function."""

    def test_returns_empty_list_when_no_data(self) -> None:
        """Test that empty list is returned when no data exists."""
        mock_session = MagicMock()

        # Both queries return empty results
        mock_session.execute.return_value.all.return_value = []

        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 1, 31, tzinfo=timezone.utc)

        result = fetch_daily_token_usage_analytics(mock_session, start, end)

        assert result == []

    def test_merges_chat_and_tool_data_by_date(self) -> None:
        """Test that chat message and tool call data are merged by date."""
        mock_session = MagicMock()

        day1 = date(2024, 1, 1)
        day2 = date(2024, 1, 2)
        day3 = date(2024, 1, 3)

        call_count = [0]

        def execute_side_effect(query):
            result = MagicMock()
            call_count[0] += 1
            if call_count[0] == 1:
                # Chat message query: day1 has 100 tokens/5 msgs, day2 has 200 tokens/10 msgs
                result.all.return_value = [
                    (day1, 100, 5),
                    (day2, 200, 10),
                ]
            else:
                # Tool call query: day2 has 50 tokens, day3 has 75 tokens
                result.all.return_value = [
                    (day2, 50),
                    (day3, 75),
                ]
            return result

        mock_session.execute.side_effect = execute_side_effect

        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 1, 31, tzinfo=timezone.utc)

        result = fetch_daily_token_usage_analytics(mock_session, start, end)

        # Should have 3 days of data
        assert len(result) == 3

        # Day 1: only chat messages
        assert result[0] == (day1, 100, 0, 100, 5)

        # Day 2: both chat messages and tool calls
        assert result[1] == (day2, 200, 50, 250, 10)

        # Day 3: only tool calls
        assert result[2] == (day3, 0, 75, 75, 0)

    def test_results_are_sorted_by_date(self) -> None:
        """Test that results are sorted chronologically."""
        mock_session = MagicMock()

        day1 = date(2024, 1, 1)
        day2 = date(2024, 1, 15)
        day3 = date(2024, 1, 30)

        call_count = [0]

        def execute_side_effect(query):
            result = MagicMock()
            call_count[0] += 1
            if call_count[0] == 1:
                # Chat messages in random order
                result.all.return_value = [
                    (day3, 300, 15),
                    (day1, 100, 5),
                ]
            else:
                # Tool calls
                result.all.return_value = [
                    (day2, 50),
                ]
            return result

        mock_session.execute.side_effect = execute_side_effect

        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 1, 31, tzinfo=timezone.utc)

        result = fetch_daily_token_usage_analytics(mock_session, start, end)

        # Verify chronological order
        dates = [r[0] for r in result]
        assert dates == sorted(dates)
        assert dates == [day1, day2, day3]
