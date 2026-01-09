"""Unit tests for token usage analytics."""

from datetime import date
from datetime import datetime
from datetime import timezone
from unittest.mock import MagicMock
from unittest.mock import patch
from uuid import uuid4

import pytest

from onyx.configs.constants import MessageType
from onyx.db.token_usage import fetch_token_usage_analytics


class TestFetchTokenUsageAnalytics:
    """Tests for fetch_token_usage_analytics function."""

    def test_returns_empty_list_when_no_data(self) -> None:
        """Test that empty list is returned when no messages exist."""
        mock_session = MagicMock()
        # Both queries return empty results
        mock_session.execute.return_value.all.return_value = []

        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 1, 31, tzinfo=timezone.utc)

        result = fetch_token_usage_analytics(mock_session, start, end)

        assert result == []

    def test_returns_chat_tokens_only_when_no_tool_calls(self) -> None:
        """Test that only chat tokens are returned when there are no tool calls."""
        mock_session = MagicMock()

        # Mock chat query results
        chat_result = MagicMock()
        chat_result.date = date(2024, 1, 15)
        chat_result.chat_tokens = 1500
        chat_result.message_count = 10

        # First call returns chat results, second call returns empty tool results
        mock_session.execute.return_value.all.side_effect = [
            [chat_result],  # chat query
            [],  # tool query
        ]

        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 1, 31, tzinfo=timezone.utc)

        result = fetch_token_usage_analytics(mock_session, start, end)

        assert len(result) == 1
        total_tokens, chat_tokens, tool_tokens, message_count, result_date = result[0]
        assert total_tokens == 1500
        assert chat_tokens == 1500
        assert tool_tokens == 0
        assert message_count == 10
        assert result_date == date(2024, 1, 15)

    def test_returns_tool_tokens_only_when_no_chat_messages(self) -> None:
        """Test that only tool tokens are returned when there are no chat messages."""
        mock_session = MagicMock()

        # Mock tool query results
        tool_result = MagicMock()
        tool_result.date = date(2024, 1, 15)
        tool_result.tool_tokens = 500

        # First call returns empty chat results, second call returns tool results
        mock_session.execute.return_value.all.side_effect = [
            [],  # chat query
            [tool_result],  # tool query
        ]

        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 1, 31, tzinfo=timezone.utc)

        result = fetch_token_usage_analytics(mock_session, start, end)

        assert len(result) == 1
        total_tokens, chat_tokens, tool_tokens, message_count, result_date = result[0]
        assert total_tokens == 500
        assert chat_tokens == 0
        assert tool_tokens == 500
        assert message_count == 0
        assert result_date == date(2024, 1, 15)

    def test_combines_chat_and_tool_tokens_for_same_date(self) -> None:
        """Test that chat and tool tokens are combined for the same date."""
        mock_session = MagicMock()

        # Mock chat query results
        chat_result = MagicMock()
        chat_result.date = date(2024, 1, 15)
        chat_result.chat_tokens = 1500
        chat_result.message_count = 10

        # Mock tool query results
        tool_result = MagicMock()
        tool_result.date = date(2024, 1, 15)
        tool_result.tool_tokens = 500

        mock_session.execute.return_value.all.side_effect = [
            [chat_result],
            [tool_result],
        ]

        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 1, 31, tzinfo=timezone.utc)

        result = fetch_token_usage_analytics(mock_session, start, end)

        assert len(result) == 1
        total_tokens, chat_tokens, tool_tokens, message_count, result_date = result[0]
        assert total_tokens == 2000  # 1500 + 500
        assert chat_tokens == 1500
        assert tool_tokens == 500
        assert message_count == 10
        assert result_date == date(2024, 1, 15)

    def test_handles_multiple_dates(self) -> None:
        """Test that multiple dates are handled correctly."""
        mock_session = MagicMock()

        # Mock chat query results for two dates
        chat_result1 = MagicMock()
        chat_result1.date = date(2024, 1, 14)
        chat_result1.chat_tokens = 1000
        chat_result1.message_count = 5

        chat_result2 = MagicMock()
        chat_result2.date = date(2024, 1, 15)
        chat_result2.chat_tokens = 2000
        chat_result2.message_count = 8

        # Mock tool query results for one date
        tool_result = MagicMock()
        tool_result.date = date(2024, 1, 15)
        tool_result.tool_tokens = 300

        mock_session.execute.return_value.all.side_effect = [
            [chat_result1, chat_result2],
            [tool_result],
        ]

        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 1, 31, tzinfo=timezone.utc)

        result = fetch_token_usage_analytics(mock_session, start, end)

        assert len(result) == 2

        # First date - chat only
        total_tokens, chat_tokens, tool_tokens, message_count, result_date = result[0]
        assert result_date == date(2024, 1, 14)
        assert total_tokens == 1000
        assert chat_tokens == 1000
        assert tool_tokens == 0
        assert message_count == 5

        # Second date - chat + tool
        total_tokens, chat_tokens, tool_tokens, message_count, result_date = result[1]
        assert result_date == date(2024, 1, 15)
        assert total_tokens == 2300
        assert chat_tokens == 2000
        assert tool_tokens == 300
        assert message_count == 8

    def test_results_are_sorted_by_date(self) -> None:
        """Test that results are sorted by date in ascending order."""
        mock_session = MagicMock()

        # Mock chat query results in non-sorted order
        chat_result1 = MagicMock()
        chat_result1.date = date(2024, 1, 20)
        chat_result1.chat_tokens = 100
        chat_result1.message_count = 1

        chat_result2 = MagicMock()
        chat_result2.date = date(2024, 1, 10)
        chat_result2.chat_tokens = 200
        chat_result2.message_count = 2

        chat_result3 = MagicMock()
        chat_result3.date = date(2024, 1, 15)
        chat_result3.chat_tokens = 300
        chat_result3.message_count = 3

        mock_session.execute.return_value.all.side_effect = [
            [chat_result1, chat_result2, chat_result3],
            [],
        ]

        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 1, 31, tzinfo=timezone.utc)

        result = fetch_token_usage_analytics(mock_session, start, end)

        assert len(result) == 3
        assert result[0][4] == date(2024, 1, 10)
        assert result[1][4] == date(2024, 1, 15)
        assert result[2][4] == date(2024, 1, 20)
