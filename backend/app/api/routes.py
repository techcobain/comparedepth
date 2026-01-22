from fastapi import APIRouter, HTTPException
from ..models.schemas import (
    ExchangeDepthResponse,
    MarketsResponse,
    HealthResponse,
)
from ..services.order_book import order_book_manager
from ..services.hyperliquid import get_hyperliquid_client
from ..services.extended import get_extended_client
from ..services.pacifica import get_pacifica_client
from ..services.edgex import get_edgex_client
from ..services.paradex import get_paradex_client
from ..services.binance import get_binance_client
from ..services.bybit import get_bybit_client

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint for Railway."""
    return HealthResponse(
        status="ok",
        lighter_connected=order_book_manager.lighter_connected,
        hyperliquid_connected=order_book_manager.hyperliquid_connected,
        extended_connected=order_book_manager.extended_connected,
        pacifica_connected=order_book_manager.pacifica_connected,
        edgex_connected=order_book_manager.edgex_connected,
        paradex_connected=order_book_manager.paradex_connected,
        binance_connected=order_book_manager.binance_connected,
        bybit_connected=order_book_manager.bybit_connected,
        active_markets=len(order_book_manager.markets)
    )


@router.get("/markets", response_model=MarketsResponse)
async def get_markets():
    """Get list of markets available on all exchanges."""
    markets = order_book_manager.get_all_markets()
    return MarketsResponse(markets=markets)


@router.get("/depth/{symbol}", response_model=ExchangeDepthResponse)
async def get_depth(symbol: str):
    """Get order book depth data for a symbol from all exchanges.
    
    Returns:
    - lighter: Lighter depth data
    - hyperliquid: Merged HL depth (precise + long tail) for depth chart
    - hyperliquid_precise: Precise HL depth (nSigFigs=5) for spread calculation
    - extended: Extended full order book depth
    - pacifica: Pacifica order book depth
    - edgex: EdgeX order book depth
    - paradex: Paradex order book depth
    - binance: Binance Futures order book depth
    - bybit: Bybit Linear Perpetuals order book depth
    """
    # Check if market exists
    market_info = order_book_manager.get_market_info(symbol)
    if not market_info:
        raise HTTPException(
            status_code=404, 
            detail=f"Market '{symbol}' not found or not available on exchanges"
        )
    
    # Request Hyperliquid subscription for this coin (if not already subscribed)
    hl_client = get_hyperliquid_client()
    if hl_client:
        await hl_client.request_subscription(market_info.hl_coin)
    
    # Request Extended subscription for this market (if available)
    extended_client = get_extended_client()
    if extended_client and market_info.extended_market:
        await extended_client.request_subscription(market_info.extended_market)
    
    # Request Pacifica subscription for this symbol (if available)
    pacifica_client = get_pacifica_client()
    if pacifica_client and market_info.pacifica_symbol:
        await pacifica_client.request_subscription(market_info.pacifica_symbol)
    
    # Request Paradex subscription for this symbol (if available)
    paradex_client = get_paradex_client()
    if paradex_client and market_info.paradex_symbol:
        await paradex_client.request_subscription(market_info.paradex_symbol)
    
    # Request Binance subscription for this symbol (if available)
    binance_client = get_binance_client()
    if binance_client and market_info.binance_symbol:
        await binance_client.request_subscription(market_info.binance_symbol)
    
    # Request Bybit subscription for this symbol (if available)
    bybit_client = get_bybit_client()
    if bybit_client and market_info.bybit_symbol:
        await bybit_client.request_subscription(market_info.bybit_symbol)
    
    # EdgeX subscriptions are handled automatically by the client based on registered markets
    # No explicit request needed here
    
    (lighter_depth, hl_depth_precise, hl_depth_merged, extended_depth, pacifica_depth, edgex_depth, paradex_depth, binance_depth, bybit_depth,
     lighter_ready, hl_ready, extended_ready, pacifica_ready, edgex_ready, paradex_ready, binance_ready, bybit_ready) = order_book_manager.get_depth_for_symbol(symbol)
    
    return ExchangeDepthResponse(
        symbol=symbol,
        lighter=lighter_depth,
        hyperliquid=hl_depth_merged,  # Merged (precise + long tail) for depth chart
        hyperliquid_precise=hl_depth_precise,  # Precise only for spread calc
        extended=extended_depth,
        pacifica=pacifica_depth,
        edgex=edgex_depth,
        paradex=paradex_depth,
        binance=binance_depth,
        bybit=bybit_depth,
        lighter_ready=lighter_ready,
        hyperliquid_ready=hl_ready,
        extended_ready=extended_ready,
        pacifica_ready=pacifica_ready,
        edgex_ready=edgex_ready,
        paradex_ready=paradex_ready,
        binance_ready=binance_ready,
        bybit_ready=bybit_ready
    )
