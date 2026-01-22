import asyncio
from typing import Dict, Optional, List, Tuple
from dataclasses import dataclass, field
from ..models.schemas import PriceLevel, DepthData, DepthPoint, MarketInfo


@dataclass
class OrderBookState:
    """Holds the current state of an order book for one exchange."""
    bids: Dict[float, float] = field(default_factory=dict)  # price -> size
    asks: Dict[float, float] = field(default_factory=dict)  # price -> size
    timestamp: Optional[int] = None
    
    def update_level(self, side: str, price: float, size: float):
        """Update a single price level. If size is 0 or negative, remove the level."""
        book = self.bids if side == "bid" else self.asks
        if size <= 0:
            book.pop(price, None)
        else:
            book[price] = size
    
    def apply_delta_level(self, side: str, price: float, size_change: float):
        """
        Apply a delta change to a price level (Extended-style).
        
        - Positive size_change: add to existing level (or create new)
        - Negative size_change: subtract from existing level
        - If resulting size <= 0, remove the level
        """
        book = self.bids if side == "bid" else self.asks
        current_size = book.get(price, 0)
        new_size = current_size + size_change
        
        if new_size <= 0:
            book.pop(price, None)
        else:
            book[price] = new_size
    
    def set_full_book(self, bids: List[Tuple[float, float]], asks: List[Tuple[float, float]]):
        """Replace the entire book with new data."""
        self.bids = {price: size for price, size in bids if size > 0}
        self.asks = {price: size for price, size in asks if size > 0}
    
    def get_sorted_bids(self) -> List[PriceLevel]:
        """Return bids sorted by price descending (best bid first)."""
        return [
            PriceLevel(price=p, size=s) 
            for p, s in sorted(self.bids.items(), key=lambda x: -x[0])
        ]
    
    def get_sorted_asks(self) -> List[PriceLevel]:
        """Return asks sorted by price ascending (best ask first)."""
        return [
            PriceLevel(price=p, size=s) 
            for p, s in sorted(self.asks.items(), key=lambda x: x[0])
        ]
    
    def get_mid_price(self) -> Optional[float]:
        """Calculate mid price from best bid and ask."""
        if not self.bids or not self.asks:
            return None
        best_bid = max(self.bids.keys())
        best_ask = min(self.asks.keys())
        return (best_bid + best_ask) / 2
    
    def is_ready(self) -> bool:
        """Check if we have data on both sides."""
        return bool(self.bids and self.asks)
    
    def get_worst_bid_price(self) -> Optional[float]:
        """Get the worst (lowest) bid price."""
        return min(self.bids.keys()) if self.bids else None
    
    def get_worst_ask_price(self) -> Optional[float]:
        """Get the worst (highest) ask price."""
        return max(self.asks.keys()) if self.asks else None


class OrderBookManager:
    """Manages order book state for all markets across all exchanges."""
    
    def __init__(self):
        # symbol -> OrderBookState
        self.lighter_books: Dict[str, OrderBookState] = {}
        
        # Hyperliquid: four versions for different precision levels
        self.hl_books_precise: Dict[str, OrderBookState] = {}      # nSigFigs=5
        self.hl_books_medium: Dict[str, OrderBookState] = {}       # nSigFigs=4
        self.hl_books_aggregated: Dict[str, OrderBookState] = {}   # nSigFigs=3
        self.hl_books_deep: Dict[str, OrderBookState] = {}         # nSigFigs=2
        
        # Extended: single full order book
        self.extended_books: Dict[str, OrderBookState] = {}
        
        # Pacifica: multiple books for different aggregation levels
        # agg_level 1 is most granular, higher levels aggregate more
        self.pacifica_books_1: Dict[str, OrderBookState] = {}    # agg_level=1 (most precise)
        self.pacifica_books_2: Dict[str, OrderBookState] = {}    # agg_level=2
        self.pacifica_books_5: Dict[str, OrderBookState] = {}    # agg_level=5
        self.pacifica_books_10: Dict[str, OrderBookState] = {}   # agg_level=10
        self.pacifica_books_100: Dict[str, OrderBookState] = {}  # agg_level=100
        self.pacifica_books_1000: Dict[str, OrderBookState] = {} # agg_level=1000 (deepest)
        
        # EdgeX: single order book with snapshot/delta updates
        self.edgex_books: Dict[str, OrderBookState] = {}
        
        # Paradex: multiple books for different price ticks (finest to coarsest aggregation)
        # NOTE: price_tick is ABSOLUTE dollar amount, not percentage!
        # For low-priced coins, price_tick aggregation doesn't work (collapses all orders)
        # 
        # Strategy:
        # - Raw (None): Full precision, no aggregation - works for ALL coins
        # - tick_10/50/100: Only for BTC/ETH (high-priced coins) for wider coverage
        self.paradex_books_raw: Dict[str, OrderBookState] = {}  # Raw (no aggregation)
        self.paradex_books_tick_10: Dict[str, OrderBookState] = {}  # BTC/ETH only
        self.paradex_books_tick_50: Dict[str, OrderBookState] = {}  # BTC/ETH only
        self.paradex_books_tick_100: Dict[str, OrderBookState] = {}  # BTC/ETH only
        
        # Binance: single order book with depth stream snapshots
        self.binance_books: Dict[str, OrderBookState] = {}
        
        # Bybit: single order book with snapshot + delta updates
        self.bybit_books: Dict[str, OrderBookState] = {}
        
        # Market mappings
        self.markets: Dict[str, MarketInfo] = {}  # symbol -> MarketInfo
        self.lighter_id_to_symbol: Dict[int, str] = {}  # market_id -> symbol
        
        # Connection status
        self.lighter_connected: bool = False
        self.hyperliquid_connected: bool = False
        self.extended_connected: bool = False
        self.pacifica_connected: bool = False
        self.edgex_connected: bool = False
        self.paradex_connected: bool = False
        self.binance_connected: bool = False
        self.bybit_connected: bool = False
        
        # Lock for thread-safe updates
        self._lock = asyncio.Lock()
    
    async def register_market(
        self, 
        symbol: str, 
        lighter_market_id: int, 
        hl_coin: str,
        extended_market: Optional[str] = None,
        pacifica_symbol: Optional[str] = None,
        edgex_symbol: Optional[str] = None,
        paradex_symbol: Optional[str] = None,
        binance_symbol: Optional[str] = None,
        bybit_symbol: Optional[str] = None
    ):
        """Register a market that exists on all exchanges."""
        async with self._lock:
            market_info = MarketInfo(
                symbol=symbol,
                lighter_market_id=lighter_market_id,
                hl_coin=hl_coin,
                extended_market=extended_market,
                pacifica_symbol=pacifica_symbol,
                edgex_symbol=edgex_symbol,
                paradex_symbol=paradex_symbol,
                binance_symbol=binance_symbol,
                bybit_symbol=bybit_symbol
            )
            self.markets[symbol] = market_info
            self.lighter_id_to_symbol[lighter_market_id] = symbol
            
            # Initialize order book states
            if symbol not in self.lighter_books:
                self.lighter_books[symbol] = OrderBookState()
            if symbol not in self.hl_books_precise:
                self.hl_books_precise[symbol] = OrderBookState()
            if symbol not in self.hl_books_medium:
                self.hl_books_medium[symbol] = OrderBookState()
            if symbol not in self.hl_books_aggregated:
                self.hl_books_aggregated[symbol] = OrderBookState()
            if symbol not in self.hl_books_deep:
                self.hl_books_deep[symbol] = OrderBookState()
            if symbol not in self.extended_books:
                self.extended_books[symbol] = OrderBookState()
            # Initialize all Pacifica aggregation level books
            if symbol not in self.pacifica_books_1:
                self.pacifica_books_1[symbol] = OrderBookState()
            if symbol not in self.pacifica_books_2:
                self.pacifica_books_2[symbol] = OrderBookState()
            if symbol not in self.pacifica_books_5:
                self.pacifica_books_5[symbol] = OrderBookState()
            if symbol not in self.pacifica_books_10:
                self.pacifica_books_10[symbol] = OrderBookState()
            if symbol not in self.pacifica_books_100:
                self.pacifica_books_100[symbol] = OrderBookState()
            if symbol not in self.pacifica_books_1000:
                self.pacifica_books_1000[symbol] = OrderBookState()
            # Initialize EdgeX book
            if symbol not in self.edgex_books:
                self.edgex_books[symbol] = OrderBookState()
            # Initialize Paradex books for all precision levels
            if symbol not in self.paradex_books_raw:
                self.paradex_books_raw[symbol] = OrderBookState()
            if symbol not in self.paradex_books_tick_10:
                self.paradex_books_tick_10[symbol] = OrderBookState()
            if symbol not in self.paradex_books_tick_50:
                self.paradex_books_tick_50[symbol] = OrderBookState()
            if symbol not in self.paradex_books_tick_100:
                self.paradex_books_tick_100[symbol] = OrderBookState()
            # Initialize Binance book
            if symbol not in self.binance_books:
                self.binance_books[symbol] = OrderBookState()
            # Initialize Bybit book
            if symbol not in self.bybit_books:
                self.bybit_books[symbol] = OrderBookState()
    
    def get_symbol_from_lighter_id(self, market_id: int) -> Optional[str]:
        """Get symbol from Lighter market ID."""
        return self.lighter_id_to_symbol.get(market_id)
    
    def get_market_info(self, symbol: str) -> Optional[MarketInfo]:
        """Get market info for a symbol."""
        return self.markets.get(symbol)
    
    def get_all_markets(self) -> List[MarketInfo]:
        """Get all registered markets."""
        return list(self.markets.values())
    
    async def update_lighter_book(
        self, 
        symbol: str, 
        bids: List[Tuple[float, float]], 
        asks: List[Tuple[float, float]],
        is_snapshot: bool = False,
        timestamp: Optional[int] = None
    ):
        """Update Lighter order book state."""
        async with self._lock:
            if symbol not in self.lighter_books:
                self.lighter_books[symbol] = OrderBookState()
            
            book = self.lighter_books[symbol]
            
            if is_snapshot:
                book.set_full_book(bids, asks)
            else:
                # Apply incremental updates
                for price, size in bids:
                    book.update_level("bid", price, size)
                for price, size in asks:
                    book.update_level("ask", price, size)
            
            if timestamp:
                book.timestamp = timestamp
    
    async def update_hyperliquid_book(
        self,
        symbol: str,
        bids: List[Tuple[float, float]],
        asks: List[Tuple[float, float]],
        timestamp: Optional[int] = None,
        precision_level: str = "precise"  # "precise" (5), "medium" (4), "aggregated" (3), or "deep" (2)
    ):
        """Update Hyperliquid order book state (always full replacement)."""
        async with self._lock:
            if precision_level == "precise":
                if symbol not in self.hl_books_precise:
                    self.hl_books_precise[symbol] = OrderBookState()
                book = self.hl_books_precise[symbol]
            elif precision_level == "medium":
                if symbol not in self.hl_books_medium:
                    self.hl_books_medium[symbol] = OrderBookState()
                book = self.hl_books_medium[symbol]
            elif precision_level == "aggregated":
                if symbol not in self.hl_books_aggregated:
                    self.hl_books_aggregated[symbol] = OrderBookState()
                book = self.hl_books_aggregated[symbol]
            else:  # deep
                if symbol not in self.hl_books_deep:
                    self.hl_books_deep[symbol] = OrderBookState()
                book = self.hl_books_deep[symbol]
            
            book.set_full_book(bids, asks)
            
            if timestamp:
                book.timestamp = timestamp
    
    async def update_extended_book(
        self,
        symbol: str,
        bids: List[Tuple[float, float]],
        asks: List[Tuple[float, float]],
        is_snapshot: bool = True,
        timestamp: Optional[int] = None
    ):
        """
        Update Extended order book state (supports snapshots and deltas).
        
        Extended uses signed delta quantities:
        - Positive q: add to existing level
        - Negative q: subtract from existing level
        """
        async with self._lock:
            if symbol not in self.extended_books:
                self.extended_books[symbol] = OrderBookState()
            
            book = self.extended_books[symbol]
            
            if is_snapshot:
                # Snapshot: replace entire book with absolute sizes
                book.set_full_book(bids, asks)
            else:
                # Delta: apply signed changes to existing levels
                for price, size_change in bids:
                    book.apply_delta_level("bid", price, size_change)
                for price, size_change in asks:
                    book.apply_delta_level("ask", price, size_change)
            
            if timestamp:
                book.timestamp = timestamp
    
    async def update_pacifica_book(
        self,
        symbol: str,
        bids: List[Tuple[float, float]],
        asks: List[Tuple[float, float]],
        timestamp: Optional[int] = None,
        agg_level: int = 1
    ):
        """
        Update Pacifica order book state for a specific aggregation level.
        
        Pacifica sends periodic snapshots every 100ms.
        Different agg_levels provide different price granularity:
        - agg_level=1: Most precise (smallest price buckets)
        - agg_level=1000: Most aggregated (deepest reach)
        """
        async with self._lock:
            # Select the right book based on agg_level
            if agg_level == 1:
                books = self.pacifica_books_1
            elif agg_level == 2:
                books = self.pacifica_books_2
            elif agg_level == 5:
                books = self.pacifica_books_5
            elif agg_level == 10:
                books = self.pacifica_books_10
            elif agg_level == 100:
                books = self.pacifica_books_100
            elif agg_level == 1000:
                books = self.pacifica_books_1000
            else:
                books = self.pacifica_books_1  # Default to most precise
            
            if symbol not in books:
                books[symbol] = OrderBookState()
            
            book = books[symbol]
            book.set_full_book(bids, asks)
            
            if timestamp:
                book.timestamp = timestamp
    
    async def update_edgex_book(
        self,
        symbol: str,
        bids: List[Tuple[float, float]],
        asks: List[Tuple[float, float]],
        is_snapshot: bool = True,
        timestamp: Optional[int] = None
    ):
        """
        Update EdgeX order book state (supports snapshots and deltas).
        
        EdgeX uses:
        - SNAPSHOT: replace entire book with absolute sizes
        - CHANGED: update individual levels with absolute sizes
          - size = 0: deletion (remove the level)
          - size > 0: set level to this size (replace, not add)
        """
        async with self._lock:
            if symbol not in self.edgex_books:
                self.edgex_books[symbol] = OrderBookState()
            
            book = self.edgex_books[symbol]
            
            if is_snapshot:
                # Snapshot: replace entire book with absolute sizes
                book.set_full_book(bids, asks)
            else:
                # Delta: update individual levels with absolute sizes
                # size=0 means remove, otherwise set to the new size
                for price, size in bids:
                    book.update_level("bid", price, size)
                for price, size in asks:
                    book.update_level("ask", price, size)
            
            if timestamp:
                book.timestamp = timestamp
    
    async def update_paradex_book(
        self,
        symbol: str,
        bids: List[Tuple[float, float]],
        asks: List[Tuple[float, float]],
        is_snapshot: bool = True,
        price_tick: Optional[int] = None,
        timestamp: Optional[int] = None
    ):
        """
        Update Paradex order book state for a specific price tick level.
        
        Similar to Hyperliquid's nSigFigs approach:
        - price_tick determines the aggregation level
        - Smaller price_tick = more precision, less depth (~2-3% coverage)
        - Larger price_tick = less precision, more depth (~20% coverage)
        
        For deltas, size=0 means remove the level.
        """
        async with self._lock:
            # Route to the appropriate book based on price_tick
            if price_tick is None:
                # Raw data (no aggregation) - works for ALL coins
                books = self.paradex_books_raw
            elif price_tick == 10:
                books = self.paradex_books_tick_10
            elif price_tick == 50:
                books = self.paradex_books_tick_50
            elif price_tick == 100:
                books = self.paradex_books_tick_100
            else:
                # Default to raw for unknown price_ticks
                books = self.paradex_books_raw
            
            if symbol not in books:
                books[symbol] = OrderBookState()
            
            book = books[symbol]
            
            if is_snapshot:
                # Snapshot: replace entire book
                book.set_full_book(bids, asks)
            else:
                # Delta: apply updates (size=0 means delete)
                for price, size in bids:
                    book.update_level("bid", price, size)
                for price, size in asks:
                    book.update_level("ask", price, size)
            
            if timestamp:
                book.timestamp = timestamp
    
    async def update_binance_book(
        self,
        symbol: str,
        bids: List[Tuple[float, float]],
        asks: List[Tuple[float, float]],
        timestamp: Optional[int] = None
    ):
        """
        Update Binance order book state (snapshot from depth stream).
        
        Binance sends partial book depth snapshots via WebSocket stream.
        Each message is a full snapshot of top N levels.
        """
        async with self._lock:
            if symbol not in self.binance_books:
                self.binance_books[symbol] = OrderBookState()
            
            book = self.binance_books[symbol]
            book.set_full_book(bids, asks)
            
            if timestamp:
                book.timestamp = timestamp
    
    async def update_bybit_book(
        self,
        symbol: str,
        bids: List[Tuple[float, float]],
        asks: List[Tuple[float, float]],
        timestamp: Optional[int] = None
    ):
        """
        Update Bybit order book state.
        
        Bybit uses snapshot + delta updates via WebSocket.
        This method receives the processed full book from the client.
        """
        async with self._lock:
            if symbol not in self.bybit_books:
                self.bybit_books[symbol] = OrderBookState()
            
            book = self.bybit_books[symbol]
            book.set_full_book(bids, asks)
            
            if timestamp:
                book.timestamp = timestamp
    
    def _calculate_depth_data(self, book: OrderBookState) -> Optional[DepthData]:
        """Calculate depth data with cumulative $ values and % price deviation."""
        if not book.is_ready():
            return None
        
        mid_price = book.get_mid_price()
        if not mid_price or mid_price <= 0:
            return None
        
        # Calculate cumulative bids in $ (from best bid outward)
        sorted_bids = book.get_sorted_bids()
        cumulative_usd = 0.0
        bid_depth: List[DepthPoint] = []
        for level in sorted_bids:
            level_usd = level.size * mid_price
            cumulative_usd += level_usd
            price_pct = ((level.price - mid_price) / mid_price) * 100
            bid_depth.append(DepthPoint(price_pct=price_pct, cumulative_size=cumulative_usd))
        
        # Calculate cumulative asks in $ (from best ask outward)
        sorted_asks = book.get_sorted_asks()
        cumulative_usd = 0.0
        ask_depth: List[DepthPoint] = []
        for level in sorted_asks:
            level_usd = level.size * mid_price
            cumulative_usd += level_usd
            price_pct = ((level.price - mid_price) / mid_price) * 100
            ask_depth.append(DepthPoint(price_pct=price_pct, cumulative_size=cumulative_usd))
        
        return DepthData(
            bids=bid_depth,
            asks=ask_depth,
            mid_price=mid_price
        )
    
    def _merge_hl_books(self, symbol: str) -> Optional[OrderBookState]:
        """
        Merge all four HL order books WITHOUT double counting.
        
        Strategy (layered approach):
        1. Use ALL levels from precise book (nSigFigs=5) - most accurate
        2. Add medium levels (nSigFigs=4) BEYOND the precise range
        3. Add aggregated levels (nSigFigs=3) BEYOND the medium range
        4. Add deep levels (nSigFigs=2) BEYOND the aggregated range
        
        This gives us: precise near mid → medium → aggregated → deep long-tail
        """
        precise_book = self.hl_books_precise.get(symbol)
        medium_book = self.hl_books_medium.get(symbol)
        aggregated_book = self.hl_books_aggregated.get(symbol)
        deep_book = self.hl_books_deep.get(symbol)
        
        # Find the first available book
        available_books = [b for b in [precise_book, medium_book, aggregated_book, deep_book] 
                          if b and b.is_ready()]
        
        if not available_books:
            return None
        
        if len(available_books) == 1:
            return available_books[0]
        
        # Start with precise data (or first available)
        merged = OrderBookState()
        
        # Layer 1: Start with precise book
        if precise_book and precise_book.is_ready():
            merged.bids = dict(precise_book.bids)
            merged.asks = dict(precise_book.asks)
            merged.timestamp = precise_book.timestamp
            
            worst_bid = precise_book.get_worst_bid_price()
            worst_ask = precise_book.get_worst_ask_price()
        else:
            worst_bid = None
            worst_ask = None
        
        # Layer 2: Add medium book levels beyond precise range
        if medium_book and medium_book.is_ready():
            if worst_bid is not None:
                for price, size in medium_book.bids.items():
                    if price < worst_bid:
                        merged.bids[price] = size
            else:
                # No precise book, use all medium bids
                merged.bids.update(medium_book.bids)
            
            if worst_ask is not None:
                for price, size in medium_book.asks.items():
                    if price > worst_ask:
                        merged.asks[price] = size
            else:
                # No precise book, use all medium asks
                merged.asks.update(medium_book.asks)
            
            # Update boundaries for next layer
            if merged.bids:
                worst_bid = min(merged.bids.keys())
            if merged.asks:
                worst_ask = max(merged.asks.keys())
            
            if not merged.timestamp:
                merged.timestamp = medium_book.timestamp
        
        # Layer 3: Add aggregated book levels beyond medium range
        if aggregated_book and aggregated_book.is_ready():
            if worst_bid is not None:
                for price, size in aggregated_book.bids.items():
                    if price < worst_bid:
                        merged.bids[price] = size
            else:
                # No previous books, use all aggregated bids
                merged.bids.update(aggregated_book.bids)
            
            if worst_ask is not None:
                for price, size in aggregated_book.asks.items():
                    if price > worst_ask:
                        merged.asks[price] = size
            else:
                # No previous books, use all aggregated asks
                merged.asks.update(aggregated_book.asks)
            
            # Update boundaries for next layer
            if merged.bids:
                worst_bid = min(merged.bids.keys())
            if merged.asks:
                worst_ask = max(merged.asks.keys())
            
            if not merged.timestamp:
                merged.timestamp = aggregated_book.timestamp
        
        # Layer 4: Add deep book levels beyond aggregated range
        if deep_book and deep_book.is_ready():
            if worst_bid is not None:
                for price, size in deep_book.bids.items():
                    if price < worst_bid:
                        merged.bids[price] = size
            else:
                # No previous books, use all deep bids
                merged.bids.update(deep_book.bids)
            
            if worst_ask is not None:
                for price, size in deep_book.asks.items():
                    if price > worst_ask:
                        merged.asks[price] = size
            else:
                # No previous books, use all deep asks
                merged.asks.update(deep_book.asks)
            
            if not merged.timestamp:
                merged.timestamp = deep_book.timestamp
        
        return merged if merged.is_ready() else None
    
    def _merge_pacifica_books(self, symbol: str) -> Optional[OrderBookState]:
        """
        Merge all Pacifica order books from different aggregation levels WITHOUT double counting.
        
        Strategy (layered approach):
        1. Use ALL levels from agg_level=1 - most granular/accurate
        2. Add agg_level=2 levels BEYOND the agg_level=1 range
        3. Add agg_level=5 levels BEYOND the agg_level=2 range
        4. Add agg_level=10 levels BEYOND the agg_level=5 range
        5. Add agg_level=100 levels BEYOND the agg_level=10 range
        6. Add agg_level=1000 levels BEYOND the agg_level=100 range
        
        This gives us: precise near mid → progressively aggregated → deepest long-tail
        """
        book_1 = self.pacifica_books_1.get(symbol)
        book_2 = self.pacifica_books_2.get(symbol)
        book_5 = self.pacifica_books_5.get(symbol)
        book_10 = self.pacifica_books_10.get(symbol)
        book_100 = self.pacifica_books_100.get(symbol)
        book_1000 = self.pacifica_books_1000.get(symbol)
        
        # Collect all available books in order of granularity
        all_books = [book_1, book_2, book_5, book_10, book_100, book_1000]
        available_books = [b for b in all_books if b and b.is_ready()]
        
        if not available_books:
            return None
        
        if len(available_books) == 1:
            return available_books[0]
        
        # Start with most granular data
        merged = OrderBookState()
        worst_bid = None
        worst_ask = None
        
        for book in all_books:
            if not book or not book.is_ready():
                continue
            
            if worst_bid is not None:
                # Add only levels beyond current range
                for price, size in book.bids.items():
                    if price < worst_bid:
                        merged.bids[price] = size
            else:
                # First book, use all bids
                merged.bids.update(book.bids)
            
            if worst_ask is not None:
                # Add only levels beyond current range
                for price, size in book.asks.items():
                    if price > worst_ask:
                        merged.asks[price] = size
            else:
                # First book, use all asks
                merged.asks.update(book.asks)
            
            # Update boundaries for next layer
            if merged.bids:
                worst_bid = min(merged.bids.keys())
            if merged.asks:
                worst_ask = max(merged.asks.keys())
            
            if not merged.timestamp and book.timestamp:
                merged.timestamp = book.timestamp
        
        return merged if merged.is_ready() else None
    
    def _merge_paradex_books(self, symbol: str) -> Optional[OrderBookState]:
        """
        Merge Paradex order books from multiple precision levels.
        
        Strategy:
        - Raw (no aggregation): Best precision, ~0.5% coverage - PRIMARY for all coins
        - tick_10/50/100: BTC/ETH only, for wider coverage
        
        Merging order: Start with raw (most precise), overlay with aggregated
        views for wider coverage.
        """
        book_raw = self.paradex_books_raw.get(symbol)
        book_10 = self.paradex_books_tick_10.get(symbol)
        book_50 = self.paradex_books_tick_50.get(symbol)
        book_100 = self.paradex_books_tick_100.get(symbol)
        
        # Collect all available books (order: raw first, then aggregated)
        available_books = []
        if book_raw and book_raw.is_ready():
            available_books.append(book_raw)
        if book_10 and book_10.is_ready():
            available_books.append(book_10)
        if book_50 and book_50.is_ready():
            available_books.append(book_50)
        if book_100 and book_100.is_ready():
            available_books.append(book_100)
        
        if not available_books:
            return None
        
        # Start with the most precise book (tick_10)
        merged = OrderBookState()
        
        # Merge bids: start from smallest tick, add deeper levels from larger ticks
        all_bids: Dict[float, float] = {}
        for book in available_books:
            for price, size in book.bids.items():
                if price not in all_bids or size > all_bids[price]:
                    all_bids[price] = size
        
        # Merge asks: same strategy
        all_asks: Dict[float, float] = {}
        for book in available_books:
            for price, size in book.asks.items():
                if price not in all_asks or size > all_asks[price]:
                    all_asks[price] = size
        
        # Set the merged book
        merged.bids = all_bids
        merged.asks = all_asks
        
        return merged if merged.is_ready() else None
    
    def get_depth_for_symbol(self, symbol: str) -> Tuple[
        Optional[DepthData],  # lighter_depth
        Optional[DepthData],  # hl_depth_precise (for spread calc)
        Optional[DepthData],  # hl_depth_merged (for chart - all merged)
        Optional[DepthData],  # extended_depth
        Optional[DepthData],  # pacifica_depth
        Optional[DepthData],  # edgex_depth
        Optional[DepthData],  # paradex_depth
        Optional[DepthData],  # binance_depth
        Optional[DepthData],  # bybit_depth
        bool,  # lighter_ready
        bool,  # hl_ready
        bool,  # extended_ready
        bool,  # pacifica_ready
        bool,  # edgex_ready
        bool,  # paradex_ready
        bool,  # binance_ready
        bool   # bybit_ready
    ]:
        """
        Get depth data for all exchanges for a symbol.
        
        Returns:
        - lighter_depth: Lighter order book depth
        - hl_depth_precise: Precise HL depth (nSigFigs=5) for spread calculation
        - hl_depth_merged: Merged HL depth (5 + 4 + 3 + 2) for chart
        - extended_depth: Extended order book depth
        - pacifica_depth: Pacifica order book depth
        - edgex_depth: EdgeX order book depth
        - paradex_depth: Paradex order book depth
        - binance_depth: Binance Futures order book depth
        - bybit_depth: Bybit Linear Perpetuals order book depth
        - lighter_ready: Whether Lighter data is available
        - hl_ready: Whether HL data is available
        - extended_ready: Whether Extended data is available
        - pacifica_ready: Whether Pacifica data is available
        - edgex_ready: Whether EdgeX data is available
        - paradex_ready: Whether Paradex data is available
        - binance_ready: Whether Binance data is available
        - bybit_ready: Whether Bybit data is available
        """
        lighter_book = self.lighter_books.get(symbol)
        hl_book_precise = self.hl_books_precise.get(symbol)
        extended_book = self.extended_books.get(symbol)
        edgex_book = self.edgex_books.get(symbol)
        binance_book = self.binance_books.get(symbol)
        bybit_book = self.bybit_books.get(symbol)
        
        lighter_depth = self._calculate_depth_data(lighter_book) if lighter_book else None
        
        # For spread calculation, use only precise book
        hl_depth_precise = self._calculate_depth_data(hl_book_precise) if hl_book_precise else None
        
        # For chart visualization, use merged book (5 + 4 + 3 + 2)
        merged_hl_book = self._merge_hl_books(symbol)
        hl_depth_merged = self._calculate_depth_data(merged_hl_book) if merged_hl_book else None
        
        # Extended depth
        extended_depth = self._calculate_depth_data(extended_book) if extended_book else None
        
        # Pacifica depth - use merged book from all aggregation levels
        merged_pacifica_book = self._merge_pacifica_books(symbol)
        pacifica_depth = self._calculate_depth_data(merged_pacifica_book) if merged_pacifica_book else None
        
        # EdgeX depth
        edgex_depth = self._calculate_depth_data(edgex_book) if edgex_book else None
        
        # Paradex depth - use merged book from all price tick levels
        merged_paradex_book = self._merge_paradex_books(symbol)
        paradex_depth = self._calculate_depth_data(merged_paradex_book) if merged_paradex_book else None
        
        # Binance depth
        binance_depth = self._calculate_depth_data(binance_book) if binance_book else None
        
        # Bybit depth
        bybit_depth = self._calculate_depth_data(bybit_book) if bybit_book else None
        
        lighter_ready = lighter_book.is_ready() if lighter_book else False
        extended_ready = extended_book.is_ready() if extended_book else False
        edgex_ready = edgex_book.is_ready() if edgex_book else False
        binance_ready = binance_book.is_ready() if binance_book else False
        bybit_ready = bybit_book.is_ready() if bybit_book else False
        
        # Pacifica is ready if any of the agg_level books is ready
        pacifica_ready = any([
            self.pacifica_books_1.get(symbol, OrderBookState()).is_ready(),
            self.pacifica_books_2.get(symbol, OrderBookState()).is_ready(),
            self.pacifica_books_5.get(symbol, OrderBookState()).is_ready(),
            self.pacifica_books_10.get(symbol, OrderBookState()).is_ready(),
            self.pacifica_books_100.get(symbol, OrderBookState()).is_ready(),
            self.pacifica_books_1000.get(symbol, OrderBookState()).is_ready()
        ])
        
        # HL is ready if any of the four books is ready
        hl_ready = any([
            self.hl_books_precise.get(symbol, OrderBookState()).is_ready(),
            self.hl_books_medium.get(symbol, OrderBookState()).is_ready(),
            self.hl_books_aggregated.get(symbol, OrderBookState()).is_ready(),
            self.hl_books_deep.get(symbol, OrderBookState()).is_ready()
        ])
        
        # Paradex is ready if any of the price tick books is ready
        paradex_ready = any([
            self.paradex_books_raw.get(symbol, OrderBookState()).is_ready(),
            self.paradex_books_tick_10.get(symbol, OrderBookState()).is_ready(),
            self.paradex_books_tick_50.get(symbol, OrderBookState()).is_ready(),
            self.paradex_books_tick_100.get(symbol, OrderBookState()).is_ready()
        ])
        
        return lighter_depth, hl_depth_precise, hl_depth_merged, extended_depth, pacifica_depth, edgex_depth, paradex_depth, binance_depth, bybit_depth, lighter_ready, hl_ready, extended_ready, pacifica_ready, edgex_ready, paradex_ready, binance_ready, bybit_ready


# Global singleton instance
order_book_manager = OrderBookManager()
