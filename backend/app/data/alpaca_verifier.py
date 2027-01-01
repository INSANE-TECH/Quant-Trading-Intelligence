"""Alpaca IEX Market Data connection test and verification module.

Provides secure credential validation and a read-only connection test
using Alpaca's official IEX WebSocket feed:
wss://stream.data.alpaca.markets/v2/iex

Strict safety invariants:
- Read-only: Never places orders (paper or live)
- Isolation: Never modifies accounts, balances, orders, fills, or database records
- Security: Never exposes or logs full credential values
"""

import asyncio
import json
import logging
import os
import sys
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import websockets

logger = logging.getLogger(__name__)


def validate_credentials(
    api_key_id: Optional[str] = None,
    api_secret_key: Optional[str] = None,
    data_feed: Optional[str] = None,
) -> Dict[str, Any]:
    """Validate Alpaca credential presence and format without exposing values.

    Args:
        api_key_id: Optional explicit API Key ID. Defaults to env/config.
        api_secret_key: Optional explicit API Secret. Defaults to env/config.
        data_feed: Optional explicit data feed. Defaults to env/config or 'iex'.

    Returns:
        Dict with validation status and safe summary (never credential values).
    """
    # Use explicit values if provided (including empty strings), otherwise fall back to env
    key_id = api_key_id if api_key_id is not None else os.getenv("ALPACA_API_KEY_ID", "")
    secret_key = api_secret_key if api_secret_key is not None else os.getenv("ALPACA_API_SECRET_KEY", "")
    feed = (data_feed if data_feed is not None else os.getenv("ALPACA_DATA_FEED", "iex")).lower()

    errors = []

    if not key_id or key_id.strip() == "" or key_id == "your_api_key_id_here":
        errors.append("ALPACA_API_KEY_ID is missing or set to placeholder")

    if not secret_key or secret_key.strip() == "" or secret_key == "your_api_secret_key_here":
        errors.append("ALPACA_API_SECRET_KEY is missing or set to placeholder")

    if feed != "iex":
        errors.append(f"ALPACA_DATA_FEED must be 'iex' for free tier, got: '{feed}'")

    is_valid = len(errors) == 0

    return {
        "valid": is_valid,
        "feed_type": feed,
        "key_id_configured": bool(key_id and key_id != "your_api_key_id_here"),
        "key_id_prefix": f"{key_id[:4]}..." if len(key_id) >= 8 else ("configured" if key_id else "missing"),
        "secret_key_configured": bool(secret_key and secret_key != "your_api_secret_key_here"),
        "errors": errors,
    }


async def test_alpaca_iex_connection(
    api_key_id: Optional[str] = None,
    api_secret_key: Optional[str] = None,
    data_feed: Optional[str] = None,
    ws_url: str = "wss://stream.data.alpaca.markets/v2/iex",
    test_symbol: str = "SPY",
    timeout_seconds: float = 10.0,
) -> Dict[str, Any]:
    """Perform a secure, read-only authentication and market-data verification test.

    Connects to the Alpaca IEX WebSocket stream, authenticates, subscribes to
    a liquid equity symbol (default: SPY) to receive a real market-data message,
    and returns connection metadata.

    SAFETY GUARANTEES:
    - Never touches the trading API or places any order.
    - Never modifies any database, account, or portfolio state.
    - Never logs or includes full credentials in returned data or exceptions.

    Returns:
        Dict containing:
            - status: "success", "auth_failed", "timeout", or "error"
            - feed_type: str (e.g. "iex")
            - connection_status: str ("connected", "authenticated", etc.)
            - exchange_timestamp: str (ISO format from market data, if received)
            - received_timestamp: str (ISO format when received by backend)
            - symbol: str
            - message_type: str ("trade", "quote", or "bar")
            - error: Optional error description (sanitized, no secrets)
    """
    # Use explicit values if provided (including empty strings), otherwise fall back to env
    key_id = api_key_id if api_key_id is not None else os.getenv("ALPACA_API_KEY_ID", "")
    secret_key = api_secret_key if api_secret_key is not None else os.getenv("ALPACA_API_SECRET_KEY", "")
    feed = (data_feed if data_feed is not None else os.getenv("ALPACA_DATA_FEED", "iex")).lower()

    validation = validate_credentials(key_id, secret_key, feed)
    if not validation["valid"]:
        return {
            "status": "config_error",
            "feed_type": data_feed,
            "connection_status": "unconfigured",
            "exchange_timestamp": None,
            "received_timestamp": datetime.now(timezone.utc).isoformat(),
            "error": "; ".join(validation["errors"]),
        }

    received_time = None
    exchange_time = None
    msg_type = None

    try:
        async with websockets.connect(
            ws_url,
            ping_interval=20,
            ping_timeout=10,
            close_timeout=5,
        ) as ws:
            # Step 1: Wait for connected message
            raw_welcome = await asyncio.wait_for(ws.recv(), timeout=timeout_seconds)
            welcome = json.loads(raw_welcome)
            logger.debug("Received welcome message from Alpaca IEX stream")

            is_connected = any(
                item.get("T") == "success" and item.get("msg") == "connected"
                for item in welcome
            ) if isinstance(welcome, list) else False

            if not is_connected:
                return {
                    "status": "error",
                    "feed_type": data_feed,
                    "connection_status": "connection_rejected",
                    "exchange_timestamp": None,
                    "received_timestamp": datetime.now(timezone.utc).isoformat(),
                    "error": f"Unexpected greeting from server: {str(welcome)[:100]}",
                }

            # Step 2: Authenticate (credentials sent over TLS, never logged)
            auth_payload = {
                "action": "auth",
                "key": key_id,
                "secret": secret_key,
            }
            await ws.send(json.dumps(auth_payload))

            raw_auth_resp = await asyncio.wait_for(ws.recv(), timeout=timeout_seconds)
            auth_resp = json.loads(raw_auth_resp)

            is_authenticated = any(
                item.get("T") == "success" and item.get("msg") == "authenticated"
                for item in auth_resp
            ) if isinstance(auth_resp, list) else False

            if not is_authenticated:
                error_msg = "Authentication failed"
                if isinstance(auth_resp, list) and len(auth_resp) > 0:
                    error_msg = auth_resp[0].get("msg", error_msg)
                return {
                    "status": "auth_failed",
                    "feed_type": data_feed,
                    "connection_status": "authentication_failed",
                    "exchange_timestamp": None,
                    "received_timestamp": datetime.now(timezone.utc).isoformat(),
                    "error": f"Alpaca auth error: {error_msg}",
                }

            # Step 3: Subscribe to quotes and trades for the test symbol
            sub_payload = {
                "action": "subscribe",
                "trades": [test_symbol],
                "quotes": [test_symbol],
            }
            await ws.send(json.dumps(sub_payload))

            # Step 4: Wait for subscription confirmation or market data message
            # Real market data includes exchange timestamp ('t' field in RFC-3339)
            raw_sub_resp = await asyncio.wait_for(ws.recv(), timeout=timeout_seconds)
            sub_resp = json.loads(raw_sub_resp)
            received_time = datetime.now(timezone.utc).isoformat()

            # Inspect if any market data was returned immediately or subscription acknowledged
            for item in (sub_resp if isinstance(sub_resp, list) else [sub_resp]):
                item_t = item.get("T")
                if item_t in ("t", "q", "b"):  # trade, quote, or bar
                    msg_type = item_t
                    exchange_time = item.get("t")
                    break

            # If the first response was just the subscription acknowledgment, listen briefly for data
            if exchange_time is None:
                try:
                    raw_data = await asyncio.wait_for(ws.recv(), timeout=min(timeout_seconds, 5.0))
                    data = json.loads(raw_data)
                    received_time = datetime.now(timezone.utc).isoformat()
                    for item in (data if isinstance(data, list) else [data]):
                        item_t = item.get("T")
                        if item_t in ("t", "q", "b"):
                            msg_type = item_t
                            exchange_time = item.get("t")
                            break
                except asyncio.TimeoutError:
                    # After-hours or low liquidity: subscription succeeded, auth verified
                    pass

            return {
                "status": "success",
                "feed_type": data_feed,
                "connection_status": "authenticated_and_subscribed",
                "symbol": test_symbol,
                "message_type": msg_type or "subscription_acknowledged",
                "exchange_timestamp": exchange_time,
                "received_timestamp": received_time or datetime.now(timezone.utc).isoformat(),
                "error": None,
            }

    except asyncio.TimeoutError:
        return {
            "status": "timeout",
            "feed_type": data_feed,
            "connection_status": "timeout",
            "exchange_timestamp": None,
            "received_timestamp": datetime.now(timezone.utc).isoformat(),
            "error": f"Connection timed out after {timeout_seconds}s",
        }
    except Exception as e:
        # Sanitize exception message to never expose credentials
        sanitized_error = str(e)
        if key_id and key_id in sanitized_error:
            sanitized_error = sanitized_error.replace(key_id, "[REDACTED_KEY]")
        if secret_key and secret_key in sanitized_error:
            sanitized_error = sanitized_error.replace(secret_key, "[REDACTED_SECRET]")

        return {
            "status": "error",
            "feed_type": data_feed,
            "connection_status": "connection_error",
            "exchange_timestamp": None,
            "received_timestamp": datetime.now(timezone.utc).isoformat(),
            "error": sanitized_error,
        }


def run_connection_test(
    test_symbol: str = "SPY",
    timeout_seconds: float = 10.0,
) -> Dict[str, Any]:
    """Synchronous convenience wrapper for test_alpaca_iex_connection."""
    return asyncio.run(
        test_alpaca_iex_connection(
            test_symbol=test_symbol,
            timeout_seconds=timeout_seconds,
        )
    )


if __name__ == "__main__":
    from app.config import (
        ALPACA_API_KEY_ID,
        ALPACA_API_SECRET_KEY,
        ALPACA_DATA_FEED,
    )

    print("=" * 60)
    print("Alpaca IEX Market Data - Credential & Connection Verification")
    print("=" * 60)

    val = validate_credentials(ALPACA_API_KEY_ID, ALPACA_API_SECRET_KEY, ALPACA_DATA_FEED)
    print(f"Data Feed:           {val['feed_type']}")
    print(f"API Key Configured:  {val['key_id_configured']} ({val['key_id_prefix']})")
    print(f"Secret Configured:   {val['secret_key_configured']}")

    if not val["valid"]:
        print("\n[!] Configuration issues:")
        for err in val["errors"]:
            print(f"    - {err}")
        print("\nPlease configure valid credentials in backend/.env or root .env")
        sys.exit(1)

    print("\nInitiating read-only connection test to Alpaca IEX WebSocket feed...")
    res = run_connection_test()

    print(f"Status:              {res['status']}")
    print(f"Connection Status:   {res['connection_status']}")
    print(f"Feed Type:           {res['feed_type']}")
    print(f"Exchange Timestamp:  {res['exchange_timestamp'] or 'N/A (outside regular market hours or quiet period)'}")
    print(f"Received Timestamp:  {res['received_timestamp']}")
    if res.get("error"):
        print(f"Error:               {res['error']}")
    print("=" * 60)
