import asyncio
import json
from typing import Dict, List, Set, Optional
import websockets

from ..config import settings
from .order_book import OrderBookManager


# How often to re-subscribe to get fresh snapshots (seconds)
RESYNC_INTERVAL_SECONDS = 60


class LighterClient:
    """WebSocket client for Lighter exchange order book data."""
    
    def __init__(self, order_book_manager: OrderBookManager):
        self.manager = order_book_manager
        self.ws: Optional[websockets.WebSocketClientProtocol] = None
        self.subscribed_markets: Set[int] = set()
        self.reconnect_delay = 1
        self.max_reconnect_delay = 60
        self._running = False
    
    def is_connected(self) -> bool:
        return self.ws is not None and self.manager.lighter_connected
    
    async def subscribe_to_market(self, market_id: int):
        """Subscribe to a market's order book."""
        ws = self.ws
        if ws and ws.open:
            try:
                subscribe_msg = {
                    "type": "subscribe",
                    "channel": f"order_book/{market_id}"
                }
                await asyncio.wait_for(ws.send(json.dumps(subscribe_msg)), timeout=5.0)
                self.subscribed_markets.add(market_id)
                print(f"[Lighter] Subscribed to market_id {market_id}")
            except Exception as e:
                print(f"[Lighter] Error subscribing to market_id {market_id}: {e}")
    
    async def resubscribe_all(self):
        """Re-subscribe to all markets to get fresh snapshots."""
        ws = self.ws
        if not ws or not ws.open:
            return
        
        print(f"[Lighter] Re-subscribing to {len(self.subscribed_markets)} markets for fresh snapshots...")
        for market_id in list(self.subscribed_markets):
            # Check connection is still open
            if not ws.open:
                print("[Lighter] Connection closed during resubscription")
                return
            
            # Unsubscribe first
            try:
                unsub_msg = {
                    "type": "unsubscribe",
                    "channel": f"order_book/{market_id}"
                }
                await asyncio.wait_for(ws.send(json.dumps(unsub_msg)), timeout=5.0)
            except Exception:
                pass
            
            # Small delay
            await asyncio.sleep(0.05)
            
            # Check again before re-subscribing
            if not ws.open:
                print("[Lighter] Connection closed during resubscription")
                return
            
            # Re-subscribe
            try:
                subscribe_msg = {
                    "type": "subscribe",
                    "channel": f"order_book/{market_id}"
                }
                await asyncio.wait_for(ws.send(json.dumps(subscribe_msg)), timeout=5.0)
            except Exception as e:
                print(f"[Lighter] Error resubscribing to {market_id}: {e}")
                return
            await asyncio.sleep(0.05)
        
        print(f"[Lighter] Re-subscription complete")
    
    async def _resync_loop(self):
        """Periodically re-subscribe to get fresh snapshots."""
        try:
            while self._running:
                await asyncio.sleep(RESYNC_INTERVAL_SECONDS)
                if self._running and self.ws and self.ws.open:
                    try:
                        await self.resubscribe_all()
                    except websockets.ConnectionClosed:
                        print("[Lighter] Connection closed during resync")
                        return
                    except Exception as e:
                        print(f"[Lighter] Error in resync: {e}")
        except asyncio.CancelledError:
            pass
        except Exception as e:
            print(f"[Lighter] Resync loop error: {e}")
    
    def _parse_order_book_message(self, data: dict) -> tuple:
        """
        Parse order book message from Lighter.
        Returns: (market_id, bids, asks, is_snapshot, timestamp)
        """
        channel = data.get("channel", "")
        msg_type = data.get("type", "")
        
        # Extract market_id from channel (e.g., "order_book:0" -> 0)
        market_id = None
        if ":" in channel:
            try:
                market_id = int(channel.split(":")[1])
            except (ValueError, IndexError):
                pass
        
        order_book = data.get("order_book", {})
        timestamp = data.get("timestamp")
        
        # Parse bids and asks
        bids = []
        asks = []
        
        for bid in order_book.get("bids", []):
            try:
                price = float(bid.get("price", 0))
                size = float(bid.get("size", 0))
                bids.append((price, size))
            except (ValueError, TypeError):
                continue
        
        for ask in order_book.get("asks", []):
            try:
                price = float(ask.get("price", 0))
                size = float(ask.get("size", 0))
                asks.append((price, size))
            except (ValueError, TypeError):
                continue
        
        # Determine if this is a snapshot or incremental update
        # Snapshot: type is "subscribed/order_book" (initial response after subscribe)
        # Update: type is "update/order_book" or similar (subsequent changes)
        is_snapshot = "subscribed" in msg_type.lower()
        
        return market_id, bids, asks, is_snapshot, timestamp
    
    async def handle_message(self, message: str):
        """Handle incoming WebSocket message."""
        try:
            data = json.loads(message)
            msg_type = data.get("type", "")
            
            # Handle ping/pong - Lighter sends {"type":"ping"}, we respond with {"type":"pong"}
            if msg_type == "ping":
                pong_msg = {"type": "pong"}
                ws = self.ws
                if ws and ws.open:
                    try:
                        await asyncio.wait_for(ws.send(json.dumps(pong_msg)), timeout=5.0)
                    except Exception:
                        pass
                return
            
            # Handle order book messages
            if "order_book" in msg_type.lower() or "order_book" in data.get("channel", ""):
                market_id, bids, asks, is_snapshot, timestamp = self._parse_order_book_message(data)
                
                if market_id is not None:
                    symbol = self.manager.get_symbol_from_lighter_id(market_id)
                    if symbol:
                        if is_snapshot:
                            print(f"[Lighter] Received snapshot for {symbol} (market_id={market_id}): {len(bids)} bids, {len(asks)} asks")
                        
                        await self.manager.update_lighter_book(
                            symbol=symbol,
                            bids=bids,
                            asks=asks,
                            is_snapshot=is_snapshot,
                            timestamp=timestamp
                        )
            
            # Handle subscription confirmation
            elif "subscribed" in msg_type.lower():
                channel = data.get("channel", "")
                print(f"[Lighter] Subscription confirmed for {channel}")
            
            # Handle errors
            elif "error" in msg_type.lower():
                print(f"[Lighter] Error: {data}")
            
        except json.JSONDecodeError as e:
            print(f"[Lighter] JSON decode error: {e}")
        except Exception as e:
            print(f"[Lighter] Error handling message: {e}")
    
    async def connect_with_retry(self):
        """Main connection loop with reconnection logic."""
        self._running = True
        resync_task = None
        
        while self._running:
            try:
                print(f"[Lighter] Connecting to {settings.lighter_ws_url}")
                
                async with websockets.connect(
                    settings.lighter_ws_url,
                    ping_interval=30,  # Send ping every 30s
                    ping_timeout=20,   # Allow 20s for pong response
                    close_timeout=10
                ) as ws:
                    self.ws = ws
                    self.manager.lighter_connected = True
                    self.reconnect_delay = 1
                    self.subscribed_markets.clear()
                    
                    print("[Lighter] Connected!")
                    
                    # Subscribe to all registered markets
                    for symbol, market_info in self.manager.markets.items():
                        await self.subscribe_to_market(market_info.lighter_market_id)
                        await asyncio.sleep(0.05)  # Small delay between subscriptions
                    
                    # Start resync loop
                    resync_task = asyncio.create_task(self._resync_loop())
                    
                    # Message loop with timeout
                    while self._running:
                        try:
                            message = await asyncio.wait_for(ws.recv(), timeout=90.0)
                            await self.handle_message(message)
                        except asyncio.TimeoutError:
                            print("[Lighter] No message for 90s, checking connection...")
                            # Send a ping to check if connection is alive
                            try:
                                pong = await ws.ping()
                                await asyncio.wait_for(pong, timeout=10.0)
                            except Exception:
                                print("[Lighter] Ping failed, reconnecting...")
                                break
            
            except websockets.ConnectionClosed as e:
                print(f"[Lighter] Connection closed: {e}")
            except asyncio.CancelledError:
                print("[Lighter] Task cancelled, shutting down...")
                self._running = False
                raise
            except Exception as e:
                print(f"[Lighter] Error: {e}")
            finally:
                # Cleanup
                self.manager.lighter_connected = False
                self.ws = None
                if resync_task and not resync_task.done():
                    resync_task.cancel()
                    try:
                        await resync_task
                    except asyncio.CancelledError:
                        pass
            
            if not self._running:
                break
            
            # Exponential backoff for reconnection
            print(f"[Lighter] Reconnecting in {self.reconnect_delay} seconds...")
            await asyncio.sleep(self.reconnect_delay)
            self.reconnect_delay = min(self.reconnect_delay * 2, self.max_reconnect_delay)
    
    async def disconnect(self):
        """Disconnect from WebSocket."""
        self._running = False
        if self.ws:
            await self.ws.close()
        self.manager.lighter_connected = False
