import asyncio
import json
import time
from typing import Dict, Set, Optional, List, Tuple
import websockets
from websockets.exceptions import ConnectionClosed

from ..config import settings
from .order_book import OrderBookManager

# Pacifica connection behavior:
# - Connection closes after 60s of inactivity
# - Connection closes after 24h lifetime
# - Need to send heartbeat to keep alive
# - Book updates every 100ms (snapshots, not deltas)

HEARTBEAT_INTERVAL_SECONDS = 30  # Send heartbeat every 30s (well under 60s timeout)
RECONNECT_TIMEOUT_SECONDS = 60   # Reconnect if no message for 60s

# Aggregation levels to subscribe to (from most granular to most aggregated)
# agg_level=1 is most precise (smallest price buckets)
# Higher values aggregate more levels together
AGG_LEVELS = [1, 2, 5, 10, 100, 1000]


class PacificaClient:
    """
    WebSocket client for Pacifica exchange order book data.
    
    Pacifica provides aggregated order book snapshots via WebSocket.
    - Updates every 100ms
    - Uses aggregation levels (1, 2, 5, 10, 100, 1000)
    - Requires explicit subscription message
    - We subscribe to multiple agg_levels and merge them for full depth
    
    Docs: wss://ws.pacifica.fi/ws
    
    Message format:
    - 'l': [bids_array, asks_array]
    - 'a': decimal string - Total amount in aggregation level
    - 'n': integer - Number of orders in aggregation level
    - 'p': decimal string - In bids: highest price in agg level; In asks: lowest price in agg level
    - 's': string - Symbol
    - 't': number - Timestamp in milliseconds
    - 'li': number - Exchange-wide nonce
    """
    
    def __init__(self, order_book_manager: OrderBookManager):
        self.manager = order_book_manager
        self._connected = False
        self._subscription_lock = asyncio.Lock()
        
        # Track subscribed symbols per agg_level
        self.subscribed_symbols: Dict[int, Set[str]] = {level: set() for level in AGG_LEVELS}
    
    async def request_subscription(self, symbol: str):
        """Request subscription to a symbol (e.g., 'SOL', 'BTC')."""
        # Subscriptions are handled per-connection based on agg_level
        pass
    
    def _parse_orderbook_message(
        self, 
        data: dict
    ) -> Tuple[str, List[Tuple[float, float]], List[Tuple[float, float]], Optional[int]]:
        """
        Parse Pacifica orderbook message.
        Returns (symbol, bids, asks, timestamp).
        
        Pacifica format:
        {
            "channel": "book",
            "data": {
                "l": [bids_array, asks_array],
                "s": "SOL",
                "t": 1749051881187,
                "li": 1559885104
            }
        }
        
        Each level: {"a": "37.86", "n": 4, "p": "157.47"}
        - a = amount (total size in aggregation level)
        - n = number of orders (not used)
        - p = price (highest for bids, lowest for asks in the aggregation bucket)
        """
        book_data = data.get("data", {})
        symbol = book_data.get("s", "")
        timestamp = book_data.get("t")
        
        levels = book_data.get("l", [[], []])
        bids_raw = levels[0] if len(levels) > 0 else []
        asks_raw = levels[1] if len(levels) > 1 else []
        
        bids = []
        asks = []
        
        # Parse bids - p is highest price in aggregation bucket
        for level in bids_raw:
            try:
                price = float(level.get("p", 0))
                size = float(level.get("a", 0))
                if price > 0 and size > 0:
                    bids.append((price, size))
            except (ValueError, TypeError):
                continue
        
        # Parse asks - p is lowest price in aggregation bucket
        for level in asks_raw:
            try:
                price = float(level.get("p", 0))
                size = float(level.get("a", 0))
                if price > 0 and size > 0:
                    asks.append((price, size))
            except (ValueError, TypeError):
                continue
        
        return symbol, bids, asks, timestamp
    
    async def _handle_message(self, message: str, agg_level: int):
        """Handle incoming WebSocket message for a specific agg_level."""
        try:
            data = json.loads(message)
            
            # Check if it's a book message
            channel = data.get("channel")
            if channel != "book":
                # Could be subscription confirmation or other message
                return None
            
            symbol, bids, asks, timestamp = self._parse_orderbook_message(data)
            
            if not symbol:
                return None
            
            # Find the internal symbol for this Pacifica symbol
            for internal_symbol, market_info in self.manager.markets.items():
                if market_info.pacifica_symbol == symbol:
                    await self.manager.update_pacifica_book(
                        symbol=internal_symbol,
                        bids=bids,
                        asks=asks,
                        timestamp=timestamp,
                        agg_level=agg_level
                    )
                    break
            
            return None
                
        except json.JSONDecodeError as e:
            print(f"[Pacifica-{agg_level}] JSON decode error: {e}")
        except Exception as e:
            print(f"[Pacifica-{agg_level}] Error handling message: {e}")
        
        return None
    
    async def _subscribe_symbol(self, ws: websockets.WebSocketClientProtocol, symbol: str, agg_level: int):
        """Send subscription message for a symbol at a specific aggregation level."""
        if not ws.open:
            return
        try:
            subscribe_msg = {
                "method": "subscribe",
                "params": {
                    "source": "book",
                    "symbol": symbol,
                    "agg_level": agg_level
                }
            }
            await asyncio.wait_for(ws.send(json.dumps(subscribe_msg)), timeout=10.0)
            self.subscribed_symbols[agg_level].add(symbol)
        except asyncio.TimeoutError:
            print(f"[Pacifica-{agg_level}] Timeout subscribing to {symbol}")
        except ConnectionClosed:
            pass
        except Exception as e:
            print(f"[Pacifica-{agg_level}] Error subscribing to {symbol}: {e}")
    
    async def _send_heartbeat(self, ws: websockets.WebSocketClientProtocol):
        """Send heartbeat to keep connection alive."""
        if not ws.open:
            return
        try:
            pong = await ws.ping()
            await asyncio.wait_for(pong, timeout=15.0)
        except asyncio.TimeoutError:
            print("[Pacifica] Heartbeat timeout")
        except ConnectionClosed:
            pass  # Will reconnect
        except Exception as e:
            print(f"[Pacifica] Error sending heartbeat: {e}")
    
    async def _heartbeat_loop(self, ws: websockets.WebSocketClientProtocol, agg_level: int):
        """Background task to send periodic heartbeats."""
        try:
            while ws.open:
                await asyncio.sleep(HEARTBEAT_INTERVAL_SECONDS)
                if not ws.open:
                    return
                await self._send_heartbeat(ws)
        except asyncio.CancelledError:
            pass
        except ConnectionClosed:
            pass  # Will reconnect
        except Exception as e:
            print(f"[Pacifica-{agg_level}] Heartbeat loop error: {e}")
    
    async def _run_connection(self, agg_level: int):
        """Run a WebSocket connection for a specific aggregation level."""
        delay = 1
        level_name = f"agg_{agg_level}"
        
        while True:
            try:
                ws_url = settings.pacifica_ws_url
                
                print(f"[Pacifica-{level_name}] Connecting to {ws_url}...")
                
                async with websockets.connect(
                    ws_url,
                    ping_interval=30,
                    ping_timeout=20,
                    close_timeout=10
                ) as ws:
                    delay = 1  # Reset delay on success
                    self._connected = True
                    self.manager.pacifica_connected = True
                    
                    print(f"[Pacifica-{level_name}] Connected!")
                    
                    # Subscribe to all known Pacifica symbols at this agg_level
                    for internal_symbol, market_info in self.manager.markets.items():
                        if market_info.pacifica_symbol:
                            await self._subscribe_symbol(ws, market_info.pacifica_symbol, agg_level)
                    
                    print(f"[Pacifica-{level_name}] Subscribed to {len(self.subscribed_symbols[agg_level])} symbols")
                    
                    # Start heartbeat task
                    heartbeat_task = asyncio.create_task(self._heartbeat_loop(ws, agg_level))
                    
                    try:
                        # Message receive loop with timeout check
                        while True:
                            try:
                                message = await asyncio.wait_for(
                                    ws.recv(),
                                    timeout=RECONNECT_TIMEOUT_SECONDS
                                )
                                await self._handle_message(message, agg_level)
                                    
                            except asyncio.TimeoutError:
                                print(f"[Pacifica-{level_name}] No message for {RECONNECT_TIMEOUT_SECONDS}s, reconnecting...")
                                break
                    finally:
                        heartbeat_task.cancel()
                        try:
                            await heartbeat_task
                        except asyncio.CancelledError:
                            pass
                        
            except ConnectionClosed as e:
                print(f"[Pacifica-{level_name}] Connection closed: {e}")
            except asyncio.CancelledError:
                print(f"[Pacifica-{level_name}] Task cancelled, shutting down...")
                raise
            except Exception as e:
                print(f"[Pacifica-{level_name}] Error: {e}")
            
            # Connection lost
            self.subscribed_symbols[agg_level].clear()
            
            # Update connection status - only mark disconnected if all connections are down
            any_connected = any(len(subs) > 0 for subs in self.subscribed_symbols.values())
            self._connected = any_connected
            self.manager.pacifica_connected = any_connected
            
            print(f"[Pacifica-{level_name}] Reconnecting in {delay}s...")
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)
    
    async def run(self):
        """Run the Pacifica WebSocket client with multiple agg_level connections."""
        # Wait a bit for markets to be discovered
        await asyncio.sleep(2)
        
        # Check if we have any Pacifica markets
        has_pacifica_markets = any(
            market_info.pacifica_symbol 
            for market_info in self.manager.markets.values()
        )
        
        if not has_pacifica_markets:
            print("[Pacifica] No Pacifica markets to subscribe to")
            return
        
        print(f"[Pacifica] Starting connections for {len(AGG_LEVELS)} aggregation levels: {AGG_LEVELS}")
        
        # Create a task for each aggregation level
        tasks = [
            self._run_connection(agg_level)
            for agg_level in AGG_LEVELS
        ]
        
        await asyncio.gather(*tasks, return_exceptions=True)


# Global client reference
_pacifica_client: Optional[PacificaClient] = None

def get_pacifica_client() -> Optional[PacificaClient]:
    return _pacifica_client

def set_pacifica_client(client: PacificaClient):
    global _pacifica_client
    _pacifica_client = client
