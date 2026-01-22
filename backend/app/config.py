from pydantic_settings import BaseSettings
from typing import List
import json


class Settings(BaseSettings):
    # Hyperliquid (native WebSocket)
    # Docs: https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/websocket/subscriptions
    hl_ws_url: str = "wss://api.hyperliquid.xyz/ws"
    hl_n_sig_figs_precise: int = 5     # Most precise - for spread calculation
    hl_n_sig_figs_medium: int = 4      # Medium precision - extends depth
    hl_n_sig_figs_aggregated: int = 3  # Aggregated - long tail depth
    hl_n_sig_figs_deep: int = 2        # Deep aggregation - maximum depth reach

    # Lighter
    lighter_api_url: str = "https://mainnet.zklighter.elliot.ai/api/v1"
    lighter_ws_url: str = "wss://mainnet.zklighter.elliot.ai/stream"

    # Extended
    # Docs: wss://api.starknet.extended.exchange
    # Endpoint: /stream.extended.exchange/v1/orderbooks/{market}
    extended_ws_url: str = "wss://api.starknet.extended.exchange"

    # Pacifica
    # Docs: wss://ws.pacifica.fi/ws
    # Connection closes after 60s inactivity or 24h lifetime
    # Book updates every 100ms (snapshots)
    pacifica_ws_url: str = "wss://ws.pacifica.fi/ws"

    # EdgeX
    # Docs: https://edgex-1.gitbook.io/edgeX-documentation/api/websocket-api
    # Requires fetching contract IDs from metadata API first
    # Messages are snapshots or deltas based on depthType
    edgex_ws_url: str = "wss://quote.edgex.exchange/api/v1/public/ws"
    edgex_api_url: str = "https://pro.edgex.exchange/api/v1/public"
    edgex_depth_levels: int = 200

    # Paradex
    # Docs: https://docs.paradex.trade/ws/web-socket-channels/order-book-market-symbol-feed-type-15-refresh-rate-price-tick
    # JSON-RPC 2.0 format, uses snapshot/deltas feed types
    # Market symbols are like "BTC-PERP", "ETH-PERP"
    # update_type: "s" = snapshot, "d" = delta
    # Deltas have inserts/updates/deletes arrays with side ("BUY"/"SELL")
    paradex_ws_url: str = "wss://ws.api.prod.paradex.trade/v1"
    paradex_api_url: str = "https://api.prod.paradex.trade/v1"

    # Binance USDS-Margined Futures
    # Docs: https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-market-streams
    # Using Diff. Depth Stream + REST snapshot for full depth
    # Stream format: <symbol>@depth@<speed> (e.g., btcusdt@depth@100ms)
    # Snapshot: GET /fapi/v1/depth?symbol=BTCUSDT&limit=1000
    # Symbols are lowercase with USDT suffix (btcusdt, ethusdt)
    # Connection valid for 24h, server pings every 3 min
    binance_ws_url: str = "wss://fstream.binance.com"
    binance_api_url: str = "https://fapi.binance.com"
    binance_depth_levels: int = 1000  # REST API limit: 5, 10, 20, 50, 100, 500, 1000

    # Bybit Linear Perpetuals
    # Docs: https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook
    # Topic: orderbook.{depth}.{symbol} (e.g., orderbook.1000.BTCUSDT)
    # Depths: 1 (10ms), 50 (20ms), 200 (100ms), 1000 (200ms)
    # Uses snapshot + delta updates
    # Symbols are uppercase with USDT suffix (BTCUSDT, ETHUSDT)
    bybit_ws_url: str = "wss://stream.bybit.com/v5/public/linear"
    bybit_api_url: str = "https://api.bybit.com"
    bybit_depth_levels: int = 1000  # Valid: 1, 50, 200, 1000 (use 1000 for max depth coverage)

    # App
    poll_interval_ms: int = 500
    cors_origins: str = '["http://localhost:5173","http://localhost:3000","https://*.railway.app","https://*.up.railway.app"]'

    @property
    def cors_origins_list(self) -> List[str]:
        return json.loads(self.cors_origins)

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
