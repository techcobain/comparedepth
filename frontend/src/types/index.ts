export interface DepthPoint {
  price_pct: number;
  cumulative_size: number;
}

export interface DepthData {
  bids: DepthPoint[];
  asks: DepthPoint[];
  mid_price: number;
}

export interface ExchangeDepthResponse {
  symbol: string;
  lighter: DepthData | null;
  hyperliquid: DepthData | null;  // Merged (nSigFigs 5+4+3+2) for depth chart
  hyperliquid_precise: DepthData | null;  // Precise (nSigFigs=5) for spread calc
  extended: DepthData | null;  // Extended full order book
  pacifica: DepthData | null;  // Pacifica order book
  edgex: DepthData | null;  // EdgeX order book
  paradex: DepthData | null;  // Paradex order book
  binance: DepthData | null;  // Binance Futures order book
  bybit: DepthData | null;  // Bybit Linear Perpetuals order book
  lighter_ready: boolean;
  hyperliquid_ready: boolean;
  extended_ready: boolean;
  pacifica_ready: boolean;
  edgex_ready: boolean;
  paradex_ready: boolean;
  binance_ready: boolean;
  bybit_ready: boolean;
}

export interface MarketInfo {
  symbol: string;
  lighter_market_id: number;
  hl_coin: string;
  extended_market: string | null;
  pacifica_symbol: string | null;
  edgex_symbol: string | null;
  paradex_symbol: string | null;
  binance_symbol: string | null;
  bybit_symbol: string | null;
}

export interface MarketsResponse {
  markets: MarketInfo[];
}

export interface HealthResponse {
  status: string;
  lighter_connected: boolean;
  hyperliquid_connected: boolean;
  extended_connected: boolean;
  pacifica_connected: boolean;
  edgex_connected: boolean;
  paradex_connected: boolean;
  binance_connected: boolean;
  bybit_connected: boolean;
  active_markets: number;
}

// Chart data point for Recharts
export interface ChartDataPoint {
  pricePct: number;
  lighterBid?: number;
  lighterAsk?: number;
  hyperliquidBid?: number;
  hyperliquidAsk?: number;
  extendedBid?: number;
  extendedAsk?: number;
  pacificaBid?: number;
  pacificaAsk?: number;
  edgexBid?: number;
  edgexAsk?: number;
  paradexBid?: number;
  paradexAsk?: number;
  binanceBid?: number;
  binanceAsk?: number;
  bybitBid?: number;
  bybitAsk?: number;
}

