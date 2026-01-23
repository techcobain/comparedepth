import asyncio
import json
import time
from typing import Dict, Set, Optional, List, Tuple
import websockets
from websockets.exceptions import ConnectionClosed

from ..config import settings
from .order_book import OrderBookManager

# Extended ping/pong behavior (from docs):
# - Server sends pings every 15 seconds
# - Server expects pong response within 10 seconds
# - Server will respond to client pings with pongs
#
# The websockets library automatically:
# 1. Responds to server pings with pongs (WebSocket protocol standard)
# 2. Sends client pings at ping_interval and expects pong within ping_timeout

# If no message received for this long, assume connection is dead and reconnect
RECONNECT_TIMEOUT_SECONDS = 30  # Should receive data or ping within 15s, so 30s is safe


class ExtendedClient:
    """
    WebSocket client for Extended exchange order book data.
    
    Extended provides full order book via WebSocket with SNAPSHOT and DELTA updates.
    - Full book: 100ms push frequency
    - Initial response is a snapshot, then deltas, with periodic snapshots every minute
    - Server pings every 15s, expects pong within 10s (handled automatically by websockets lib)
    
    Docs: wss://api.starknet.extended.exchange
    Endpoint: /stream.extended.exchange/v1/orderbooks/{market}
    """
    
    def __init__(self, order_book_manager: OrderBookManager):
        self.manager = order_book_manager
        self.ws: Optional[websockets.WebSocketClientProtocol] = None
        self.subscribed_markets: Set[str] = set()
        self.requested_markets: Set[str] = set()
        self._subscription_lock = asyncio.Lock()
        self._connected = False
        self._last_message_time: float = 0
        
        # Track sequence numbers per market for delta ordering
        self._sequence_numbers: Dict[str, int] = {}
    
    async def request_subscription(self, market: str):
        """Request subscription to a market (e.g., 'BTC-USD')."""
        self.requested_markets.add(market)
        # Extended uses separate WebSocket connections per market
        # We'll handle this by creating connections as needed
    
    def _parse_orderbook_message(
        self, 
        data: dict
    ) -> Tuple[str, str, List[Tuple[float, float]], List[Tuple[float, float]], Optional[int], int]:
        """
        Parse Extended orderbook message.
        Returns (market, msg_type, bids, asks, timestamp, sequence).
        """
        msg_type = data.get("type", "SNAPSHOT")
        timestamp = data.get("ts")
        seq = data.get("seq", 0)
        
        book_data = data.get("data", {})
        market = book_data.get("m", "")
        
        bids = []
        asks = []
        
        # Parse bids
        for level in book_data.get("b", []):
            try:
                price = float(level.get("p", 0))
                size = float(level.get("q", 0))
                if price > 0:  # Only add valid prices
                    bids.append((price, size))
            except (ValueError, TypeError):
                continue
        
        # Parse asks
        for level in book_data.get("a", []):
            try:
                price = float(level.get("p", 0))
                size = float(level.get("q", 0))
                if price > 0:  # Only add valid prices
                    asks.append((price, size))
            except (ValueError, TypeError):
                continue
        
        return market, msg_type, bids, asks, timestamp, seq
    
    async def _handle_message(self, message: str, market: str):
        """Handle incoming WebSocket message."""
        try:
            data = json.loads(message)
            
            parsed_market, msg_type, bids, asks, timestamp, seq = self._parse_orderbook_message(data)
            
            if not parsed_market:
                parsed_market = market
            
            # Check sequence number for deltas
            expected_seq = self._sequence_numbers.get(parsed_market, 0) + 1
            
            if msg_type == "SNAPSHOT":
                # Snapshot resets sequence
                self._sequence_numbers[parsed_market] = seq
                is_snapshot = True
            else:
                # Delta - check sequence
                if seq != expected_seq and expected_seq > 1:
                    print(f"[Extended] Sequence gap for {parsed_market}: expected {expected_seq}, got {seq}. Reconnecting...")
                    return "reconnect"
                self._sequence_numbers[parsed_market] = seq
                is_snapshot = False
            
            # Find the symbol for this market
            for symbol, market_info in self.manager.markets.items():
                if market_info.extended_market == parsed_market:
                    await self.manager.update_extended_book(
                        symbol=symbol,
                        bids=bids,
                        asks=asks,
                        is_snapshot=is_snapshot,
                        timestamp=timestamp
                    )
                    break
            
            return None
                
        except json.JSONDecodeError as e:
            print(f"[Extended] JSON decode error: {e}")
        except Exception as e:
            print(f"[Extended] Error handling message: {e}")
        
        return None
    
    async def _send_ping(self, ws: websockets.WebSocketClientProtocol):
        """Send a ping to keep the connection alive."""
        if not ws.open:
            return
        try:
            pong = await ws.ping()
            await asyncio.wait_for(pong, timeout=15.0)
        except asyncio.TimeoutError:
            print("[Extended] Ping timeout")
        except ConnectionClosed:
            pass  # Will reconnect
        except Exception as e:
            print(f"[Extended] Error sending ping: {e}")
    
    async def _run_market_connection(self, market: str):
        """Run WebSocket connection for a specific market."""
        delay = 1
        
        while True:
            try:
                # Build the WebSocket URL for this market
                ws_url = f"{settings.extended_ws_url}/stream.extended.exchange/v1/orderbooks/{market}"
                
                print(f"[Extended] Connecting to {market}...")
                
                async with websockets.connect(
                    ws_url,
                    ping_interval=30,  # Send client ping every 30s
                    ping_timeout=20,   # Allow 20s for pong (more lenient under load)
                    close_timeout=10
                ) as ws:
                    delay = 1  # Reset delay on success
                    self._last_message_time = time.time()
                    self._connected = True
                    self.manager.extended_connected = True
                    self.subscribed_markets.add(market)
                    
                    print(f"[Extended] Connected to {market}!")
                    
                    # Message receive loop with timeout check
                    while True:
                        try:
                            message = await asyncio.wait_for(
                                ws.recv(),
                                timeout=RECONNECT_TIMEOUT_SECONDS
                            )
                            self._last_message_time = time.time()
                            
                            result = await self._handle_message(message, market)
                            if result == "reconnect":
                                break
                                
                        except asyncio.TimeoutError:
                            # No message for 60s - force reconnection
                            print(f"[Extended] No message for {RECONNECT_TIMEOUT_SECONDS}s on {market}, reconnecting...")
                            break
                    
            except ConnectionClosed as e:
                print(f"[Extended] Connection closed for {market}: {e}")
            except asyncio.CancelledError:
                print(f"[Extended] Task cancelled for {market}, shutting down...")
                raise
            except Exception as e:
                print(f"[Extended] Error for {market}: {e}")
            
            # Connection lost
            self.subscribed_markets.discard(market)
            self._sequence_numbers.pop(market, None)
            
            # Update connection status
            self._connected = len(self.subscribed_markets) > 0
            self.manager.extended_connected = self._connected
            
            print(f"[Extended] Reconnecting to {market} in {delay}s...")
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)
    
    async def run(self):
        """Run WebSocket connections for all requested markets."""
        # Wait a bit for markets to be discovered
        await asyncio.sleep(2)
        
        # Get all Extended markets from the manager
        extended_markets = set()
        for symbol, market_info in self.manager.markets.items():
            if market_info.extended_market:
                extended_markets.add(market_info.extended_market)
        
        if not extended_markets:
            print("[Extended] No Extended markets to subscribe to")
            return
        
        print(f"[Extended] Starting connections for {len(extended_markets)} markets...")
        
        # Create a task for each market
        tasks = [
            self._run_market_connection(market)
            for market in extended_markets
        ]
        
        await asyncio.gather(*tasks, return_exceptions=True)


# Global client reference
_extended_client: Optional[ExtendedClient] = None

def get_extended_client() -> Optional[ExtendedClient]:
    return _extended_client

def set_extended_client(client: ExtendedClient):
    global _extended_client
    _extended_client = client
