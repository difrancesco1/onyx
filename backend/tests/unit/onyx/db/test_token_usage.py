"""Unit tests for token usage analytics."""

from datetime import date
from datetime import datetime
from datetime import timezone
from unittest.mock import MagicMock

from onyx.db.token_usage import fetch_token_usage_analytics


class TestFetchTokenUsageAnalytics:
    """Tests for fetch_token_usage_analytics function."""

    def test_returns_empty_list_when_no_data(self) -> None:
        """Test that empty list is returned when no messages exist."""
        mock_session = MagicMock()
        mock_session.execute.return_value.all.return_value = []

        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 1, 31, tzinfo=timezone.utc)

        result = fetch_token_usage_analytics(mock_session, start, end)

        assert result == []
        mock_session.execute.assert_called_once()

    def test_returns_correct_token_counts(self) -> None:
        """Test that token counts are correctly returned from the joined query."""
        mock_session = MagicMock()

        # Mock result row with chat and tool tokens combined
        result_row = MagicMock()
        result_row.date = date(2024, 1, 15)
        result_row.total_tokens = 2000
        result_row.chat_tokens = 1500
        result_row.tool_tokens = 500
        result_row.message_count = 10

        mock_session.execute.return_value.all.return_value = [result_row]

        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 1, 31, tzinfo=timezone.utc)

        result = fetch_token_usage_analytics(mock_session, start, end)

        assert len(result) == 1
        total_tokens, chat_tokens, tool_tokens, message_count, result_date = result[0]
        assert total_tokens == 2000
        assert chat_tokens == 1500
        assert tool_tokens == 500
        assert message_count == 10
        assert result_date == date(2024, 1, 15)

    def test_returns_zero_tool_tokens_when_no_tool_calls(self) -> None:
        """Test that tool tokens are zero when there are no tool calls."""
        mock_session = MagicMock()

        result_row = MagicMock()
        result_row.date = date(2024, 1, 15)
        result_row.total_tokens = 1500
        result_row.chat_tokens = 1500
        result_row.tool_tokens = 0
        result_row.message_count = 10

        mock_session.execute.return_value.all.return_value = [result_row]

        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 1, 31, tzinfo=timezone.utc)

        result = fetch_token_usage_analytics(mock_session, start, end)

        assert len(result) == 1
        total_tokens, chat_tokens, tool_tokens, message_count, result_date = result[0]
        assert total_tokens == 1500
        assert chat_tokens == 1500
        assert tool_tokens == 0
        assert message_count == 10

    def test_handles_multiple_dates(self) -> None:
        """Test that multiple dates are handled correctly."""
        mock_session = MagicMock()

        result_row1 = MagicMock()
        result_row1.date = date(2024, 1, 14)
        result_row1.total_tokens = 1000
        result_row1.chat_tokens = 1000
        result_row1.tool_tokens = 0
        result_row1.message_count = 5

        result_row2 = MagicMock()
        result_row2.date = date(2024, 1, 15)
        result_row2.total_tokens = 2300
        result_row2.chat_tokens = 2000
        result_row2.tool_tokens = 300
        result_row2.message_count = 8

        mock_session.execute.return_value.all.return_value = [result_row1, result_row2]

        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 1, 31, tzinfo=timezone.utc)

        result = fetch_token_usage_analytics(mock_session, start, end)

        assert len(result) == 2

        # First date
        total_tokens, chat_tokens, tool_tokens, message_count, result_date = result[0]
        assert result_date == date(2024, 1, 14)
        assert total_tokens == 1000
        assert chat_tokens == 1000
        assert tool_tokens == 0
        assert message_count == 5

        # Second date
        total_tokens, chat_tokens, tool_tokens, message_count, result_date = result[1]
        assert result_date == date(2024, 1, 15)
        assert total_tokens == 2300
        assert chat_tokens == 2000
        assert tool_tokens == 300
        assert message_count == 8

    def test_single_query_execution(self) -> None:
        """Test that only a single query is executed."""
        mock_session = MagicMock()
        mock_session.execute.return_value.all.return_value = []

        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 1, 31, tzinfo=timezone.utc)

        fetch_token_usage_analytics(mock_session, start, end)

        # Should only execute one query (the joined query)
        assert mock_session.execute.call_count == 1
