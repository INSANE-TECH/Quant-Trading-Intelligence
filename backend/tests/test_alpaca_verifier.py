"""Tests for Alpaca IEX credential validation and connection test."""

import asyncio
import json
import os
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from app.data.alpaca_verifier import (
    validate_credentials,
    test_alpaca_iex_connection as run_connection_test,
)


class TestValidateCredentials:
    """Tests for credential validation without exposing values."""

    def test_valid_credentials(self):
        """Valid credentials return valid=True with safe summary."""
        result = validate_credentials(
            api_key_id="PK1234567890ABCDEF",
            api_secret_key="secret1234567890abcdef",
            data_feed="iex",
        )
        assert result["valid"] is True
        assert result["feed_type"] == "iex"
        assert result["key_id_configured"] is True
        assert result["key_id_prefix"] == "PK12..."
        assert result["secret_key_configured"] is True
        assert result["errors"] == []

    def test_missing_api_key(self):
        """Missing API key returns valid=False with error."""
        result = validate_credentials(
            api_key_id="",
            api_secret_key="secret123",
            data_feed="iex",
        )
        assert result["valid"] is False
        assert any("API_KEY_ID" in e for e in result["errors"])

    def test_placeholder_key(self):
        """Placeholder key returns valid=False with error."""
        result = validate_credentials(
            api_key_id="your_api_key_id_here",
            api_secret_key="secret123",
            data_feed="iex",
        )
        assert result["valid"] is False
        assert any("API_KEY_ID" in e for e in result["errors"])

    def test_missing_secret(self):
        """Missing secret returns valid=False with error."""
        result = validate_credentials(
            api_key_id="PK1234567890ABCDEF",
            api_secret_key="",
            data_feed="iex",
        )
        assert result["valid"] is False
        assert any("API_SECRET_KEY" in e for e in result["errors"])

    def test_non_iex_feed(self):
        """Non-IEX feed returns valid=False with error."""
        result = validate_credentials(
            api_key_id="PK1234567890ABCDEF",
            api_secret_key="secret123",
            data_feed="sip",
        )
        assert result["valid"] is False
        assert any("must be 'iex'" in e for e in result["errors"])

    def test_safe_summary_no_full_values(self):
        """Returned summary never contains full credential values."""
        result = validate_credentials(
            api_key_id="PK1234567890ABCDEF",
            api_secret_key="supersecret123",
            data_feed="iex",
        )
        # Full key and secret never appear
        assert "PK1234567890ABCDEF" not in str(result)
        assert "supersecret123" not in str(result)
        # Only prefix is shown
        assert result["key_id_prefix"] == "PK12..."


class TestConnectionTest:
    """Tests for Alpaca IEX WebSocket connection test (mocked)."""

    @pytest.mark.asyncio
    async def test_successful_connection_and_auth(self):
        """Successful connection, auth, and market data receipt."""
        mock_ws = AsyncMock()
        mock_ws.__aenter__.return_value = mock_ws
        mock_ws.__aexit__.return_value = None

        # Welcome message -> Auth response -> Subscription response -> Market data
        mock_ws.recv.side_effect = [
            json.dumps([{"T": "success", "msg": "connected"}]),
            json.dumps([{"T": "success", "msg": "authenticated"}]),
            json.dumps([{"T": "success", "msg": "subscribed"}]),
            json.dumps([{"T": "t", "t": "2024-01-15T15:30:00.123Z", "p": 450.25, "s": 100}]),
        ]

        with patch("websockets.connect", return_value=mock_ws):
            result = await run_connection_test(
                api_key_id="PK1234567890ABCDEF",
                api_secret_key="secret1234567890abcdef",
                data_feed="iex",
                test_symbol="SPY",
                timeout_seconds=1.0,
            )

        assert result["status"] == "success"
        assert result["connection_status"] == "authenticated_and_subscribed"
        assert result["feed_type"] == "iex"
        assert result["symbol"] == "SPY"
        assert result["message_type"] == "t"
        assert result["exchange_timestamp"] == "2024-01-15T15:30:00.123Z"
        assert result["received_timestamp"] is not None
        assert result["error"] is None

    @pytest.mark.asyncio
    async def test_auth_failure(self):
        """Authentication failure returns auth_failed status."""
        mock_ws = AsyncMock()
        mock_ws.__aenter__.return_value = mock_ws
        mock_ws.__aexit__.return_value = None

        mock_ws.recv.side_effect = [
            json.dumps([{"T": "success", "msg": "connected"}]),
            json.dumps([{"T": "error", "msg": "invalid key"}]),
        ]

        with patch("websockets.connect", return_value=mock_ws):
            result = await run_connection_test(
                api_key_id="PK1234567890ABCDEF",
                api_secret_key="wrongsecret",
                data_feed="iex",
            )

        assert result["status"] == "auth_failed"
        assert result["connection_status"] == "authentication_failed"
        assert "invalid key" in result["error"].lower()

    @pytest.mark.asyncio
    async def test_connection_timeout(self):
        """Connection timeout returns timeout status."""
        mock_ws = AsyncMock()
        mock_ws.__aenter__.return_value = mock_ws
        mock_ws.__aexit__.return_value = None
        mock_ws.recv.side_effect = asyncio.TimeoutError()

        with patch("websockets.connect", return_value=mock_ws):
            result = await run_connection_test(
                api_key_id="PK1234567890ABCDEF",
                api_secret_key="secret123",
                data_feed="iex",
                timeout_seconds=0.1,
            )

        assert result["status"] == "timeout"

    @pytest.mark.asyncio
    async def test_config_error_returns_early(self):
        """Invalid config returns early without connecting."""
        result = await run_connection_test(
            api_key_id="",
            api_secret_key="",
            data_feed="iex",
        )
        assert result["status"] == "config_error"
        assert "API_KEY_ID" in result["error"] or "API_SECRET_KEY" in result["error"]

    @pytest.mark.asyncio
    async def test_sanitized_errors_no_secrets(self):
        """Exception messages never contain credentials."""
        mock_ws = AsyncMock()
        mock_ws.__aenter__.return_value = mock_ws
        mock_ws.__aexit__.return_value = None
        mock_ws.recv.side_effect = Exception("Connection failed with key PK1234567890ABCDEF")

        with patch("websockets.connect", return_value=mock_ws):
            result = await run_connection_test(
                api_key_id="PK1234567890ABCDEF",
                api_secret_key="supersecret123",
                data_feed="iex",
            )

        assert result["status"] == "error"
        assert "PK1234567890ABCDEF" not in result["error"]
        assert "supersecret123" not in result["error"]
        assert "[REDACTED_KEY]" in result["error"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
