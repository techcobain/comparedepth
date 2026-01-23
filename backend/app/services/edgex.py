import asyncio
import json
import time
from typing import Dict, Set, Optional, List, Tuple
import websockets
from websockets.exceptions import ConnectionClosed
import httpx

from ..config import settings
from .order_book import OrderBookManager

# EdgeX connection behavior:
# - WebSocket URL: wss://quote.edgex.exchange/api/v1/public/ws
# - Need to fetch contract IDs from metadata API first
# - Messages can be SNAPSHOT or CHANGED (deltas)
# - For deltas, size="0" means remove the level

HEARTBEAT_INTERVAL_SECONDS = 20
RECONNECT_TIMEOUT_SECONDS = 60


class EdgeXClient:
    """
    WebSocket client for EdgeX exchange order book data.
    
    EdgeX requires:
    1. Fetching contract metadata from REST API to get contract IDs
    2. Using contract IDs in WebSocket subscriptions
    
    Message format:
    - Subscription: {"op": "subscribe", "args": ["depth.{contractId}.{levels}"]}
    - Response: {"type": "quote-event", "channel": "depth.{contractId}.{levels}", 
                 "content": {"dataType": "Snapshot|changed", "data": [...]}}
    - For CHANGED (delta): size="0" means remove the level
    
    Docs: https://edgex-1.gitbook.io/edgeX-documentation/api/websocket-api
    """
    
    def __init__(self, order_book_manager: OrderBookManager):
        self.manager = order_book_manager
        self._connected = False
        self._subscription_lock = asyncio.Lock()
        
        # Contract ID mappings
        # symbol -> contractId (e.g., "BTC" -> "10000001")
        self.contract_ids: Dict[str, str] = {}
        # contractId -> symbol (reverse mapping)
        self.contract_to_symbol: Dict[str, str] = {}
        
        # Track subscribed contracts
        self.subscribed_contracts: Set[str] = set()
        
        # WebSocket connection
        self.ws: Optional[websockets.WebSocketClientProtocol] = None
        
        # Sequence tracking for reconnection
        self.sequences: Dict[str, int] = {}  # contractId -> last sequence
    
    async def fetch_contract_metadata(self) -> bool:
        """
        Fetch contract metadata from EdgeX API to get contract IDs.
        
        API: https://pro.edgex.exchange/api/v1/public/meta/getMetaData
        Returns contractList with contractId and contractName (SYMBOLUSD format)
        """
        url = f"{settings.edgex_api_url}/meta/getMetaData"
        
        async with httpx.AsyncClient() as client:
            try:
                print(f"[EdgeX] Fetching contract metadata from {url}...")
                response = await client.get(url, timeout=30.0)
                response.raise_for_status()
                data = response.json()
                
                if data.get("code") != "SUCCESS":
                    print(f"[EdgeX] API returned error: {data.get('msg')}")
                    return False
                
                contract_list = data.get("data", {}).get("contractList", [])
                
                for contract in contract_list:
                    contract_id = contract.get("contractId")
                    contract_name = contract.get("contractName", "")  # e.g., "BTCUSD"
                    enable_trade = contract.get("enableTrade", False)
                    
                    if not contract_id or not contract_name:
                        continue
                    
                    # Extract symbol from contract name (remove USD suffix)
                    if contract_name.endswith("USD"):
                        symbol = contract_name[:-3]  # "BTCUSD" -> "BTC"
                    else:
                        symbol = contract_name
                    
                    # Only track tradeable contracts
                    if enable_trade:
                        self.contract_ids[symbol] = contract_id
                        self.contract_to_symbol[contract_id] = symbol
                
                print(f"[EdgeX] Loaded {len(self.contract_ids)} contract IDs")
                return True
                
            except Exception as e:
                print(f"[EdgeX] Error fetching contract metadata: {e}")
                return False
    
    def get_contract_id(self, symbol: str) -> Optional[str]:
        """Get EdgeX contract ID for a symbol."""
        return self.contract_ids.get(symbol)
    
    def _parse_orderbook_message(
        self, 
        content: dict
    ) -> Tuple[Optional[str], List[Tuple[float, float]], List[Tuple[float, float]], bool, Optional[int]]:
        """
        Parse EdgeX orderbook message content.
        Returns (symbol, bids, asks, is_snapshot, sequence).
        
        EdgeX format:
        {
            "dataType": "Snapshot",
            "channel": "depth.10000001.200",
            "data": [{
                "contractId": "10000001",
                "depthType": "Snapshot" or "CHANGED",
                "bids": [{"price": "89748.0", "size": "1.799"}, ...],
                "asks": [{"price": "89749.8", "size": "3.704"}, ...],
                "startVersion": "...",
                "endVersion": "..."
            }]
        }
        
        Bids/Asks are arrays of objects with "price" and "size" keys.
        For CHANGED: size=0 means deletion, otherwise it's absolute size replacement.
        """
        data_type = content.get("dataType", "")
        is_snapshot = data_type.lower() == "snapshot"
        
        data_list = content.get("data", [])
        if not data_list:
            return None, [], [], is_snapshot, None
        
        # Take first data entry
        data = data_list[0]
        
        contract_id = data.get("contractId")
        if not contract_id:
            return None, [], [], is_snapshot, None
        
        symbol = self.contract_to_symbol.get(contract_id)
        if not symbol:
            return None, [], [], is_snapshot, None
        
        # Check depthType in data for more accurate snapshot detection
        depth_type = data.get("depthType", "")
        if depth_type:
            is_snapshot = depth_type.lower() == "snapshot"
        
        # Parse sequence for ordering
        sequence = None
        try:
            end_version = data.get("endVersion")
            if end_version:
                sequence = int(end_version)
        except (ValueError, TypeError):
            pass
        
        bids = []
        asks = []
        
        # Parse bids - format: [{"price": "...", "size": "..."}, ...]
        for level in data.get("bids", []):
            try:
                if isinstance(level, dict):
                    price = float(level.get("price", 0))
                    size = float(level.get("size", 0))
                    if price > 0:
                        bids.append((price, size))
            except (ValueError, TypeError):
                continue
        
        # Parse asks - format: [{"price": "...", "size": "..."}, ...]
        for level in data.get("asks", []):
            try:
                if isinstance(level, dict):
                    price = float(level.get("price", 0))
                    size = float(level.get("size", 0))
                    if price > 0:
                        asks.append((price, size))
            except (ValueError, TypeError):
                continue
        
        return symbol, bids, asks, is_snapshot, sequence
    
    async def _handle_message(self, message: str):
        """Handle incoming WebSocket message."""
        try:
            data = json.loads(message)
            
            msg_type = data.get("type")
            
            # Handle subscription confirmations
            if msg_type == "subscribed":
                channel = data.get("channel", "")
                print(f"[EdgeX] Subscription confirmed: {channel}")
                return
            
            # Handle payload messages (order book data)
            if msg_type not in ("payload", "quote-event"):
                # Other message types we don't handle (connected, ping, etc.)
                return
            
            content = data.get("content", {})
            channel = data.get("channel", "") or content.get("channel", "")
            
            if not channel.startswith("depth."):
                return
            
            symbol, bids, asks, is_snapshot, sequence = self._parse_orderbook_message(content)
            
            if not symbol:
                return
            
            # Find the internal symbol for this EdgeX symbol
            for internal_symbol, market_info in self.manager.markets.items():
                if market_info.edgex_symbol == symbol:
                    if is_snapshot:
                        print(f"[EdgeX] Received snapshot for {symbol}: {len(bids)} bids, {len(asks)} asks")
                    await self.manager.update_edgex_book(
                        symbol=internal_symbol,
                        bids=bids,
                        asks=asks,
                        is_snapshot=is_snapshot,
                        timestamp=int(time.time() * 1000)
                    )
                    break
                
        except json.JSONDecodeError as e:
            print(f"[EdgeX] JSON decode error: {e}")
        except Exception as e:
            print(f"[EdgeX] Error handling message: {e}")
    
    async def _subscribe_contract(self, ws: websockets.WebSocketClientProtocol, contract_id: str):
        """Send subscription message for a contract."""
        if contract_id in self.subscribed_contracts:
            return
        
        if not ws.open:
            return
        
        try:
            # EdgeX subscription format:
            # {"type": "subscribe", "channel": "depth.{contractId}.{levels}"}
            channel = f"depth.{contract_id}.{settings.edgex_depth_levels}"
            subscribe_msg = {
                "type": "subscribe",
                "channel": channel
            }
            await asyncio.wait_for(ws.send(json.dumps(subscribe_msg)), timeout=10.0)
            self.subscribed_contracts.add(contract_id)
            
            symbol = self.contract_to_symbol.get(contract_id, contract_id)
            print(f"[EdgeX] Subscribed to {symbol} (contract: {contract_id}, levels: {settings.edgex_depth_levels})")
        except asyncio.TimeoutError:
            print(f"[EdgeX] Timeout subscribing to contract {contract_id}")
        except ConnectionClosed:
            pass
        except Exception as e:
            print(f"[EdgeX] Error subscribing to contract {contract_id}: {e}")
    
    async def _heartbeat_loop(self, ws: websockets.WebSocketClientProtocol):
        """Background task to send periodic pings."""
        try:
            while ws.open:
                await asyncio.sleep(HEARTBEAT_INTERVAL_SECONDS)
                if not ws.open:
                    return
                try:
                    pong = await ws.ping()
                    await asyncio.wait_for(pong, timeout=15.0)
                except asyncio.TimeoutError:
                    print("[EdgeX] Ping timeout")
                except ConnectionClosed:
                    return
        except asyncio.CancelledError:
            pass
        except ConnectionClosed:
            pass  # Will reconnect
        except Exception as e:
            print(f"[EdgeX] Heartbeat loop error: {e}")
    
    async def _run_connection(self):
        """Run the WebSocket connection."""
        delay = 1
        
        while True:
            try:
                print(f"[EdgeX] Connecting to {settings.edgex_ws_url}...")
                
                async with websockets.connect(
                    settings.edgex_ws_url,
                    ping_interval=30,
                    ping_timeout=20,
                    close_timeout=10
                ) as ws:
                    self.ws = ws
                    delay = 1  # Reset delay on success
                    self._connected = True
                    self.manager.edgex_connected = True
                    
                    print("[EdgeX] Connected!")
                    
                    # Subscribe to all known EdgeX contracts
                    for internal_symbol, market_info in self.manager.markets.items():
                        if market_info.edgex_symbol:
                            contract_id = self.get_contract_id(market_info.edgex_symbol)
                            if contract_id:
                                await self._subscribe_contract(ws, contract_id)
                    
                    print(f"[EdgeX] Subscribed to {len(self.subscribed_contracts)} contracts")
                    
                    # Start heartbeat task
                    heartbeat_task = asyncio.create_task(self._heartbeat_loop(ws))
                    
                    try:
                        # Message receive loop with timeout check
                        while True:
                            try:
                                message = await asyncio.wait_for(
                                    ws.recv(),
                                    timeout=RECONNECT_TIMEOUT_SECONDS
                                )
                                await self._handle_message(message)
                                    
                            except asyncio.TimeoutError:
                                print(f"[EdgeX] No message for {RECONNECT_TIMEOUT_SECONDS}s, reconnecting...")
                                break
                    finally:
                        heartbeat_task.cancel()
                        try:
                            await heartbeat_task
                        except asyncio.CancelledError:
                            pass
                        
            except ConnectionClosed as e:
                print(f"[EdgeX] Connection closed: {e}")
            except asyncio.CancelledError:
                print("[EdgeX] Task cancelled, shutting down...")
                raise
            except Exception as e:
                print(f"[EdgeX] Error: {e}")
            
            # Connection lost
            self._connected = False
            self.manager.edgex_connected = False
            self.ws = None
            self.subscribed_contracts.clear()
            self.sequences.clear()
            
            print(f"[EdgeX] Reconnecting in {delay}s...")
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)
    
    async def run(self):
        """Run the EdgeX WebSocket client."""
        # Wait a bit for markets to be discovered
        await asyncio.sleep(2)
        
        # Fetch contract metadata
        success = await self.fetch_contract_metadata()
        if not success:
            print("[EdgeX] Failed to fetch contract metadata, retrying in 10s...")
            await asyncio.sleep(10)
            success = await self.fetch_contract_metadata()
            if not success:
                print("[EdgeX] Still failed to fetch contract metadata, giving up")
                return
        
        # Check if we have any EdgeX markets
        has_edgex_markets = any(
            market_info.edgex_symbol 
            for market_info in self.manager.markets.values()
        )
        
        if not has_edgex_markets:
            print("[EdgeX] No EdgeX markets to subscribe to")
            return
        
        await self._run_connection()
    
    @property
    def connected(self) -> bool:
        return self._connected


# Global client reference
_edgex_client: Optional[EdgeXClient] = None

def get_edgex_client() -> Optional[EdgeXClient]:
    return _edgex_client

def set_edgex_client(client: EdgeXClient):
    global _edgex_client
    _edgex_client = client
