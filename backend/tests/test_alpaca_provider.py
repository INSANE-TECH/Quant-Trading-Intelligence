"""Tests for Alpaca IEX Market Data Provider."""

import asyncio
import json
import os
import sys
from unittest.mock import AsyncMock, patch

import pytest

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# Import after path setup
from app.data.providers.alpaca_provider import AlpacaMarketDataProvider
import app.config as config_module


def make_mock_ws():
    """Create a properly configured mock websocket."""
    mock_ws = AsyncMock()
    mock_ws.close = AsyncMock()
    mock_ws.send = AsyncMock()
    mock_ws.recv = AsyncMock()
    return mock_ws


def make_mock_connect(mock_ws):
    """Create a mock connect function that returns the mock websocket."""
    async def _connect(*args, **kwargs):
        return mock_ws
    return _connect


@pytest.fixture
def mock_websocket():
    """Create a properly configured mock websocket."""
    return make_mock_ws()


@pytest.fixture
def mock_connect(mock_websocket):
    """Mock websockets.connect to return the mock websocket."""
    return make_mock_connect(mock_websocket)


class TestAlpacaProviderInitialization:
    """Tests for provider initialization and configuration."""

    def test_default_initialization(self):
        """Provider initializes with defaults from config."""
        # The provider imports config at module load, so patch the imported values
        import app.data.providers.alpaca_provider as alpaca_provider_module
        with patch.object(alpaca_provider_module, "ALPACA_API_KEY_ID", "PK1234567890ABCDEF"):
            with patch.object(alpaca_provider_module, "ALPACA_API_SECRET_KEY", "secret1234567890abcdef"):
                provider = AlpacaMarketDataProvider()
                assert provider.name == "alpaca_iex"
                assert provider._data_feed == "iex"
                assert provider._api_key_id == "PK1234567890ABCDEF"

    def test_explicit_credentials_override_env(self):
        """Explicit credentials override environment variables."""
        with patch.object(config_module, "ALPACA_API_KEY_ID", "ENV_KEY"):
            with patch.object(config_module, "ALPACA_API_SECRET_KEY", "ENV_SECRET"):
                provider = AlpacaMarketDataProvider(
                    api_key_id="EXPLICIT_KEY",
                    api_secret_key="EXPLICIT_SECRET",
                )
                assert provider._api_key_id == "EXPLICIT_KEY"
                assert provider._api_secret_key == "EXPLICIT_SECRET"

    def test_supported_exchanges(self):
        """Returns correct supported exchanges."""
        provider = AlpacaMarketDataProvider()
        exchanges = provider.get_supported_exchanges()
        assert "NASDAQ" in exchanges
        assert "NYSE" in exchanges
        assert "IEX" in exchanges

    def test_normalize_ticker(self):
        """US tickers returned as-is."""
        provider = AlpacaMarketDataProvider()
        assert provider.normalize_ticker("spy", "") == "SPY"
        assert provider.normalize_ticker(" AAPL ", "NASDAQ") == "AAPL"
        assert provider.normalize_ticker("tsla", "NYSE") == "TSLA"


class TestAlpacaProviderConnection:
    """Tests for WebSocket connection and authentication (mocked)."""

    @pytest.mark.asyncio
    async def test_connect_success(self, mock_connect, mock_websocket):
        """Successful connection and authentication."""
        mock_websocket.recv.side_effect = [
            json.dumps([{"T": "success", "msg": "connected"}]),
            json.dumps([{"T": "success", "msg": "authenticated"}]),
        ]

        with patch("websockets.connect", side_effect=mock_connect):
            provider = AlpacaMarketDataProvider(
                api_key_id="PK1234567890ABCDEF",
                api_secret_key="secret1234567890abcdef",
            )
            result = await provider.connect()

        assert result is True
        assert provider._connected is True
        assert provider._authenticated is True
        assert mock_websocket.send.call_count == 1  # Auth payload sent

    @pytest.mark.asyncio
    async def test_connect_auth_failure(self, mock_connect, mock_websocket):
        """Authentication failure returns False."""
        mock_websocket.recv.side_effect = [
            json.dumps([{"T": "success", "msg": "connected"}]),
            json.dumps([{"T": "error", "msg": "invalid key"}]),
        ]

        with patch("websockets.connect", side_effect=mock_connect):
            provider = AlpacaMarketDataProvider(
                api_key_id="PK1234567890ABCDEF",
                api_secret_key="wrongsecret",
            )
            result = await provider.connect()

        assert result is False
        assert provider._authenticated is False

    @pytest.mark.asyncio
    async def test_connect_connection_rejected(self, mock_connect, mock_websocket):
        """Unexpected greeting returns False."""
        mock_websocket.recv.side_effect = [
            json.dumps([{"T": "error", "msg": "rate limited"}]),
        ]

        with patch("websockets.connect", side_effect=mock_connect):
            provider = AlpacaMarketDataProvider(
                api_key_id="PK1234567890ABCDEF",
                api_secret_key="secret1234567890abcdef",
            )
            result = await provider.connect()

        assert result is False

    @pytest.mark.asyncio
    async def test_connect_invalid_credentials_config_error(self):
        """Invalid credentials detected before connecting."""
        provider = AlpacaMarketDataProvider(
            api_key_id="",
            api_secret_key="",
        )
        result = await provider.connect()
        assert result is False

    @pytest.mark.asyncio
    async def test_disconnect(self, mock_connect, mock_websocket):
        """Graceful disconnect cleans up state."""
        mock_websocket.recv.side_effect = [
            json.dumps([{"T": "success", "msg": "connected"}]),
            json.dumps([{"T": "success", "msg": "authenticated"}]),
        ]

        with patch("websockets.connect", side_effect=mock_connect):
            provider = AlpacaMarketDataProvider(
                api_key_id="PK1234567890ABCDEF",
                api_secret_key="secret1234567890abcdef",
            )
            await provider.connect()
            await provider.disconnect()

        assert provider._running is False
        assert provider._connected is False
        assert provider._authenticated is False
        mock_websocket.close.assert_awaited()


class TestAlpacaProviderSubscription:
    """Tests for symbol subscription management."""

    @pytest.mark.asyncio
    async def test_subscribe_success(self, mock_connect, mock_websocket):
        """Successful subscription to symbols."""
        mock_websocket.recv.side_effect = [
            json.dumps([{"T": "success", "msg": "connected"}]),
            json.dumps([{"T": "success", "msg": "authenticated"}]),
            json.dumps([{"T": "success", "msg": "subscribed"}]),
        ]

        with patch("websockets.connect", side_effect=mock_connect):
            provider = AlpacaMarketDataProvider(
                api_key_id="PK1234567890ABCDEF",
                api_secret_key="secret1234567890abcdef",
            )
            await provider.connect()
            result = await provider.subscribe(["SPY", "AAPL"])

        assert result is True
        assert "SPY" in provider._subscribed_symbols
        assert "AAPL" in provider._subscribed_symbols

    @pytest.mark.asyncio
    async def test_subscribe_duplicate(self, mock_connect, mock_websocket):
        """Subscribing to already subscribed symbols is idempotent."""
        mock_websocket.recv.side_effect = [
            json.dumps([{"T": "success", "msg": "connected"}]),
            json.dumps([{"T": "success", "msg": "authenticated"}]),
            json.dumps([{"T": "success", "msg": "subscribed"}]),
        ]

        with patch("websockets.connect", side_effect=mock_connect):
            provider = AlpacaMarketDataProvider(
                api_key_id="PK1234567890ABCDEF",
                api_secret_key="secret1234567890abcdef",
            )
            await provider.connect()
            await provider.subscribe(["SPY"])
            result = await provider.subscribe(["SPY"])  # Duplicate

        assert result is True
        # Should not send duplicate subscription
        send_calls = mock_websocket.send.call_args_list
        subscribe_calls = [c for c in send_calls if "subscribe" in str(c)]
        assert len(subscribe_calls) == 1

    @pytest.mark.asyncio
    async def test_unsubscribe(self, mock_connect, mock_websocket):
        """Unsubscribe removes symbols."""
        mock_websocket.recv.side_effect = [
            json.dumps([{"T": "success", "msg": "connected"}]),
            json.dumps([{"T": "success", "msg": "authenticated"}]),
            json.dumps([{"T": "success", "msg": "subscribed"}]),
        ]

        with patch("websockets.connect", side_effect=mock_connect):
            provider = AlpacaMarketDataProvider(
                api_key_id="PK1234567890ABCDEF",
                api_secret_key="secret1234567890abcdef",
            )
            await provider.connect()
            await provider.subscribe(["SPY", "AAPL"])
            result = await provider.unsubscribe(["SPY"])

        assert result is True
        assert "SPY" not in provider._subscribed_symbols
        assert "AAPL" in provider._subscribed_symbols
        # Verify unsubscribe message was sent
        send_calls = mock_websocket.send.call_args_list
        unsub_calls = [c for c in send_calls if "unsubscribe" in str(c)]
        assert len(unsub_calls) == 1


class TestAlpacaProviderMessageProcessing:
    """Tests for trade, quote, and bar message handling."""

    @pytest.mark.asyncio
    async def test_trade_aggregation_to_candle(self, mock_connect, mock_websocket):
        """Trades aggregated into 1-minute OHLCV candles."""
        # Setup initial connection messages
        conn_messages = [
            json.dumps([{"T": "success", "msg": "connected"}]),
            json.dumps([{"T": "success", "msg": "authenticated"}]),
            json.dumps([{"T": "success", "msg": "subscribed"}]),
        ]
        # Trade messages - same minute then next minute
        trade_messages = [
            json.dumps([{"T": "t", "S": "SPY", "p": 450.00, "s": 100, "t": "2024-01-15T14:30:00.100Z"}]),
            json.dumps([{"T": "t", "S": "SPY", "p": 450.50, "s": 50, "t": "2024-01-15T14:30:00.500Z"}]),
            json.dumps([{"T": "t", "S": "SPY", "p": 449.75, "s": 200, "t": "2024-01-15T14:30:00.900Z"}]),
            # Trade in next minute triggers flush
            json.dumps([{"T": "t", "S": "SPY", "p": 451.00, "s": 100, "t": "2024-01-15T14:31:00.100Z"}]),
        ]
        mock_websocket.recv.side_effect = conn_messages + trade_messages + [asyncio.TimeoutError()]

        with patch("websockets.connect", side_effect=mock_connect):
            provider = AlpacaMarketDataProvider(
                api_key_id="PK1234567890ABCDEF",
                api_secret_key="secret1234567890abcdef",
            )
            candles_received = []

            async def on_candle(candle):
                candles_received.append(candle)

            provider.set_on_candle(on_candle)
            await provider.connect()
            await provider.subscribe(["SPY"])

            # Run message loop to process all messages
            async def run_message_loop():
                while provider._running:
                    try:
                        raw = await asyncio.wait_for(provider._ws.recv(), timeout=0.5)
                        await provider._process_message(raw)
                    except asyncio.TimeoutError:
                        continue
                    except Exception:
                        break

            # Run the message loop in background
            msg_task = asyncio.create_task(run_message_loop())
            await asyncio.sleep(0.2)  # Let it process messages
            provider._running = False
            try:
                await asyncio.wait_for(msg_task, timeout=1.0)
            except asyncio.TimeoutError:
                msg_task.cancel()

        assert len(candles_received) >= 1
        candle = candles_received[0]
        assert candle.instrument_id > 0
        assert candle.open == 450.00
        assert candle.high == 450.50
        assert candle.low == 449.75
        assert candle.close == 449.75  # Last trade in minute
        assert candle.volume == 350  # 100 + 50 + 200
        assert candle.data_source == "alpaca_iex"

    @pytest.mark.asyncio
    async def test_bar_message_creates_candle(self, mock_connect, mock_websocket):
        """Bar message from Alpaca creates candle directly."""
        conn_messages = [
            json.dumps([{"T": "success", "msg": "connected"}]),
            json.dumps([{"T": "success", "msg": "authenticated"}]),
            json.dumps([{"T": "success", "msg": "subscribed"}]),
        ]
        bar_message = json.dumps([{
            "T": "b", "S": "SPY", "o": 450.00, "h": 451.00,
            "l": 449.50, "c": 450.75, "v": 10000,
            "t": "2024-01-15T14:30:00Z"
        }])
        mock_websocket.recv.side_effect = conn_messages + [bar_message] + [asyncio.TimeoutError()]

        with patch("websockets.connect", side_effect=mock_connect):
            provider = AlpacaMarketDataProvider(
                api_key_id="PK1234567890ABCDEF",
                api_secret_key="secret1234567890abcdef",
            )
            candles_received = []

            async def on_candle(candle):
                candles_received.append(candle)

            provider.set_on_candle(on_candle)
            await provider.connect()
            await provider.subscribe(["SPY"])

            # Run message loop
            async def run_message_loop():
                while provider._running:
                    try:
                        raw = await asyncio.wait_for(provider._ws.recv(), timeout=0.5)
                        await provider._process_message(raw)
                    except asyncio.TimeoutError:
                        continue
                    except Exception:
                        break

            msg_task = asyncio.create_task(run_message_loop())
            await asyncio.sleep(0.2)
            provider._running = False
            try:
                await asyncio.wait_for(msg_task, timeout=1.0)
            except asyncio.TimeoutError:
                msg_task.cancel()

        assert len(candles_received) == 1
        candle = candles_received[0]
        assert candle.open == 450.00
        assert candle.high == 451.00
        assert candle.low == 449.50
        assert candle.close == 450.75
        assert candle.volume == 10000

    @pytest.mark.asyncio
    async def test_heartbeat_updates_timestamp(self, mock_connect, mock_websocket):
        """Heartbeat messages update last heartbeat time."""
        conn_messages = [
            json.dumps([{"T": "success", "msg": "connected"}]),
            json.dumps([{"T": "success", "msg": "authenticated"}]),
            json.dumps([{"T": "success", "msg": "subscribed"}]),
        ]
        heartbeat_message = json.dumps([{"T": "h"}])
        mock_websocket.recv.side_effect = conn_messages + [heartbeat_message] + [asyncio.TimeoutError()]

        with patch("websockets.connect", side_effect=mock_connect):
            provider = AlpacaMarketDataProvider(
                api_key_id="PK1234567890ABCDEF",
                api_secret_key="secret1234567890abcdef",
            )
            await provider.connect()
            await provider.subscribe(["SPY"])

            initial_heartbeat = provider._last_heartbeat_time

            # Process heartbeat
            async def run_message_loop():
                while provider._running:
                    try:
                        raw = await asyncio.wait_for(provider._ws.recv(), timeout=0.5)
                        await provider._process_message(raw)
                    except asyncio.TimeoutError:
                        continue
                    except Exception:
                        break

            msg_task = asyncio.create_task(run_message_loop())
            await asyncio.sleep(0.1)
            provider._running = False
            try:
                await asyncio.wait_for(msg_task, timeout=1.0)
            except asyncio.TimeoutError:
                msg_task.cancel()

        assert provider._last_heartbeat_time >= initial_heartbeat


class TestAlpacaProviderReconnection:
    """Tests for automatic reconnection logic."""

    @pytest.mark.asyncio
    async def test_reconnect_on_connection_closed(self, mock_connect, mock_websocket):
        """Connection closed triggers reconnection attempt."""
        # Set up mock websocket for successful initial connection AND subscription
        mock_websocket.recv.side_effect = [
            json.dumps([{"T": "success", "msg": "connected"}]),
            json.dumps([{"T": "success", "msg": "authenticated"}]),
            json.dumps([{"T": "success", "msg": "subscribed"}]),
        ]

        with patch("websockets.connect", side_effect=mock_connect):
            provider = AlpacaMarketDataProvider(
                api_key_id="PK1234567890ABCDEF",
                api_secret_key="secret1234567890abcdef",
                reconnect_base_delay=0.01,  # Fast for testing
                reconnect_max_delay=0.1,
            )
            provider._symbols = ["SPY"]
            await provider.connect()

            # Verify connected
            assert provider._connected is True
            assert provider._authenticated is True

            # Mock connect to track reconnection attempt
            connect_call_count = 0

            async def mock_connect_for_reconnect():
                nonlocal connect_call_count
                connect_call_count += 1
                return True

            provider.connect = mock_connect_for_reconnect
            provider._running = True

            # Trigger reconnection
            await provider._handle_reconnect()

            # Verify reconnection was attempted
            assert connect_call_count == 1
            assert provider._reconnect_attempt == 1

            await provider.disconnect()


class TestAlpacaProviderHealthCheck:
    """Tests for health check functionality."""

    def test_health_check_disconnected(self):
        """Health check reports unhealthy when disconnected."""
        provider = AlpacaMarketDataProvider(
            api_key_id="PK1234567890ABCDEF",
            api_secret_key="secret1234567890abcdef",
        )
        health = provider.health_check()
        assert health["status"] == "unhealthy"
        assert health["connected"] is False
        assert health["authenticated"] is False

    @pytest.mark.asyncio
    async def test_health_check_connected(self, mock_connect, mock_websocket):
        """Health check reports healthy when connected and authenticated."""
        mock_websocket.recv.side_effect = [
            json.dumps([{"T": "success", "msg": "connected"}]),
            json.dumps([{"T": "success", "msg": "authenticated"}]),
        ]

        with patch("websockets.connect", side_effect=mock_connect):
            provider = AlpacaMarketDataProvider(
                api_key_id="PK1234567890ABCDEF",
                api_secret_key="secret1234567890abcdef",
            )
            await provider.connect()
            health = provider.health_check()

        assert health["status"] == "healthy"
        assert health["connected"] is True
        assert health["authenticated"] is True
        """Health check reports healthy when connected and authenticated."""
        mock_websocket.recv.side_effect = [
            json.dumps([{"T": "success", "msg": "connected"}]),
            json.dumps([{"T": "success", "msg": "authenticated"}]),
        ]

        with patch("websockets.connect", side_effect=mock_connect):
            provider = AlpacaMarketDataProvider(
                api_key_id="PK1234567890ABCDEF",
                api_secret_key="secret1234567890abcdef",
            )
            await provider.connect()
            health = provider.health_check()

        assert health["status"] == "healthy"
        assert health["connected"] is True
        assert health["authenticated"] is True


class TestAlpacaProviderSafety:
    """Tests for safety guarantees (read-only, no credential exposure)."""

    def test_no_credentials_in_health_check(self):
        """Health check never exposes credentials."""
        provider = AlpacaMarketDataProvider(
            api_key_id="PK1234567890ABCDEF",
            api_secret_key="supersecret123",
        )
        health = provider.health_check()
        health_str = str(health)
        assert "PK1234567890ABCDEF" not in health_str
        assert "supersecret123" not in health_str

    def test_fetch_historical_not_supported(self):
        """fetch_historical returns None for IEX free tier."""
        provider = AlpacaMarketDataProvider()
        result = provider.fetch_historical("SPY", "2024-01-01", "2024-01-31")
        assert result is None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])