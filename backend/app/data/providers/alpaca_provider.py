"""Alpaca IEX Real-Time Market Data Provider.

Production-quality US equity market-data provider using Alpaca's FREE IEX feed.
- WebSocket streaming for real-time trades, quotes, and bars
- Automatic reconnection with exponential backoff
- Heartbeat monitoring for stale feed detection
- Trade aggregation to 1-minute OHLCV candles
- SQLite persistence via DataStorage
- Strict read-only: no order placement, no account modification
"""

import asyncio
import json
import logging
import time
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Callable, Awaitable

import pandas as pd
import websockets

from app.config import (
    ALPACA_API_KEY_ID,
    ALPACA_API_SECRET_KEY,
)
from app.data.providers.base import DataProvider
from app.data.storage import DataStorage
from app.data.alpaca_verifier import validate_credentials
from app.database.models import Candle, PriceAdjustmentStatus

logger = logging.getLogger(__name__)


class AlpacaMarketDataProvider(DataProvider):
    """Alpaca IEX WebSocket Market Data Provider.

    Connects to wss://stream.data.alpaca.markets/v2/iex for real-time
    trade, quote, and bar data. Aggregates trades into 1-minute OHLCV
    candles and persists them to SQLite.

    Safety guarantees:
    - Read-only: never places orders or modifies accounts
    - Credentials never logged or exposed
    - Automatic reconnection with exponential backoff
    """

    def __init__(
        self,
        api_key_id: Optional[str] = None,
        api_secret_key: Optional[str] = None,
        data_feed: str = "iex",
        ws_url: str = "wss://stream.data.alpaca.markets/v2/iex",
        storage: Optional[DataStorage] = None,
        symbols: Optional[List[str]] = None,
        reconnect_base_delay: float = 1.0,
        reconnect_max_delay: float = 60.0,
        heartbeat_interval: float = 30.0,
        stale_feed_threshold: float = 60.0,
    ):
        """Initialize the Alpaca IEX provider.

        Args:
            api_key_id: Alpaca API Key ID (defaults to env/config)
            api_secret_key: Alpaca API Secret Key (defaults to env/config)
            data_feed: Data feed type ("iex" for free tier)
            ws_url: WebSocket endpoint URL
            storage: DataStorage instance for persistence
            symbols: List of symbols to subscribe to (defaults to empty, subscribe later)
            reconnect_base_delay: Base delay for exponential backoff (seconds)
            reconnect_max_delay: Maximum reconnection delay (seconds)
            heartbeat_interval: Expected server heartbeat interval (seconds)
            stale_feed_threshold: Time without data before considering feed stale (seconds)
        """
        # Use explicit values if provided, otherwise fall back to config
        self._api_key_id = api_key_id if api_key_id is not None else ALPACA_API_KEY_ID
        self._api_secret_key = api_secret_key if api_secret_key is not None else ALPACA_API_SECRET_KEY
        self._data_feed = data_feed
        self._ws_url = ws_url
        self._storage = storage or DataStorage()
        self._symbols = symbols or []

        # Reconnection configuration
        self._reconnect_base_delay = reconnect_base_delay
        self._reconnect_max_delay = reconnect_max_delay
        self._heartbeat_interval = heartbeat_interval
        self._stale_feed_threshold = stale_feed_threshold

        # Connection state
        self._ws: Optional[websockets.WebSocketClientProtocol] = None
        self._running = False
        self._connected = False
        self._authenticated = False
        self._subscribed_symbols: set = set()
        self._last_message_time: float = 0.0
        self._last_heartbeat_time: float = 0.0
        self._reconnect_attempt = 0
        self._tasks: List[asyncio.Task] = []

        # Trade aggregation buffers (symbol -> list of trades in current minute)
        self._trade_buffers: Dict[str, List[Dict]] = defaultdict(list)
        self._current_minute: Dict[str, int] = {}

        # Callbacks
        self._on_trade: Optional[Callable[[Dict], Awaitable[None]]] = None
        self._on_quote: Optional[Callable[[Dict], Awaitable[None]]] = None
        self._on_bar: Optional[Callable[[Dict], Awaitable[None]]] = None
        self._on_candle: Optional[Callable[[Candle], Awaitable[None]]] = None
        self._on_status_change: Optional[Callable[[str], Awaitable[None]]] = None

    @property
    def name(self) -> str:
        return "alpaca_iex"

    def get_supported_exchanges(self) -> List[str]:
        """Alpaca IEX supports US exchanges."""
        return ["NASDAQ", "NYSE", "NYSEARCA", "BATS", "IEX"]

    def normalize_ticker(self, symbol: str, exchange: str) -> str:
        """Normalize ticker for Alpaca (US symbols used as-is)."""
        symbol = symbol.strip().upper()
        # Alpaca uses plain symbols for US equities
        return symbol

    async def connect(self) -> bool:
        """Establish WebSocket connection and authenticate.

        Returns:
            True if connection and authentication successful
        """
        validation = validate_credentials(
            self._api_key_id, self._api_secret_key, self._data_feed
        )
        if not validation["valid"]:
            logger.error(f"Invalid credentials: {validation['errors']}")
            return False

        try:
            self._ws = await websockets.connect(
                self._ws_url,
                ping_interval=20,
                ping_timeout=10,
                close_timeout=5,
            )

            # Wait for welcome message
            raw_welcome = await asyncio.wait_for(self._ws.recv(), timeout=10.0)
            welcome = json.loads(raw_welcome)

            is_connected = any(
                item.get("T") == "success" and item.get("msg") == "connected"
                for item in welcome
            ) if isinstance(welcome, list) else False

            if not is_connected:
                logger.error(f"Connection rejected: {welcome}")
                await self._ws.close()
                return False

            self._connected = True
            await self._notify_status("connected")

            # Authenticate
            auth_payload = {
                "action": "auth",
                "key": self._api_key_id,
                "secret": self._api_secret_key,
            }
            await self._ws.send(json.dumps(auth_payload))

            raw_auth_resp = await asyncio.wait_for(self._ws.recv(), timeout=10.0)
            auth_resp = json.loads(raw_auth_resp)

            is_authenticated = any(
                item.get("T") == "success" and item.get("msg") == "authenticated"
                for item in auth_resp
            ) if isinstance(auth_resp, list) else False

            if not is_authenticated:
                error_msg = "Authentication failed"
                if isinstance(auth_resp, list) and len(auth_resp) > 0:
                    error_msg = auth_resp[0].get("msg", error_msg)
                logger.error(f"Authentication failed: {error_msg}")
                await self._ws.close()
                return False

            self._authenticated = True
            await self._notify_status("authenticated")

            # Subscribe to symbols if any
            if self._symbols:
                await self.subscribe(self._symbols)

            # Start background tasks
            self._running = True
            self._tasks = [
                asyncio.create_task(self._message_loop()),
                asyncio.create_task(self._heartbeat_monitor()),
                asyncio.create_task(self._stale_feed_monitor()),
            ]

            self._reconnect_attempt = 0
            self._last_message_time = time.time()
            self._last_heartbeat_time = time.time()

            logger.info("Alpaca IEX connection established and authenticated")
            await self._notify_status("running")
            return True

        except Exception as e:
            logger.error(f"Connection failed: {e}")
            self._connected = False
            self._authenticated = False
            await self._notify_status("error")
            return False

    async def disconnect(self) -> None:
        """Gracefully disconnect from the WebSocket."""
        self._running = False

        # Cancel background tasks
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks = []

        # Flush any pending trade buffers
        await self._flush_all_buffers()

        # Close WebSocket
        if self._ws:
            try:
                await self._ws.close()
            except Exception:
                pass
            self._ws = None

        self._connected = False
        self._authenticated = False
        await self._notify_status("disconnected")
        logger.info("Alpaca IEX disconnected")

    async def subscribe(self, symbols: List[str]) -> bool:
        """Subscribe to real-time data for symbols.

        Args:
            symbols: List of symbols to subscribe to (trades and quotes)

        Returns:
            True if subscription successful
        """
        if not self._ws or not self._authenticated:
            logger.warning("Cannot subscribe: not connected or not authenticated")
            return False

        # Normalize symbols
        normalized = [self.normalize_ticker(s, "") for s in symbols]
        new_symbols = [s for s in normalized if s not in self._subscribed_symbols]

        if not new_symbols:
            return True

        sub_payload = {
            "action": "subscribe",
            "trades": new_symbols,
            "quotes": new_symbols,
        }
        await self._ws.send(json.dumps(sub_payload))

        # Wait for subscription acknowledgment
        try:
            raw_sub = await asyncio.wait_for(self._ws.recv(), timeout=5.0)
            sub_resp = json.loads(raw_sub)
            for item in sub_resp if isinstance(sub_resp, list) else [sub_resp]:
                if item.get("T") == "success" and item.get("msg") == "subscribed":
                    self._subscribed_symbols.update(new_symbols)
                    logger.info(f"Subscribed to: {new_symbols}")
                    return True
        except asyncio.TimeoutError:
            logger.warning("Subscription acknowledgment timeout")
            return False

        return False

    async def unsubscribe(self, symbols: List[str]) -> bool:
        """Unsubscribe from symbols.

        Args:
            symbols: List of symbols to unsubscribe from

        Returns:
            True if unsubscription successful
        """
        if not self._ws or not self._authenticated:
            return True

        normalized = [self.normalize_ticker(s, "") for s in symbols]
        to_remove = [s for s in normalized if s in self._subscribed_symbols]

        if not to_remove:
            return True

        unsub_payload = {
            "action": "unsubscribe",
            "trades": to_remove,
            "quotes": to_remove,
        }
        await self._ws.send(json.dumps(unsub_payload))

        self._subscribed_symbols.difference_update(to_remove)
        logger.info(f"Unsubscribed from: {to_remove}")
        return True

    async def _message_loop(self) -> None:
        """Main message processing loop."""
        while self._running and self._ws:
            try:
                raw = await asyncio.wait_for(self._ws.recv(), timeout=1.0)
                self._last_message_time = time.time()
                await self._process_message(raw)
            except asyncio.TimeoutError:
                continue
            except websockets.ConnectionClosed:
                logger.warning("WebSocket connection closed")
                if self._running:
                    await self._handle_reconnect()
                break
            except Exception as e:
                logger.error(f"Message loop error: {e}")
                if self._running:
                    await self._handle_reconnect()
                break

    async def _process_message(self, raw: str) -> None:
        """Process incoming WebSocket message."""
        try:
            data = json.loads(raw)
            messages = data if isinstance(data, list) else [data]

            for msg in messages:
                msg_type = msg.get("T")

                if msg_type == "success":
                    if msg.get("msg") == "subscribed":
                        logger.debug(f"Subscription confirmed: {msg}")
                    elif msg.get("msg") == "unsubscribed":
                        logger.debug(f"Unsubscription confirmed: {msg}")

                elif msg_type == "error":
                    logger.warning(f"Server error: {msg}")

                elif msg_type == "t":  # Trade
                    await self._handle_trade(msg)

                elif msg_type == "q":  # Quote
                    await self._handle_quote(msg)

                elif msg_type == "b":  # Bar (minute aggregate from Alpaca)
                    await self._handle_bar(msg)

                elif msg_type == "h":  # Heartbeat
                    self._last_heartbeat_time = time.time()

        except json.JSONDecodeError:
            logger.warning(f"Failed to parse message: {raw[:100]}")

    async def _handle_trade(self, trade: Dict) -> None:
        """Process a trade message and aggregate to 1-minute candles."""
        symbol = trade.get("S")
        if not symbol:
            return

        # Parse trade timestamp
        trade_time_str = trade.get("t")
        if not trade_time_str:
            return

        try:
            # Parse RFC3339 timestamp
            trade_time = datetime.fromisoformat(trade_time_str.replace("Z", "+00:00"))
            if trade_time.tzinfo is None:
                trade_time = trade_time.replace(tzinfo=timezone.utc)
        except Exception:
            trade_time = datetime.now(timezone.utc)

        # Get minute bucket (truncated to minute)
        minute_key = int(trade_time.timestamp() // 60)

        price = float(trade.get("p", 0))
        size = int(trade.get("s", 0))

        # Add to buffer
        self._trade_buffers[symbol].append({
            "price": price,
            "size": size,
            "timestamp": trade_time,
        })

        # Check if we moved to a new minute
        current_minute = self._current_minute.get(symbol, -1)
        if minute_key > current_minute and current_minute != -1:
            # Flush previous minute's buffer
            await self._flush_buffer(symbol, current_minute)

        self._current_minute[symbol] = minute_key

        # Call trade callback if set
        if self._on_trade:
            await self._on_trade(trade)

    async def _handle_quote(self, quote: Dict) -> None:
        """Process a quote message."""
        if self._on_quote:
            await self._on_quote(quote)

    async def _handle_bar(self, bar: Dict) -> None:
        """Process a bar message (1-minute aggregate from Alpaca)."""
        symbol = bar.get("S")
        if not symbol:
            return

        # Convert Alpaca bar to our Candle format
        try:
            bar_time_str = bar.get("t")
            if bar_time_str:
                bar_time = datetime.fromisoformat(bar_time_str.replace("Z", "+00:00"))
                if bar_time.tzinfo is None:
                    bar_time = bar_time.replace(tzinfo=timezone.utc)
            else:
                bar_time = datetime.now(timezone.utc)

            instrument = self._storage.get_instrument_by_symbol(symbol, provider="alpaca")
            if instrument:
                candle = Candle(
                    instrument_id=instrument["instrument_id"],
                    trading_date=bar_time.date(),
                    open=float(bar.get("o", 0)),
                    high=float(bar.get("h", 0)),
                    low=float(bar.get("l", 0)),
                    close=float(bar.get("c", 0)),
                    volume=int(bar.get("v", 0)),
                    adjusted_close=None,
                    price_adjustment=PriceAdjustmentStatus.UNADJUSTED,
                    data_source="alpaca_iex",
                    retrieval_timestamp=datetime.utcnow(),
                )
                self._storage.upsert_candle(candle)

                if self._on_candle:
                    await self._on_candle(candle)
        except Exception as e:
            logger.error(f"Error processing bar for {symbol}: {e}")

        if self._on_bar:
            await self._on_bar(bar)

    async def _flush_buffer(self, symbol: str, minute_key: int) -> None:
        """Flush trade buffer for a symbol/minute and create 1-minute candle."""
        trades = self._trade_buffers.get(symbol, [])
        if not trades:
            return

        # Filter trades for this minute
        minute_start = datetime.fromtimestamp(minute_key * 60, tz=timezone.utc)
        minute_end = datetime.fromtimestamp((minute_key + 1) * 60, tz=timezone.utc)

        minute_trades = [
            t for t in trades
            if minute_start <= t["timestamp"] < minute_end
        ]

        if not minute_trades:
            return

        # Calculate OHLCV
        prices = [t["price"] for t in minute_trades]
        volumes = [t["size"] for t in minute_trades]

        ohlcv = {
            "open": prices[0],
            "high": max(prices),
            "low": min(prices),
            "close": prices[-1],
            "volume": sum(volumes),
        }

        # Get or create instrument
        instrument = self._storage.get_instrument_by_symbol(symbol, provider="alpaca")
        if not instrument:
            # Create instrument record
            from app.database.models import Instrument, AssetType
            new_inst = Instrument(
                symbol=symbol,
                name=symbol,
                exchange="NASDAQ",
                country="US",
                currency="USD",
                asset_type=AssetType.EQUITY,
                provider="alpaca",
                timezone="America/New_York",
                is_active=True,
            )
            instrument_id = self._storage.upsert_instrument(new_inst)
        else:
            instrument_id = instrument["instrument_id"]

        # Create and store candle
        candle = Candle(
            instrument_id=instrument_id,
            trading_date=minute_start.date(),
            open=ohlcv["open"],
            high=ohlcv["high"],
            low=ohlcv["low"],
            close=ohlcv["close"],
            volume=ohlcv["volume"],
            adjusted_close=None,
            price_adjustment=PriceAdjustmentStatus.UNADJUSTED,
            data_source="alpaca_iex",
            retrieval_timestamp=datetime.utcnow(),
        )

        self._storage.upsert_candle(candle)

        if self._on_candle:
            await self._on_candle(candle)

        logger.debug(f"Created 1-min candle for {symbol}: O={ohlcv['open']:.2f} H={ohlcv['high']:.2f} L={ohlcv['low']:.2f} C={ohlcv['close']:.2f} V={ohlcv['volume']}")

        # Remove flushed trades from buffer
        self._trade_buffers[symbol] = [
            t for t in trades
            if t["timestamp"] >= minute_end
        ]

    async def _flush_all_buffers(self) -> None:
        """Flush all pending trade buffers on disconnect."""
        for symbol, minute_key in self._current_minute.items():
            await self._flush_buffer(symbol, minute_key)

    async def _heartbeat_monitor(self) -> None:
        """Monitor for server heartbeats."""
        while self._running:
            await asyncio.sleep(self._heartbeat_interval)
            if self._running:
                elapsed = time.time() - self._last_heartbeat_time
                if elapsed > self._heartbeat_interval * 2:
                    logger.warning(f"No heartbeat for {elapsed:.1f}s")

    async def _stale_feed_monitor(self) -> None:
        """Monitor for stale data feed."""
        while self._running:
            await asyncio.sleep(10)
            if self._running:
                elapsed = time.time() - self._last_message_time
                if elapsed > self._stale_feed_threshold:
                    logger.warning(f"Feed stale for {elapsed:.1f}s, triggering reconnect")
                    await self._handle_reconnect()
                    break

    async def _handle_reconnect(self) -> None:
        """Handle reconnection with exponential backoff."""
        if not self._running:
            return

        logger.info("Initiating reconnection...")
        await self._notify_status("reconnecting")

        # Close existing connection
        if self._ws:
            try:
                await self._ws.close()
            except Exception:
                pass
            self._ws = None

        self._connected = False
        self._authenticated = False

        # Exponential backoff
        delay = min(
            self._reconnect_base_delay * (2 ** self._reconnect_attempt),
            self._reconnect_max_delay
        )
        self._reconnect_attempt += 1

        logger.info(f"Reconnecting in {delay:.1f}s (attempt {self._reconnect_attempt})")
        await asyncio.sleep(delay)

        # Attempt reconnection
        if self._running:
            success = await self.connect()
            if not success:
                # Schedule another reconnect
                asyncio.create_task(self._handle_reconnect())

    async def _notify_status(self, status: str) -> None:
        """Notify status change callback."""
        if self._on_status_change:
            try:
                await self._on_status_change(status)
            except Exception as e:
                logger.error(f"Status callback error: {e}")

    # Callback setters
    def set_on_trade(self, callback: Callable[[Dict], Awaitable[None]]) -> None:
        self._on_trade = callback

    def set_on_quote(self, callback: Callable[[Dict], Awaitable[None]]) -> None:
        self._on_quote = callback

    def set_on_bar(self, callback: Callable[[Dict], Awaitable[None]]) -> None:
        self._on_bar = callback

    def set_on_candle(self, callback: Callable[[Candle], Awaitable[None]]) -> None:
        self._on_candle = callback

    def set_on_status_change(self, callback: Callable[[str], Awaitable[None]]) -> None:
        self._on_status_change = callback

    # DataProvider abstract methods (for historical data - not implemented for IEX)
    def fetch_historical(
        self,
        symbol: str,
        start_date: str,
        end_date: str,
        exchange: str = "",
    ) -> Optional[pd.DataFrame]:
        """IEX free tier doesn't provide historical data via WebSocket.
        Use Polygon or paid Alpaca tier for historical data.
        """
        logger.warning("fetch_historical not supported on IEX free tier WebSocket")
        return None

    def health_check(self) -> Dict[str, Any]:
        """Perform health check."""
        return {
            "name": self.name,
            "status": "healthy" if self._connected and self._authenticated else "unhealthy",
            "connected": self._connected,
            "authenticated": self._authenticated,
            "subscribed_symbols": list(self._subscribed_symbols),
            "last_message_age": time.time() - self._last_message_time if self._last_message_time else None,
            "reconnect_attempts": self._reconnect_attempt,
        }

    async def run_forever(self, symbols: List[str]) -> None:
        """Convenience method to connect, subscribe, and run indefinitely.

        Args:
            symbols: List of symbols to subscribe to
        """
        self._symbols = [self.normalize_ticker(s, "") for s in symbols]

        if not await self.connect():
            raise RuntimeError("Failed to connect to Alpaca IEX")

        try:
            # Keep running until cancelled
            while self._running:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            pass
        finally:
            await self.disconnect()