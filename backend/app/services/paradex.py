import asyncio
import time
import httpx
from typing import Dict, Set, Optional, List, Tuple

from ..config import settings
from .order_book import OrderBookManager

# Paradex connection behavior:
# - REST API supports deep order books via depth parameter
# - We use REST polling for order book snapshots (simpler, sufficient for depth visualization)
#
# REST API: GET /v1/orderbook/{market}?depth=N

# REST polling interval for snapshots (in seconds)
REST_POLL_INTERVAL_SECONDS = 1.0

# Depth for REST API calls (max levels to fetch)
REST_DEPTH = 100

# Price tick levels for aggregation
# NOTE: price_tick is an ABSOLUTE dollar amount, not percentage!
# For BTC at $100k: price_tick=10 = 0.01% buckets (good)
# For DOGE at $0.10: price_tick=10 = 10000% buckets (bad - collapses all orders)
#
# Strategy:
# - None: Raw data without aggregation (best precision, works for ALL coins)
# - 10, 50, 100: Used ONLY for BTC/ETH to get wider coverage
REST_PRICE_TICKS_BTC_ETH = [None, 10, 50, 100]  # BTC/ETH get aggregated views too
REST_PRICE_TICKS_OTHER = [None]  # Other coins just get raw data


class ParadexClient:
    """
    REST-only client for Paradex exchange order book data.
    
    Uses REST API polling for order book snapshots (100 levels).
    Simple and sufficient for depth comparison visualization.
    
    REST API:
    - GET /v1/orderbook/{market}?depth=100
    - Returns: {"bids": [[price, size], ...], "asks": [[price, size], ...]}
    
    Docs: https://docs.paradex.trade/api-reference/prod/markets/get-orderbook
    """
    
    def __init__(self, order_book_manager: OrderBookManager):
        self.manager = order_book_manager
        self._connected = False
        
        # HTTP client for REST API
        self.http_client: Optional[httpx.AsyncClient] = None
    
    def _parse_rest_orderbook(
        self, 
        data: dict,
        market_symbol: str
    ) -> Tuple[List[Tuple[float, float]], List[Tuple[float, float]]]:
        """
        Parse REST API orderbook response.
        
        REST format:
        {
            "market": "BTC-USD-PERP",
            "seq_no": 123456,
            "last_updated_at": 1234567890,
            "bids": [["88562.1", "0.00169"], ...],  // [price, size] arrays
            "asks": [["88568.3", "1.1472"], ...]
        }
        """
        bids = []
        asks = []
        
        for level in data.get("bids", []):
            try:
                # Each level is [price, size] array
                price = float(level[0])
                size = float(level[1])
                if price > 0 and size > 0:
                    bids.append((price, size))
            except (ValueError, TypeError, IndexError):
                continue
        
        for level in data.get("asks", []):
            try:
                # Each level is [price, size] array
                price = float(level[0])
                size = float(level[1])
                if price > 0 and size > 0:
                    asks.append((price, size))
            except (ValueError, TypeError, IndexError):
                continue
        
        return bids, asks
    
    async def _fetch_orderbook_rest(self, market_symbol: str, price_tick: Optional[int] = None) -> bool:
        """
        Fetch order book from REST API with optional price_tick aggregation.
        
        price_tick=None: Raw order book without aggregation (full precision)
        price_tick=10/50/100: Aggregated view (wider coverage, less precision)
        
        Returns True if successful.
        """
        if not self.http_client:
            return False
        
        try:
            url = f"{settings.paradex_api_url}/orderbook/{market_symbol}"
            params = {"depth": REST_DEPTH}
            if price_tick is not None:
                params["price_tick"] = price_tick
            
            response = await self.http_client.get(url, params=params)
            
            if response.status_code == 200:
                data = response.json()
                bids, asks = self._parse_rest_orderbook(data, market_symbol)
                
                if bids or asks:
                    # Find internal symbol for this Paradex market
                    for internal_symbol, market_info in self.manager.markets.items():
                        if market_info.paradex_symbol == market_symbol:
                            await self.manager.update_paradex_book(
                                symbol=internal_symbol,
                                bids=bids,
                                asks=asks,
                                is_snapshot=True,
                                price_tick=price_tick,
                                timestamp=int(time.time() * 1000)
                            )
                            return True
                    return False
                else:
                    return False
            else:
                print(f"[Paradex] Error fetching {market_symbol}: HTTP {response.status_code}")
                return False
                
        except Exception as e:
            print(f"[Paradex] Error fetching {market_symbol}: {e}")
            return False
    
    async def _rest_polling_loop(self):
        """
        Continuously poll REST API for order book snapshots.
        
        Strategy:
        - BTC/ETH: Fetch raw + aggregated views (more liquidity, need wider coverage)
        - Other coins: Just raw data (price_tick aggregation breaks for low-priced coins)
        """
        print(f"[Paradex] Starting REST polling (depth={REST_DEPTH}, interval={REST_POLL_INTERVAL_SECONDS}s)")
        print(f"[Paradex] BTC/ETH: raw + aggregated (ticks={REST_PRICE_TICKS_BTC_ETH})")
        print(f"[Paradex] Other coins: raw only")
        
        while True:
            try:
                # Get all Paradex markets to poll
                markets_to_poll = []
                for internal_symbol, market_info in self.manager.markets.items():
                    if market_info.paradex_symbol:
                        markets_to_poll.append((internal_symbol, market_info.paradex_symbol))
                
                if not markets_to_poll:
                    await asyncio.sleep(5)
                    continue
                
                # Poll each market with appropriate price_tick strategy
                for internal_symbol, market_symbol in markets_to_poll:
                    # Use different price_tick strategies based on coin
                    if internal_symbol in ("BTC", "ETH"):
                        price_ticks = REST_PRICE_TICKS_BTC_ETH
                    else:
                        price_ticks = REST_PRICE_TICKS_OTHER
                    
                    for price_tick in price_ticks:
                        success = await self._fetch_orderbook_rest(market_symbol, price_tick)
                        if success:
                            self._connected = True
                            self.manager.paradex_connected = True
                        
                        # Small delay between requests to avoid rate limiting
                        await asyncio.sleep(0.05)
                
                # Wait before next poll cycle
                await asyncio.sleep(REST_POLL_INTERVAL_SECONDS)
                
            except asyncio.CancelledError:
                print("[Paradex] Polling loop cancelled")
                raise
            except Exception as e:
                print(f"[Paradex] Error in polling loop: {e}")
                await asyncio.sleep(5)
    
    async def run(self):
        """Run the Paradex client with REST polling."""
        # Wait for markets to be discovered
        await asyncio.sleep(2)
        
        # Check if we have any Paradex markets
        has_paradex_markets = any(
            market_info.paradex_symbol 
            for market_info in self.manager.markets.values()
        )
        
        if not has_paradex_markets:
            print("[Paradex] No Paradex markets to subscribe to")
            return
        
        # Initialize HTTP client
        self.http_client = httpx.AsyncClient(timeout=10.0)
        
        try:
            # Run REST polling
            await self._rest_polling_loop()
        finally:
            if self.http_client:
                await self.http_client.aclose()
    
    async def request_subscription(self, market_symbol: str):
        """Request subscription to a Paradex market (called from routes)."""
        # REST polling automatically covers all markets
        pass
    
    @property
    def connected(self) -> bool:
        return self._connected


# Global client reference
_paradex_client: Optional[ParadexClient] = None

def get_paradex_client() -> Optional[ParadexClient]:
    return _paradex_client

def set_paradex_client(client: ParadexClient):
    global _paradex_client
    _paradex_client = client
