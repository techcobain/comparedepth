import asyncio
import json
import time
from typing import Dict, Set, Optional, List, Tuple
import websockets
from websockets.exceptions import ConnectionClosed

from ..config import settings
from .order_book import OrderBookManager

# Heartbeat configuration
PING_INTERVAL_SECONDS = 20  # Send ping every 20s
RECONNECT_TIMEOUT_SECONDS = 60  # Reconnect if no message for 60s


class BybitOrderBook:
    """
    Maintains a local order book for a single Bybit symbol.
    Handles snapshot + delta updates.
    """
    
    def __init__(self, symbol: str):
        self.symbol = symbol  # Internal symbol (BTC, ETH)
        self.bybit_symbol = f"{symbol}USDT"  # BTCUSDT
        
        # Order book state
        self.bids: Dict[float, float] = {}  # price -> size
        self.asks: Dict[float, float] = {}  # price -> size
        
        # Sequence tracking
        self.last_update_id: Optional[int] = None
        self.cross_seq: Optional[int] = None
        self.snapshot_received = False
        
        self._lock = asyncio.Lock()
    
    async def apply_snapshot(self, data: dict) -> bool:
        """Apply a snapshot message to reset the order book."""
        async with self._lock:
            self.bids.clear()
            self.asks.clear()
            
            self.last_update_id = data.get("u")
            self.cross_seq = data.get("seq")
            
            # Parse bids - sorted descending by price
            for bid in data.get("b", []):
                try:
                    price = float(bid[0])
                    size = float(bid[1])
                    if size > 0:
                        self.bids[price] = size
                except (ValueError, TypeError, IndexError):
                    continue
            
            # Parse asks - sorted ascending by price
            for ask in data.get("a", []):
                try:
                    price = float(ask[0])
                    size = float(ask[1])
                    if size > 0:
                        self.asks[price] = size
                except (ValueError, TypeError, IndexError):
                    continue
            
            self.snapshot_received = True
            
            # Calculate price range coverage for diagnostics
            if self.bids and self.asks:
                best_bid = max(self.bids.keys())
                worst_bid = min(self.bids.keys())
                best_ask = min(self.asks.keys())
                worst_ask = max(self.asks.keys())
                mid_price = (best_bid + best_ask) / 2
                
                bid_coverage = ((mid_price - worst_bid) / mid_price) * 100
                ask_coverage = ((worst_ask - mid_price) / mid_price) * 100
                
                print(f"[Bybit] {self.symbol} snapshot: {len(self.bids)} bids, {len(self.asks)} asks")
                print(f"[Bybit] {self.symbol} price range: bids cover {bid_coverage:.2f}%, asks cover {ask_coverage:.2f}%")
            else:
                print(f"[Bybit] {self.symbol} snapshot: {len(self.bids)} bids, {len(self.asks)} asks")
            
            return True
    
    async def apply_delta(self, data: dict) -> bool:
        """
        Apply a delta message to update the order book.
        
        Delta rules:
        - If size is 0, delete the price level
        - If price doesn't exist, insert it
        - If price exists, update the size
        
        IMPORTANT: Deltas can extend beyond the initial snapshot range!
        We track if new levels are added outside the original range.
        """
        async with self._lock:
            if not self.snapshot_received:
                return False
            
            # Track original range for comparison
            original_worst_bid = min(self.bids.keys()) if self.bids else None
            original_worst_ask = max(self.asks.keys()) if self.asks else None
            
            # Update sequence numbers
            self.last_update_id = data.get("u")
            self.cross_seq = data.get("seq")
            
            # Track if we're extending beyond original range
            extended_bids = False
            extended_asks = False
            
            # Apply bid deltas
            for bid in data.get("b", []):
                try:
                    price = float(bid[0])
                    size = float(bid[1])
                    if size == 0:
                        self.bids.pop(price, None)
                    else:
                        # Check if this extends beyond original range
                        if original_worst_bid and price < original_worst_bid:
                            extended_bids = True
                        self.bids[price] = size
                except (ValueError, TypeError, IndexError):
                    continue
            
            # Apply ask deltas
            for ask in data.get("a", []):
                try:
                    price = float(ask[0])
                    size = float(ask[1])
                    if size == 0:
                        self.asks.pop(price, None)
                    else:
                        # Check if this extends beyond original range
                        if original_worst_ask and price > original_worst_ask:
                            extended_asks = True
                        self.asks[price] = size
                except (ValueError, TypeError, IndexError):
                    continue
            
            # Log if we extended beyond snapshot range
            if extended_bids or extended_asks:
                if self.bids and self.asks:
                    worst_bid = min(self.bids.keys())
                    worst_ask = max(self.asks.keys())
                    best_bid = max(self.bids.keys())
                    best_ask = min(self.asks.keys())
                    mid_price = (best_bid + best_ask) / 2
                    
                    bid_coverage = ((mid_price - worst_bid) / mid_price) * 100
                    ask_coverage = ((worst_ask - mid_price) / mid_price) * 100
                    
                    print(f"[Bybit] {self.symbol} delta extended range: bids {bid_coverage:.2f}%, asks {ask_coverage:.2f}% "
                          f"({len(self.bids)} bids, {len(self.asks)} asks)")
            
            return True
    
    def get_book(self) -> Tuple[List[Tuple[float, float]], List[Tuple[float, float]]]:
        """Get current order book as sorted lists."""
        # Bids: sorted by price descending
        bids = sorted(self.bids.items(), key=lambda x: -x[0])
        # Asks: sorted by price ascending
        asks = sorted(self.asks.items(), key=lambda x: x[0])
        return bids, asks


class BybitClient:
    """
    WebSocket client for Bybit Linear Perpetuals order book data.
    
    Uses orderbook channel with snapshot + delta updates:
    - Topic: orderbook.{depth}.{symbol}
    - Depths: 1 (10ms), 50 (20ms), 200 (100ms), 1000 (200ms)
    
    We use depth 200 for good balance of coverage and update frequency.
    
    Docs: https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook
    """
    
    def __init__(self, order_book_manager: OrderBookManager):
        self.manager = order_book_manager
        self.ws: Optional[websockets.WebSocketClientProtocol] = None
        
        # Local order books for each symbol
        self.order_books: Dict[str, BybitOrderBook] = {}
        
        # Track subscriptions
        self.subscribed_symbols: Set[str] = set()
        self.requested_symbols: Set[str] = set()
        self._subscription_lock = asyncio.Lock()
        
        # Connection state
        self._connected = False
        self._last_message_time: float = time.time()
    
    def _get_bybit_symbol(self, symbol: str) -> str:
        """Convert internal symbol to Bybit format (uppercase + USDT)."""
        return f"{symbol}USDT"
    
    def _get_topic(self, symbol: str) -> str:
        """Get the orderbook topic for a symbol."""
        bybit_symbol = self._get_bybit_symbol(symbol)
        depth = settings.bybit_depth_levels
        return f"orderbook.{depth}.{bybit_symbol}"
    
    async def request_subscription(self, symbol: str):
        """Request subscription to a symbol's order book."""
        self.requested_symbols.add(symbol)
        
        # Create local order book if needed
        if symbol not in self.order_books:
            self.order_books[symbol] = BybitOrderBook(symbol)
        
        async with self._subscription_lock:
            if self.ws and symbol not in self.subscribed_symbols:
                await self._subscribe_symbol(symbol)
    
    async def _subscribe_symbol(self, symbol: str):
        """Subscribe to a symbol's orderbook topic."""
        ws = self.ws
        if not ws or not ws.open:
            return
        
        try:
            # Create local order book if needed
            if symbol not in self.order_books:
                self.order_books[symbol] = BybitOrderBook(symbol)
            
            topic = self._get_topic(symbol)
            subscribe_msg = {
                "op": "subscribe",
                "args": [topic]
            }
            await asyncio.wait_for(ws.send(json.dumps(subscribe_msg)), timeout=10.0)
            self.subscribed_symbols.add(symbol)
            print(f"[Bybit] Subscribed to {symbol} ({topic})")
            
        except asyncio.TimeoutError:
            print(f"[Bybit] Timeout subscribing to {symbol}")
        except ConnectionClosed:
            print(f"[Bybit] Connection closed while subscribing to {symbol}")
        except Exception as e:
            print(f"[Bybit] Error subscribing to {symbol}: {e}")
    
    async def _handle_message(self, message: str):
        """Handle incoming WebSocket message."""
        try:
            data = json.loads(message)
            
            # Check for subscription response
            if data.get("op") == "subscribe":
                success = data.get("success", False)
                if success:
                    print(f"[Bybit] Subscription confirmed")
                else:
                    print(f"[Bybit] Subscription failed: {data.get('ret_msg')}")
                return
            
            # Check for pong response
            if data.get("op") == "pong":
                return
            
            # Handle orderbook data
            topic = data.get("topic", "")
            if topic.startswith("orderbook."):
                await self._handle_orderbook_update(data)
            
        except json.JSONDecodeError as e:
            print(f"[Bybit] JSON decode error: {e}")
        except Exception as e:
            print(f"[Bybit] Error handling message: {e}")
    
    async def _handle_orderbook_update(self, message: dict):
        """Handle an orderbook update message."""
        topic = message.get("topic", "")
        msg_type = message.get("type", "")
        data = message.get("data", {})
        timestamp = message.get("ts")
        
        # Extract symbol from topic: orderbook.{depth}.{symbol}
        parts = topic.split(".")
        if len(parts) < 3:
            return
        
        bybit_symbol = parts[2]  # e.g., BTCUSDT
        if bybit_symbol.endswith("USDT"):
            symbol = bybit_symbol[:-4]  # Remove USDT suffix
        else:
            symbol = bybit_symbol
        
        # Find the local order book
        order_book = self.order_books.get(symbol)
        if not order_book:
            return
        
        # Apply snapshot or delta
        if msg_type == "snapshot":
            await order_book.apply_snapshot(data)
        elif msg_type == "delta":
            await order_book.apply_delta(data)
        else:
            return
        
        # Push update to manager if we have a valid book
        if order_book.snapshot_received:
            bids, asks = order_book.get_book()
            
            # Find internal symbol from market info
            for internal_symbol, market_info in self.manager.markets.items():
                if market_info.bybit_symbol == symbol:
                    await self.manager.update_bybit_book(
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
                ping_msg = {"op": "ping"}
                await asyncio.wait_for(ws.send(json.dumps(ping_msg)), timeout=10.0)
            except asyncio.TimeoutError:
                print("[Bybit] Ping timeout")
            except ConnectionClosed:
                pass  # Will reconnect
            except Exception as e:
                print(f"[Bybit] Ping error: {e}")
    
    async def _heartbeat_monitor(self):
        """Monitor connection health and send pings."""
        try:
            while True:
                await asyncio.sleep(PING_INTERVAL_SECONDS)
                
                ws = self.ws
                if not ws or not ws.open:
                    return
                
                elapsed = time.time() - self._last_message_time
                
                if elapsed >= RECONNECT_TIMEOUT_SECONDS:
                    print(f"[Bybit] No message for {elapsed:.0f}s, forcing reconnection...")
                    try:
                        await ws.close()
                    except Exception:
                        pass
                    return
                
                # Send ping
                await self._send_ping()
                    
        except asyncio.CancelledError:
            pass
        except ConnectionClosed:
            pass  # Will reconnect
        except Exception as e:
            print(f"[Bybit] Heartbeat monitor error: {e}")
    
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
                    print("[Bybit] No message for 90s, continuing...")
        except ConnectionClosed:
            raise
        except asyncio.CancelledError:
            raise
        except Exception as e:
            print(f"[Bybit] Receive error: {e}")
            raise
    
    async def run(self):
        """Run the Bybit WebSocket client with reconnection logic."""
        delay = 1
        
        while True:
            heartbeat_task = None
            try:
                ws_url = settings.bybit_ws_url
                
                print(f"[Bybit] Connecting to {ws_url}...")
                
                async with websockets.connect(
                    ws_url,
                    ping_interval=30,
                    ping_timeout=20,
                    close_timeout=10
                ) as ws:
                    self.ws = ws
                    self._connected = True
                    self.manager.bybit_connected = True
                    self.subscribed_symbols.clear()
                    self._last_message_time = time.time()
                    delay = 1
                    
                    # Reset order book state on reconnect
                    for ob in self.order_books.values():
                        ob.snapshot_received = False
                        ob.last_update_id = None
                        ob.bids.clear()
                        ob.asks.clear()
                    
                    print("[Bybit] Connected!")
                    
                    # Subscribe to requested symbols
                    for symbol in list(self.requested_symbols):
                        await self._subscribe_symbol(symbol)
                        await asyncio.sleep(0.1)
                    
                    # Start heartbeat monitor
                    heartbeat_task = asyncio.create_task(self._heartbeat_monitor())
                    
                    # Message receive loop
                    await self._receive_messages()
                    
            except ConnectionClosed as e:
                print(f"[Bybit] Connection closed: {e}")
            except asyncio.CancelledError:
                print("[Bybit] Task cancelled, shutting down...")
                if heartbeat_task:
                    heartbeat_task.cancel()
                raise
            except Exception as e:
                print(f"[Bybit] Error: {e}")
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
            self.manager.bybit_connected = False
            
            print(f"[Bybit] Reconnecting in {delay}s...")
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)
    
    @property
    def connected(self) -> bool:
        return self._connected


# Global client reference
_bybit_client: Optional[BybitClient] = None

def get_bybit_client() -> Optional[BybitClient]:
    return _bybit_client

def set_bybit_client(client: BybitClient):
    global _bybit_client
    _bybit_client = client
