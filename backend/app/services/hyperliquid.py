import asyncio
import json
import time
from typing import Dict, Set, Optional, List, Tuple
import websockets
from websockets.exceptions import ConnectionClosed

from ..config import settings
from .order_book import OrderBookManager

# Heartbeat configuration
PING_INTERVAL_SECONDS = 30  # Send ping if no message for 30s
RECONNECT_TIMEOUT_SECONDS = 60  # Reconnect if no message for 60s


class HyperliquidClient:
    """
    WebSocket client for Hyperliquid exchange order book data.
    
    Uses FOUR separate WebSocket connections:
    - nSigFigs=5 (precise) - most accurate prices for spread calculation
    - nSigFigs=4 (medium) - extends depth beyond precise
    - nSigFigs=3 (aggregated) - long-tail depth visualization
    - nSigFigs=2 (deep) - maximum depth reach for very long tail
    
    Data is merged without double counting: 5 → 4 → 3 → 2
    
    Includes heartbeat mechanism:
    - Sends ping after 30s of inactivity
    - Reconnects after 60s of no messages
    """
    
    def __init__(self, order_book_manager: OrderBookManager):
        self.manager = order_book_manager
        
        # Four WebSocket connections
        self.ws_precise: Optional[websockets.WebSocketClientProtocol] = None
        self.ws_medium: Optional[websockets.WebSocketClientProtocol] = None
        self.ws_aggregated: Optional[websockets.WebSocketClientProtocol] = None
        self.ws_deep: Optional[websockets.WebSocketClientProtocol] = None
        
        # Track subscriptions per connection
        self.subscribed_coins_precise: Set[str] = set()
        self.subscribed_coins_medium: Set[str] = set()
        self.subscribed_coins_aggregated: Set[str] = set()
        self.subscribed_coins_deep: Set[str] = set()
        
        self.requested_coins: Set[str] = set()
        self._subscription_lock = asyncio.Lock()
        
        # Connection states
        self._connected_precise = False
        self._connected_medium = False
        self._connected_aggregated = False
        self._connected_deep = False
        
        # Last message time per connection (for heartbeat)
        self._last_message_time: Dict[str, float] = {}
    
    async def request_subscription(self, coin: str):
        """Request subscription to a coin on all four connections."""
        self.requested_coins.add(coin)
        async with self._subscription_lock:
            # Subscribe on precise connection
            if self.ws_precise and coin not in self.subscribed_coins_precise:
                await self._subscribe_coin_on_ws(
                    self.ws_precise, coin, 
                    settings.hl_n_sig_figs_precise, "precise"
                )
                self.subscribed_coins_precise.add(coin)
            
            # Subscribe on medium connection
            if self.ws_medium and coin not in self.subscribed_coins_medium:
                await self._subscribe_coin_on_ws(
                    self.ws_medium, coin,
                    settings.hl_n_sig_figs_medium, "medium"
                )
                self.subscribed_coins_medium.add(coin)
            
            # Subscribe on aggregated connection
            if self.ws_aggregated and coin not in self.subscribed_coins_aggregated:
                await self._subscribe_coin_on_ws(
                    self.ws_aggregated, coin,
                    settings.hl_n_sig_figs_aggregated, "aggregated"
                )
                self.subscribed_coins_aggregated.add(coin)
            
            # Subscribe on deep connection
            if self.ws_deep and coin not in self.subscribed_coins_deep:
                await self._subscribe_coin_on_ws(
                    self.ws_deep, coin,
                    settings.hl_n_sig_figs_deep, "deep"
                )
                self.subscribed_coins_deep.add(coin)
    
    async def _subscribe_coin_on_ws(
        self, 
        ws: websockets.WebSocketClientProtocol, 
        coin: str, 
        n_sig_figs: int, 
        label: str
    ):
        """Subscribe to a coin on a specific WebSocket."""
        if not ws.open:
            return
        try:
            # Native Hyperliquid API only supports nSigFigs and mantissa (optional)
            subscribe_msg = {
                "method": "subscribe",
                "subscription": {
                    "type": "l2Book",
                    "coin": coin,
                    "nSigFigs": n_sig_figs
                }
            }
            await asyncio.wait_for(ws.send(json.dumps(subscribe_msg)), timeout=10.0)
            print(f"[HL-{label}] Subscribed to {coin} (nSigFigs={n_sig_figs})")
        except asyncio.TimeoutError:
            print(f"[HL-{label}] Timeout subscribing to {coin}")
        except ConnectionClosed:
            print(f"[HL-{label}] Connection closed while subscribing to {coin}")
        except Exception as e:
            print(f"[HL-{label}] Error subscribing to {coin}: {e}")
    
    def _parse_l2book_message(self, data: dict) -> Tuple[str, List[Tuple[float, float]], List[Tuple[float, float]], Optional[int]]:
        """Parse l2Book message. Returns (coin, bids, asks, timestamp)."""
        book_data = data.get("data", {})
        coin = book_data.get("coin", "")
        timestamp = book_data.get("time")
        levels = book_data.get("levels", [[], []])
        
        bids = []
        asks = []
        
        if len(levels) >= 2:
            for level in levels[0]:  # Bids
                try:
                    price = float(level.get("px", 0))
                    size = float(level.get("sz", 0))
                    bids.append((price, size))
                except (ValueError, TypeError):
                    continue
            
            for level in levels[1]:  # Asks
                try:
                    price = float(level.get("px", 0))
                    size = float(level.get("sz", 0))
                    asks.append((price, size))
                except (ValueError, TypeError):
                    continue
        
        return coin, bids, asks, timestamp
    
    async def _handle_message(self, message: str, precision_level: str):
        """Handle incoming WebSocket message."""
        try:
            data = json.loads(message)
            channel = data.get("channel", "")
            
            if channel == "subscriptionResponse":
                sub_data = data.get("data", {}).get("subscription", {})
                coin = sub_data.get("coin", "")
                n_sig_figs = sub_data.get("nSigFigs", 5)
                print(f"[HL-{precision_level}] Subscription confirmed for {coin} (nSigFigs={n_sig_figs})")
                
            elif channel == "l2Book":
                coin, bids, asks, timestamp = self._parse_l2book_message(data)
                
                if coin:
                    for symbol, market_info in self.manager.markets.items():
                        if market_info.hl_coin == coin:
                            await self.manager.update_hyperliquid_book(
                                symbol=symbol,
                                bids=bids,
                                asks=asks,
                                timestamp=timestamp,
                                precision_level=precision_level
                            )
                            break
            
            elif channel == "error":
                error_msg = data.get("data", "Unknown error")
                print(f"[HL-{precision_level}] Error: {error_msg}")
                
        except json.JSONDecodeError as e:
            print(f"[HL-{precision_level}] JSON decode error: {e}")
        except Exception as e:
            print(f"[HL-{precision_level}] Error handling message: {e}")

    async def _send_ping(self, ws: websockets.WebSocketClientProtocol, precision_level: str):
        """Send a ping message to keep the connection alive."""
        if not ws.open:
            return
        try:
            ping_msg = {"method": "ping"}
            await asyncio.wait_for(ws.send(json.dumps(ping_msg)), timeout=10.0)
        except asyncio.TimeoutError:
            print(f"[HL-{precision_level}] Ping send timeout")
        except ConnectionClosed:
            pass  # Connection already closed, will reconnect
        except Exception as e:
            print(f"[HL-{precision_level}] Error sending ping: {e}")
    
    async def _heartbeat_monitor(self, ws: websockets.WebSocketClientProtocol, precision_level: str):
        """Monitor connection health and send pings / trigger reconnection."""
        try:
            while True:
                await asyncio.sleep(5)  # Check every 5 seconds
                
                # Check if connection is still open
                if not ws.open:
                    return
                
                last_msg_time = self._last_message_time.get(precision_level, time.time())
                elapsed = time.time() - last_msg_time
                
                if elapsed >= RECONNECT_TIMEOUT_SECONDS:
                    # No message for 60s - force reconnection
                    print(f"[HL-{precision_level}] No message for {elapsed:.0f}s, forcing reconnection...")
                    try:
                        await ws.close()
                    except Exception:
                        pass
                    return
                elif elapsed >= PING_INTERVAL_SECONDS:
                    # No message for 30s - send ping
                    await self._send_ping(ws, precision_level)
                    
        except asyncio.CancelledError:
            pass
        except ConnectionClosed:
            pass  # Connection closed, will reconnect
        except Exception as e:
            print(f"[HL-{precision_level}] Heartbeat monitor error: {e}")
    
    async def _receive_messages(self, ws: websockets.WebSocketClientProtocol, precision_level: str):
        """Receive and handle WebSocket messages."""
        try:
            while ws.open:
                try:
                    message = await asyncio.wait_for(ws.recv(), timeout=90.0)
                    # Update last message time on ANY message (including pong)
                    self._last_message_time[precision_level] = time.time()
                    await self._handle_message(message, precision_level)
                except asyncio.TimeoutError:
                    # No message for 90s, check connection
                    if not ws.open:
                        break
                    print(f"[HL-{precision_level}] No message for 90s, continuing...")
        except ConnectionClosed:
            raise
        except asyncio.CancelledError:
            raise
        except Exception as e:
            print(f"[HL-{precision_level}] Receive error: {e}")
            raise

    async def _run_connection(self, precision_level: str):
        """Run a single WebSocket connection with reconnection and heartbeat logic."""
        # Map precision level to config
        if precision_level == "precise":
            n_sig_figs = settings.hl_n_sig_figs_precise
        elif precision_level == "medium":
            n_sig_figs = settings.hl_n_sig_figs_medium
        elif precision_level == "aggregated":
            n_sig_figs = settings.hl_n_sig_figs_aggregated
        else:  # deep
            n_sig_figs = settings.hl_n_sig_figs_deep
        
        delay = 1
        
        while True:
            heartbeat_task = None
            try:
                print(f"[HL-{precision_level}] Connecting (nSigFigs={n_sig_figs})...")
                
                async with websockets.connect(
                    settings.hl_ws_url,
                    ping_interval=30,   # Send ping every 30s
                    ping_timeout=20,    # Allow 20s for pong (more lenient under load)
                    close_timeout=10
                ) as ws:
                    delay = 1  # Reset delay on success
                    
                    # Initialize last message time
                    self._last_message_time[precision_level] = time.time()
                    
                    # Store connection reference and update state
                    if precision_level == "precise":
                        self.ws_precise = ws
                        self._connected_precise = True
                        self.subscribed_coins_precise.clear()
                    elif precision_level == "medium":
                        self.ws_medium = ws
                        self._connected_medium = True
                        self.subscribed_coins_medium.clear()
                    elif precision_level == "aggregated":
                        self.ws_aggregated = ws
                        self._connected_aggregated = True
                        self.subscribed_coins_aggregated.clear()
                    else:  # deep
                        self.ws_deep = ws
                        self._connected_deep = True
                        self.subscribed_coins_deep.clear()
                    
                    # Update overall connection status
                    self.manager.hyperliquid_connected = (
                        self._connected_precise or 
                        self._connected_medium or 
                        self._connected_aggregated or
                        self._connected_deep
                    )
                    
                    print(f"[HL-{precision_level}] Connected!")
                    
                    # Subscribe to requested coins
                    for coin in list(self.requested_coins):
                        await self._subscribe_coin_on_ws(ws, coin, n_sig_figs, precision_level)
                        
                        # Track subscription
                        if precision_level == "precise":
                            self.subscribed_coins_precise.add(coin)
                        elif precision_level == "medium":
                            self.subscribed_coins_medium.add(coin)
                        elif precision_level == "aggregated":
                            self.subscribed_coins_aggregated.add(coin)
                        else:  # deep
                            self.subscribed_coins_deep.add(coin)
                        
                        await asyncio.sleep(0.15)  # Small delay between subscriptions
                    
                    # Start heartbeat monitor
                    heartbeat_task = asyncio.create_task(
                        self._heartbeat_monitor(ws, precision_level)
                    )
                    
                    # Message receive loop
                    await self._receive_messages(ws, precision_level)
                    
            except ConnectionClosed as e:
                print(f"[HL-{precision_level}] Connection closed: {e}")
            except asyncio.CancelledError:
                print(f"[HL-{precision_level}] Task cancelled, shutting down...")
                if heartbeat_task:
                    heartbeat_task.cancel()
                raise
            except Exception as e:
                print(f"[HL-{precision_level}] Error: {e}")
            finally:
                # Cancel heartbeat task if running
                if heartbeat_task and not heartbeat_task.done():
                    heartbeat_task.cancel()
                    try:
                        await heartbeat_task
                    except asyncio.CancelledError:
                        pass
            
            # Connection lost - update state
            if precision_level == "precise":
                self.ws_precise = None
                self._connected_precise = False
            elif precision_level == "medium":
                self.ws_medium = None
                self._connected_medium = False
            elif precision_level == "aggregated":
                self.ws_aggregated = None
                self._connected_aggregated = False
            else:  # deep
                self.ws_deep = None
                self._connected_deep = False
            
            self.manager.hyperliquid_connected = (
                self._connected_precise or 
                self._connected_medium or 
                self._connected_aggregated or
                self._connected_deep
            )
            
            print(f"[HL-{precision_level}] Reconnecting in {delay}s...")
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)
    
    async def run(self):
        """Run all four WebSocket connections concurrently."""
        await asyncio.gather(
            self._run_connection("precise"),
            self._run_connection("medium"),
            self._run_connection("aggregated"),
            self._run_connection("deep"),
            return_exceptions=True
        )


# Global client reference for API to use
_hyperliquid_client: Optional[HyperliquidClient] = None

def get_hyperliquid_client() -> Optional[HyperliquidClient]:
    return _hyperliquid_client

def set_hyperliquid_client(client: HyperliquidClient):
    global _hyperliquid_client
    _hyperliquid_client = client
