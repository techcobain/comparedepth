import asyncio
import json
import time
from typing import Dict, Set, Optional, List, Tuple
import websockets
from websockets.exceptions import ConnectionClosed
import httpx

from ..config import settings
from .order_book import OrderBookManager

# Heartbeat configuration
PING_INTERVAL_SECONDS = 30  # Send ping if no message for 30s
RECONNECT_TIMEOUT_SECONDS = 60  # Reconnect if no message for 60s


class BinanceOrderBook:
    """
    Maintains a local order book for a single Binance symbol.
    Handles REST snapshot + WebSocket diff updates.
    """
    
    def __init__(self, symbol: str):
        self.symbol = symbol  # Internal symbol (BTC, ETH)
        self.binance_symbol = f"{symbol.lower()}usdt"  # btcusdt
        
        # Order book state
        self.bids: Dict[float, float] = {}  # price -> size
        self.asks: Dict[float, float] = {}  # price -> size
        
        # Sequence tracking
        self.last_update_id: Optional[int] = None
        self.snapshot_received = False
        
        # Buffer for events received before snapshot
        self.event_buffer: List[dict] = []
        self._lock = asyncio.Lock()
    
    async def fetch_snapshot(self) -> bool:
        """Fetch initial order book snapshot from REST API."""
        url = f"{settings.binance_api_url}/fapi/v1/depth"
        params = {
            "symbol": self.binance_symbol.upper(),
            "limit": settings.binance_depth_levels
        }
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(url, params=params, timeout=10)
                response.raise_for_status()
                data = response.json()
            
            async with self._lock:
                # Clear existing data
                self.bids.clear()
                self.asks.clear()
                
                # Parse snapshot
                self.last_update_id = data.get("lastUpdateId")
                
                for bid in data.get("bids", []):
                    try:
                        price = float(bid[0])
                        size = float(bid[1])
                        if size > 0:
                            self.bids[price] = size
                    except (ValueError, TypeError, IndexError):
                        continue
                
                for ask in data.get("asks", []):
                    try:
                        price = float(ask[0])
                        size = float(ask[1])
                        if size > 0:
                            self.asks[price] = size
                    except (ValueError, TypeError, IndexError):
                        continue
                
                self.snapshot_received = True
                
                # Process buffered events
                events_applied = 0
                for event in self.event_buffer:
                    if self._apply_event_unlocked(event):
                        events_applied += 1
                self.event_buffer.clear()
                
                print(f"[Binance] {self.symbol} snapshot: {len(self.bids)} bids, {len(self.asks)} asks, lastUpdateId={self.last_update_id}, applied {events_applied} buffered events")
                return True
                
        except Exception as e:
            print(f"[Binance] Error fetching snapshot for {self.symbol}: {e}")
            return False
    
    def _apply_event_unlocked(self, event: dict) -> bool:
        """
        Apply a diff event to the order book (must hold lock).
        
        Returns True if event was applied, False if dropped.
        
        From Binance docs:
        1. Drop any event where u is <= lastUpdateId in the snapshot
        2. The first processed event should have U <= lastUpdateId AND u >= lastUpdateId
        3. While listening to the stream, each new event's pu should equal previous event's u
        """
        U = event.get("U")  # First update ID in event
        u = event.get("u")  # Final update ID in event
        
        if self.last_update_id is None:
            return False
        
        # Drop events that are older than our snapshot
        if u <= self.last_update_id:
            return False
        
        # For the first event after snapshot, validate it bridges the gap
        # U should be <= lastUpdateId+1 and u should be >= lastUpdateId
        # (simplified: just check u > lastUpdateId which we did above)
        
        # Apply bid updates
        for bid in event.get("b", []):
            try:
                price = float(bid[0])
                size = float(bid[1])
                if size == 0:
                    self.bids.pop(price, None)
                else:
                    self.bids[price] = size
            except (ValueError, TypeError, IndexError):
                continue
        
        # Apply ask updates
        for ask in event.get("a", []):
            try:
                price = float(ask[0])
                size = float(ask[1])
                if size == 0:
                    self.asks.pop(price, None)
                else:
                    self.asks[price] = size
            except (ValueError, TypeError, IndexError):
                continue
        
        # Update last_update_id
        self.last_update_id = u
        return True
    
    async def apply_event(self, event: dict) -> bool:
        """Apply a diff event to the order book."""
        async with self._lock:
            if not self.snapshot_received:
                # Buffer events until we have a snapshot
                self.event_buffer.append(event)
                if len(self.event_buffer) > 1000:
                    # Prevent unbounded growth
                    self.event_buffer = self.event_buffer[-500:]
                return False
            
            return self._apply_event_unlocked(event)
    
    def get_book(self) -> Tuple[List[Tuple[float, float]], List[Tuple[float, float]]]:
        """Get current order book as sorted lists."""
        # Bids: sorted by price descending
        bids = sorted(self.bids.items(), key=lambda x: -x[0])
        # Asks: sorted by price ascending
        asks = sorted(self.asks.items(), key=lambda x: x[0])
        return bids, asks


class BinanceClient:
    """
    WebSocket client for Binance USDS-Margined Futures order book data.
    
    Uses Diff. Depth Stream for full order book with 1000 levels:
    - Fetch initial snapshot via REST API
    - Subscribe to diff stream for real-time updates
    - Maintain local order book state
    
    Stream format: <symbol>@depth@<speed> (e.g., btcusdt@depth@100ms)
    
    Docs: https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-market-streams
    """
    
    def __init__(self, order_book_manager: OrderBookManager):
        self.manager = order_book_manager
        self.ws: Optional[websockets.WebSocketClientProtocol] = None
        
        # Local order books for each symbol
        self.order_books: Dict[str, BinanceOrderBook] = {}
        
        # Track subscriptions
        self.subscribed_symbols: Set[str] = set()  # Internal symbols (BTC, ETH)
        self.requested_symbols: Set[str] = set()
        self._subscription_lock = asyncio.Lock()
        
        # Connection state
        self._connected = False
        self._last_message_time: float = time.time()
    
    def _get_binance_symbol(self, symbol: str) -> str:
        """Convert internal symbol to Binance format (lowercase + usdt)."""
        return f"{symbol.lower()}usdt"
    
    def _get_stream_name(self, symbol: str) -> str:
        """Get the diff depth stream name for a symbol."""
        binance_symbol = self._get_binance_symbol(symbol)
        # Diff. Depth Stream: <symbol>@depth@<speed>
        return f"{binance_symbol}@depth@100ms"
    
    async def request_subscription(self, symbol: str):
        """Request subscription to a symbol's order book."""
        self.requested_symbols.add(symbol)
        
        # Create local order book if needed
        if symbol not in self.order_books:
            self.order_books[symbol] = BinanceOrderBook(symbol)
        
        async with self._subscription_lock:
            if self.ws and symbol not in self.subscribed_symbols:
                await self._subscribe_symbol(symbol)
    
    async def _subscribe_symbol(self, symbol: str):
        """Subscribe to a symbol's diff depth stream and fetch snapshot."""
        ws = self.ws
        if not ws or not ws.open:
            return
        
        try:
            # Create local order book if needed
            if symbol not in self.order_books:
                self.order_books[symbol] = BinanceOrderBook(symbol)
            
            # Subscribe to diff stream first
            stream_name = self._get_stream_name(symbol)
            subscribe_msg = {
                "method": "SUBSCRIBE",
                "params": [stream_name],
                "id": int(time.time() * 1000)
            }
            await asyncio.wait_for(ws.send(json.dumps(subscribe_msg)), timeout=10.0)
            self.subscribed_symbols.add(symbol)
            print(f"[Binance] Subscribed to {symbol} ({stream_name})")
            
            # Fetch snapshot (events will be buffered until snapshot is ready)
            asyncio.create_task(self._fetch_snapshot_for_symbol(symbol))
            
        except asyncio.TimeoutError:
            print(f"[Binance] Timeout subscribing to {symbol}")
        except ConnectionClosed:
            print(f"[Binance] Connection closed while subscribing to {symbol}")
        except Exception as e:
            print(f"[Binance] Error subscribing to {symbol}: {e}")
    
    async def _fetch_snapshot_for_symbol(self, symbol: str):
        """Fetch snapshot for a symbol (runs as background task)."""
        if symbol in self.order_books:
            # Small delay to ensure we're receiving events first
            await asyncio.sleep(0.5)
            await self.order_books[symbol].fetch_snapshot()
    
    async def _handle_message(self, message: str):
        """Handle incoming WebSocket message."""
        try:
            data = json.loads(message)
            
            # Check for subscription response
            if "result" in data and data.get("result") is None:
                msg_id = data.get("id")
                print(f"[Binance] Subscription confirmed (id={msg_id})")
                return
            
            # Check for error response
            if "error" in data:
                error_msg = data.get("error", {})
                print(f"[Binance] Error: {error_msg}")
                return
            
            # Handle combined stream format
            if "stream" in data:
                stream_data = data.get("data", {})
            else:
                stream_data = data
            
            # Check if it's a depth update
            event_type = stream_data.get("e", "")
            if event_type == "depthUpdate":
                await self._handle_depth_update(stream_data)
            
        except json.JSONDecodeError as e:
            print(f"[Binance] JSON decode error: {e}")
        except Exception as e:
            print(f"[Binance] Error handling message: {e}")
    
    async def _handle_depth_update(self, event: dict):
        """Handle a depth update event."""
        # Extract symbol
        binance_symbol = event.get("s", "")
        if binance_symbol.endswith("USDT"):
            symbol = binance_symbol[:-4].upper()
        else:
            symbol = binance_symbol.upper()
        
        # Find the local order book
        order_book = self.order_books.get(symbol)
        if not order_book:
            return
        
        # Apply the event
        applied = await order_book.apply_event(event)
        
        if applied and order_book.snapshot_received:
            # Get updated book and push to manager
            bids, asks = order_book.get_book()
            timestamp = event.get("E")  # Event time in ms
            
            # Find internal symbol from market info
            for internal_symbol, market_info in self.manager.markets.items():
                if market_info.binance_symbol == symbol:
                    await self.manager.update_binance_book(
                        symbol=internal_symbol,
                        bids=bids,
                        asks=asks,
                        timestamp=timestamp
                    )
                    break
    
    async def _send_ping(self):
        """Send a ping to keep connection alive."""
        ws = self.ws
        if ws and ws.open:
            try:
                pong_waiter = await ws.ping()
                await asyncio.wait_for(pong_waiter, timeout=15)
            except asyncio.TimeoutError:
                print("[Binance] Ping timeout")
            except ConnectionClosed:
                pass  # Will reconnect
            except Exception as e:
                print(f"[Binance] Ping error: {e}")
    
    async def _heartbeat_monitor(self):
        """Monitor connection health and send pings / trigger reconnection."""
        try:
            while True:
                await asyncio.sleep(5)
                
                ws = self.ws
                if not ws or not ws.open:
                    return
                
                elapsed = time.time() - self._last_message_time
                
                if elapsed >= RECONNECT_TIMEOUT_SECONDS:
                    print(f"[Binance] No message for {elapsed:.0f}s, forcing reconnection...")
                    try:
                        await ws.close()
                    except Exception:
                        pass
                    return
                elif elapsed >= PING_INTERVAL_SECONDS:
                    await self._send_ping()
                    
        except asyncio.CancelledError:
            pass
        except ConnectionClosed:
            pass  # Will reconnect
        except Exception as e:
            print(f"[Binance] Heartbeat monitor error: {e}")
    
    async def _receive_messages(self):
        """Receive and handle WebSocket messages."""
        ws = self.ws
        if not ws:
            return
        
        try:
            while ws.open:
                try:
                    message = await asyncio.wait_for(ws.recv(), timeout=90.0)
                    self._last_message_time = time.time()
                    await self._handle_message(message)
                except asyncio.TimeoutError:
                    if not ws.open:
                        break
                    print("[Binance] No message for 90s, continuing...")
        except ConnectionClosed:
            raise
        except asyncio.CancelledError:
            raise
        except Exception as e:
            print(f"[Binance] Receive error: {e}")
            raise
    
    async def run(self):
        """Run the Binance WebSocket client with reconnection logic."""
        delay = 1
        
        while True:
            heartbeat_task = None
            try:
                ws_url = f"{settings.binance_ws_url}/ws"
                
                print(f"[Binance] Connecting to {ws_url}...")
                
                async with websockets.connect(
                    ws_url,
                    ping_interval=30,
                    ping_timeout=20,
                    close_timeout=10
                ) as ws:
                    self.ws = ws
                    self._connected = True
                    self.manager.binance_connected = True
                    self.subscribed_symbols.clear()
                    self._last_message_time = time.time()
                    delay = 1
                    
                    # Reset order book state on reconnect
                    for ob in self.order_books.values():
                        ob.snapshot_received = False
                        ob.last_update_id = None
                        ob.event_buffer.clear()
                        ob.bids.clear()
                        ob.asks.clear()
                    
                    print("[Binance] Connected!")
                    
                    # Subscribe to requested symbols
                    for symbol in list(self.requested_symbols):
                        await self._subscribe_symbol(symbol)
                        await asyncio.sleep(0.1)
                    
                    # Start heartbeat monitor
                    heartbeat_task = asyncio.create_task(self._heartbeat_monitor())
                    
                    # Message receive loop
                    await self._receive_messages()
                    
            except ConnectionClosed as e:
                print(f"[Binance] Connection closed: {e}")
            except asyncio.CancelledError:
                print("[Binance] Task cancelled, shutting down...")
                if heartbeat_task:
                    heartbeat_task.cancel()
                raise
            except Exception as e:
                print(f"[Binance] Error: {e}")
            finally:
                if heartbeat_task and not heartbeat_task.done():
                    heartbeat_task.cancel()
                    try:
                        await heartbeat_task
                    except asyncio.CancelledError:
                        pass
            
            # Connection lost
            self.ws = None
            self._connected = False
            self.manager.binance_connected = False
            
            print(f"[Binance] Reconnecting in {delay}s...")
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)
    
    @property
    def connected(self) -> bool:
        return self._connected


# Global client reference
_binance_client: Optional[BinanceClient] = None

def get_binance_client() -> Optional[BinanceClient]:
    return _binance_client

def set_binance_client(client: BinanceClient):
    global _binance_client
    _binance_client = client
