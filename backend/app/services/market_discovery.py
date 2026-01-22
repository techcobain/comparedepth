import asyncio
from typing import Dict, List, Set, Optional
import httpx

from ..config import settings
from .order_book import OrderBookManager


# Minimum daily volume in USD to show a market
MIN_DAILY_VOLUME_USD = 1_000_000

# Symbols available on Hyperliquid (we'll validate against this)
HYPERLIQUID_SYMBOLS = {
    "ETH", "BTC", "SOL", "ARB", "AVAX", "DOGE", "LINK",
    "OP", "APT", "SUI", "PEPE", "WIF", "INJ", "TIA", "SEI",
    "JTO", "PYTH", "JUP", "NEAR", "ATOM", "LTC", "XRP", "ADA",
    "WLD", "TAO", "POL", "AAVE", "ENA", "MKR", "RENDER", "FTM",
    "PENDLE", "STX", "IMX", "FIL", "ORDI", "BONK", "ONDO", "RUNE"
}

# Mapping from our symbols to Extended market names
# Extended uses format like "BTC-USD", "ETH-USD"
def get_extended_market(symbol: str) -> Optional[str]:
    """Convert our symbol to Extended market format."""
    # Extended markets are typically SYMBOL-USD
    return f"{symbol}-USD"


# Mapping from our symbols to Pacifica symbols
# Pacifica uses simple symbols like "SOL", "BTC"
def get_pacifica_symbol(symbol: str) -> Optional[str]:
    """Convert our symbol to Pacifica symbol format."""
    # Pacifica uses simple uppercase symbols
    return symbol.upper()


# Mapping from our symbols to EdgeX symbols
# EdgeX uses simple symbols like "BTC", "ETH"
def get_edgex_symbol(symbol: str) -> Optional[str]:
    """Convert our symbol to EdgeX symbol format."""
    # EdgeX uses simple uppercase symbols
    return symbol.upper()


# Mapping from our symbols to Paradex symbols
# Paradex uses format like "BTC-USD-PERP", "ETH-USD-PERP"
# Special cases: Paradex uses 'k' prefix for meme coins (kPEPE, kBONK, etc.)
PARADEX_SYMBOL_MAP = {
    "1000PEPE": "kPEPE",
    "1000BONK": "kBONK", 
    "1000FLOKI": "kFLOKI",
    "1000SHIB": "kSHIB",
    "PEPE": "kPEPE",  # Paradex uses kPEPE for all PEPE
    "BONK": "kBONK",
    "FLOKI": "kFLOKI",
    "SHIB": "kSHIB",
}

def get_paradex_symbol(symbol: str) -> Optional[str]:
    """Convert our symbol to Paradex symbol format."""
    # Check for special mappings first
    if symbol in PARADEX_SYMBOL_MAP:
        return f"{PARADEX_SYMBOL_MAP[symbol]}-USD-PERP"
    # Standard format: SYMBOL-USD-PERP
    return f"{symbol}-USD-PERP"


# Mapping from our symbols to Binance Futures symbols
# Binance uses lowercase symbols with USDT suffix (btcusdt, ethusdt)
# We store the base symbol and the client adds the suffix
def get_binance_symbol(symbol: str) -> Optional[str]:
    """Convert our symbol to Binance symbol format (base only, client adds usdt)."""
    # Binance uses simple uppercase symbols, client converts to lowercase+usdt
    return symbol.upper()


# Mapping from our symbols to Bybit Linear Perpetuals symbols
# Bybit uses uppercase symbols with USDT suffix (BTCUSDT, ETHUSDT)
# We store the base symbol and the client adds the suffix
def get_bybit_symbol(symbol: str) -> Optional[str]:
    """Convert our symbol to Bybit symbol format (base only, client adds USDT)."""
    # Bybit uses simple uppercase symbols, client converts to SYMBOL+USDT
    return symbol.upper()


class MarketDiscovery:
    """Discovers and validates markets available on Lighter, Hyperliquid, Extended, Pacifica, EdgeX, Paradex, Binance, and Bybit."""
    
    def __init__(self, order_book_manager: OrderBookManager):
        self.manager = order_book_manager
        self.lighter_markets: Dict[str, dict] = {}  # symbol -> market details
        self.extended_markets: Set[str] = set()  # set of available Extended market names
        self.pacifica_symbols: Set[str] = set()  # set of available Pacifica symbols
        self.edgex_symbols: Set[str] = set()  # set of available EdgeX symbols
        self.paradex_symbols: Set[str] = set()  # set of available Paradex symbols
        self.binance_symbols: Set[str] = set()  # set of available Binance symbols
        self.bybit_symbols: Set[str] = set()  # set of available Bybit symbols
    
    async def fetch_lighter_market_details(self) -> Dict[str, dict]:
        """
        Fetch detailed market info from Lighter's orderBookDetails endpoint.
        Returns: symbol -> market details mapping
        """
        url = f"{settings.lighter_api_url}/orderBookDetails"
        
        async with httpx.AsyncClient() as client:
            try:
                print(f"[MarketDiscovery] Fetching from {url}")
                response = await client.get(url, timeout=30.0)
                response.raise_for_status()
                data = response.json()
                
                markets = {}
                
                # Parse perpetual markets
                if "order_book_details" in data:
                    for book in data["order_book_details"]:
                        symbol = book.get("symbol", "").upper()
                        market_id = int(book.get("market_id", -1))
                        daily_volume = float(book.get("daily_quote_token_volume", 0))
                        market_type = book.get("market_type", "")
                        status = book.get("status", "")
                        
                        if symbol and market_id >= 0 and status == "active" and market_type == "perp":
                            markets[symbol] = {
                                "market_id": market_id,
                                "daily_volume": daily_volume,
                                "symbol": symbol
                            }
                
                print(f"[MarketDiscovery] Found {len(markets)} Lighter perpetual markets")
                return markets
                
            except Exception as e:
                print(f"[MarketDiscovery] Error fetching Lighter market details: {e}")
                return {}
    
    async def fetch_extended_markets(self) -> Set[str]:
        """
        Fetch available markets from Extended API.
        Extended uses market names like "BTC-USD", "ETH-USD".
        
        For now, we assume common crypto markets are available.
        In production, this would query Extended's API for available markets.
        """
        # Common Extended markets - these should be available
        # Extended typically supports major crypto pairs
        common_extended_markets = {
            "BTC-USD", "ETH-USD", "SOL-USD", "ARB-USD", "AVAX-USD",
            "DOGE-USD", "LINK-USD", "OP-USD", "APT-USD", "SUI-USD",
            "PEPE-USD", "WIF-USD", "INJ-USD", "TIA-USD", "SEI-USD",
            "NEAR-USD", "ATOM-USD", "LTC-USD", "XRP-USD", "ADA-USD",
            "AAVE-USD", "ENA-USD", "MKR-USD", "FTM-USD", "FIL-USD"
        }
        
        print(f"[MarketDiscovery] Extended markets configured: {len(common_extended_markets)}")
        return common_extended_markets
    
    async def fetch_pacifica_symbols(self) -> Set[str]:
        """
        Fetch available symbols from Pacifica.
        Pacifica uses simple symbols like "SOL", "BTC".
        
        For now, we assume common crypto symbols are available.
        In production, this would query Pacifica's API for available symbols.
        """
        # Common Pacifica symbols - these should be available
        common_pacifica_symbols = {
            "BTC", "ETH", "SOL", "ARB", "AVAX",
            "DOGE", "LINK", "OP", "APT", "SUI",
            "PEPE", "WIF", "INJ", "TIA", "SEI",
            "NEAR", "ATOM", "LTC", "XRP", "ADA",
            "AAVE", "ENA", "MKR", "FTM", "FIL"
        }
        
        print(f"[MarketDiscovery] Pacifica symbols configured: {len(common_pacifica_symbols)}")
        return common_pacifica_symbols
    
    async def fetch_edgex_symbols(self) -> Set[str]:
        """
        Fetch available symbols from EdgeX via their metadata API.
        EdgeX uses contract IDs internally, but we map them to symbols.
        
        For now, we use common symbols. The EdgeX client will fetch
        actual contract IDs when it connects.
        """
        # Common EdgeX symbols based on their contractList
        # These are extracted from the metadata API response
        common_edgex_symbols = {
            "BTC", "ETH", "SOL", "ARB", "AVAX",
            "DOGE", "LINK", "OP", "APT", "SUI",
            "PEPE", "WIF", "INJ", "TIA", "SEI",
            "NEAR", "ATOM", "LTC", "XRP", "ADA",
            "AAVE", "TRX", "TON", "LDO", "MATIC"
        }
        
        print(f"[MarketDiscovery] EdgeX symbols configured: {len(common_edgex_symbols)}")
        return common_edgex_symbols
    
    async def fetch_paradex_symbols(self) -> Set[str]:
        """
        Fetch available perpetual symbols from Paradex API.
        Paradex uses format like "BTC-USD-PERP", "ETH-USD-PERP".
        """
        url = f"{settings.paradex_api_url}/markets"
        
        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(url, timeout=10)
                response.raise_for_status()
                data = response.json()
                
                # Filter for perpetual markets only
                markets = data.get("results", [])
                perp_symbols = set()
                
                for market in markets:
                    if market.get("asset_kind") == "PERP":
                        perp_symbols.add(market.get("symbol"))
                
                print(f"[MarketDiscovery] Paradex perpetuals fetched: {len(perp_symbols)}")
                return perp_symbols
                
            except Exception as e:
                print(f"[MarketDiscovery] WARNING: Could not fetch Paradex markets: {e}")
                # Fallback to common symbols
                fallback = {
                    "BTC-USD-PERP", "ETH-USD-PERP", "SOL-USD-PERP", "AVAX-USD-PERP",
                    "DOGE-USD-PERP", "LINK-USD-PERP", "SUI-USD-PERP", "NEAR-USD-PERP",
                    "LTC-USD-PERP", "XRP-USD-PERP", "ENA-USD-PERP"
                }
                print(f"[MarketDiscovery] Using fallback Paradex symbols: {len(fallback)}")
                return fallback
    
    async def fetch_binance_symbols(self) -> Set[str]:
        """
        Fetch available USDS-Margined Futures symbols from Binance.
        Binance uses symbols like BTCUSDT, ETHUSDT for futures.
        We store the base symbol (BTC, ETH) for internal use.
        """
        url = "https://fapi.binance.com/fapi/v1/exchangeInfo"
        
        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(url, timeout=10)
                response.raise_for_status()
                data = response.json()
                
                symbols = set()
                for symbol_info in data.get("symbols", []):
                    # Filter for USDT-margined perpetuals only
                    if (symbol_info.get("contractType") == "PERPETUAL" and 
                        symbol_info.get("quoteAsset") == "USDT" and
                        symbol_info.get("status") == "TRADING"):
                        base_asset = symbol_info.get("baseAsset", "")
                        if base_asset:
                            symbols.add(base_asset)
                
                print(f"[MarketDiscovery] Binance Futures symbols fetched: {len(symbols)}")
                return symbols
                
            except Exception as e:
                print(f"[MarketDiscovery] WARNING: Could not fetch Binance markets: {e}")
                # Fallback to common symbols
                fallback = {
                    "BTC", "ETH", "SOL", "ARB", "AVAX",
                    "DOGE", "LINK", "OP", "APT", "SUI",
                    "PEPE", "WIF", "INJ", "TIA", "SEI",
                    "NEAR", "ATOM", "LTC", "XRP", "ADA"
                }
                print(f"[MarketDiscovery] Using fallback Binance symbols: {len(fallback)}")
                return fallback
    
    async def fetch_bybit_symbols(self) -> Set[str]:
        """
        Fetch available Linear Perpetuals symbols from Bybit.
        Bybit uses symbols like BTCUSDT, ETHUSDT for linear perpetuals.
        We store the base symbol (BTC, ETH) for internal use.
        """
        url = f"{settings.bybit_api_url}/v5/market/instruments-info?category=linear"
        
        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(url, timeout=10)
                response.raise_for_status()
                data = response.json()
                
                symbols = set()
                result = data.get("result", {})
                for instrument in result.get("list", []):
                    # Filter for USDT-margined linear perpetuals
                    if (instrument.get("quoteCoin") == "USDT" and
                        instrument.get("status") == "Trading" and
                        instrument.get("contractType") == "LinearPerpetual"):
                        base_coin = instrument.get("baseCoin", "")
                        if base_coin:
                            symbols.add(base_coin)
                
                print(f"[MarketDiscovery] Bybit Linear Perpetuals fetched: {len(symbols)}")
                return symbols
                
            except Exception as e:
                print(f"[MarketDiscovery] WARNING: Could not fetch Bybit markets: {e}")
                # Fallback to common symbols
                fallback = {
                    "BTC", "ETH", "SOL", "ARB", "AVAX",
                    "DOGE", "LINK", "OP", "APT", "SUI",
                    "PEPE", "WIF", "INJ", "TIA", "SEI",
                    "NEAR", "ATOM", "LTC", "XRP", "ADA"
                }
                print(f"[MarketDiscovery] Using fallback Bybit symbols: {len(fallback)}")
                return fallback
    
    async def discover_markets(self) -> List[tuple]:
        """
        Discover markets available on all exchanges with sufficient volume.
        Criteria:
        - Available on Lighter and Hyperliquid (required)
        - Extended, Pacifica, EdgeX, Paradex, Binance, and Bybit are optional but included if available
        - Daily volume on Lighter > $1M
        
        Returns: List of (symbol, lighter_market_id, hl_coin, extended_market, pacifica_symbol, edgex_symbol, paradex_symbol, binance_symbol, bybit_symbol) tuples
        """
        print("[MarketDiscovery] Starting market discovery...")
        
        # Fetch market info from all exchanges
        self.lighter_markets = await self.fetch_lighter_market_details()
        self.extended_markets = await self.fetch_extended_markets()
        self.pacifica_symbols = await self.fetch_pacifica_symbols()
        self.edgex_symbols = await self.fetch_edgex_symbols()
        self.paradex_symbols = await self.fetch_paradex_symbols()
        self.binance_symbols = await self.fetch_binance_symbols()
        self.bybit_symbols = await self.fetch_bybit_symbols()
        
        if not self.lighter_markets:
            print("[MarketDiscovery] WARNING: Could not fetch Lighter markets, using fallback")
            # Fallback to known symbols without volume filtering
            return [(s, i, s, get_extended_market(s), get_pacifica_symbol(s), get_edgex_symbol(s), get_paradex_symbol(s), get_binance_symbol(s), get_bybit_symbol(s)) 
                    for i, s in enumerate(list(HYPERLIQUID_SYMBOLS)[:20])]
        
        valid_markets = []
        
        # Filter markets that:
        # 1. Exist on Lighter and Hyperliquid (required)
        # 2. Have daily volume > $1M on Lighter
        # 3. Extended, Pacifica, EdgeX, Paradex, Binance, and Bybit markets are optional
        for symbol, details in self.lighter_markets.items():
            # Check if symbol exists on Hyperliquid
            if symbol not in HYPERLIQUID_SYMBOLS:
                print(f"[MarketDiscovery] - {symbol}: Not on Hyperliquid, skipping")
                continue
            
            # Check volume
            daily_volume = details["daily_volume"]
            if daily_volume < MIN_DAILY_VOLUME_USD:
                print(f"[MarketDiscovery] - {symbol}: Low volume (${daily_volume:,.0f}/day), skipping")
                continue
            
            market_id = details["market_id"]
            
            # Check if Extended market is available
            extended_market = get_extended_market(symbol)
            if extended_market not in self.extended_markets:
                extended_market = None
            
            # Check if Pacifica symbol is available
            pacifica_symbol = get_pacifica_symbol(symbol)
            if pacifica_symbol not in self.pacifica_symbols:
                pacifica_symbol = None
            
            # Check if EdgeX symbol is available
            edgex_symbol = get_edgex_symbol(symbol)
            if edgex_symbol not in self.edgex_symbols:
                edgex_symbol = None
            
            # Check if Paradex symbol is available
            paradex_symbol = get_paradex_symbol(symbol)
            if paradex_symbol not in self.paradex_symbols:
                paradex_symbol = None
            
            # Check if Binance symbol is available
            binance_symbol = get_binance_symbol(symbol)
            if binance_symbol not in self.binance_symbols:
                binance_symbol = None
            
            # Check if Bybit symbol is available
            bybit_symbol = get_bybit_symbol(symbol)
            if bybit_symbol not in self.bybit_symbols:
                bybit_symbol = None
            
            valid_markets.append((symbol, market_id, symbol, extended_market, pacifica_symbol, edgex_symbol, paradex_symbol, binance_symbol, bybit_symbol))
            extended_status = f", Extended: {extended_market}" if extended_market else ""
            pacifica_status = f", Pacifica: {pacifica_symbol}" if pacifica_symbol else ""
            edgex_status = f", EdgeX: {edgex_symbol}" if edgex_symbol else ""
            paradex_status = f", Paradex: {paradex_symbol}" if paradex_symbol else ""
            binance_status = f", Binance: {binance_symbol}" if binance_symbol else ""
            bybit_status = f", Bybit: {bybit_symbol}" if bybit_symbol else ""
            print(f"[MarketDiscovery] + {symbol}: Market ID {market_id}, Volume ${daily_volume:,.0f}/day{extended_status}{pacifica_status}{edgex_status}{paradex_status}{binance_status}{bybit_status}")
        
        # Sort by volume (highest first)
        valid_markets.sort(
            key=lambda x: self.lighter_markets[x[0]]["daily_volume"], 
            reverse=True
        )
        
        print(f"[MarketDiscovery] Registered {len(valid_markets)} markets meeting criteria")
        return valid_markets
    
    async def register_discovered_markets(self):
        """Discover markets and register them with the order book manager."""
        markets = await self.discover_markets()
        
        for symbol, lighter_market_id, hl_coin, extended_market, pacifica_symbol, edgex_symbol, paradex_symbol, binance_symbol, bybit_symbol in markets:
            await self.manager.register_market(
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
        
        return len(markets)
