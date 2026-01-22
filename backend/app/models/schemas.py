from pydantic import BaseModel
from typing import List, Optional
from enum import Enum


class PriceLevel(BaseModel):
    price: float
    size: float


class OrderBookSide(BaseModel):
    levels: List[PriceLevel]


class ExchangeOrderBook(BaseModel):
    bids: List[PriceLevel]
    asks: List[PriceLevel]
    mid_price: Optional[float] = None
    timestamp: Optional[int] = None


class DepthPoint(BaseModel):
    price_pct: float  # % deviation from mid price
    cumulative_size: float


class DepthData(BaseModel):
    bids: List[DepthPoint]
    asks: List[DepthPoint]
    mid_price: float


class ExchangeDepthResponse(BaseModel):
    lighter: Optional[DepthData] = None
    hyperliquid: Optional[DepthData] = None  # Merged (nSigFigs 5+4+3+2) for depth chart
    hyperliquid_precise: Optional[DepthData] = None  # Precise (nSigFigs=5) for spread calc
    extended: Optional[DepthData] = None  # Extended full order book
    pacifica: Optional[DepthData] = None  # Pacifica order book
    edgex: Optional[DepthData] = None  # EdgeX order book
    paradex: Optional[DepthData] = None  # Paradex order book
    binance: Optional[DepthData] = None  # Binance Futures order book
    bybit: Optional[DepthData] = None  # Bybit Linear Perpetuals order book
    symbol: str
    lighter_ready: bool = False
    hyperliquid_ready: bool = False
    extended_ready: bool = False
    pacifica_ready: bool = False
    edgex_ready: bool = False
    paradex_ready: bool = False
    binance_ready: bool = False
    bybit_ready: bool = False


class MarketInfo(BaseModel):
    symbol: str
    lighter_market_id: int
    hl_coin: str
    extended_market: Optional[str] = None  # e.g., "BTC-USD"
    pacifica_symbol: Optional[str] = None  # e.g., "SOL", "BTC"
    edgex_symbol: Optional[str] = None  # e.g., "BTC", "ETH"
    paradex_symbol: Optional[str] = None  # e.g., "BTC-PERP", "ETH-PERP"
    binance_symbol: Optional[str] = None  # e.g., "BTC", "ETH" (becomes btcusdt)
    bybit_symbol: Optional[str] = None  # e.g., "BTC", "ETH" (becomes BTCUSDT)


class MarketsResponse(BaseModel):
    markets: List[MarketInfo]


class HealthResponse(BaseModel):
    status: str
    lighter_connected: bool
    hyperliquid_connected: bool
    extended_connected: bool
    pacifica_connected: bool
    edgex_connected: bool
    paradex_connected: bool
    binance_connected: bool
    bybit_connected: bool
    active_markets: int
