# Order Book Depth Dashboard - Data Architecture

This document explains how the order book depth dashboard fetches, processes, and calculates data from multiple exchanges.

## Table of Contents

1. [System Overview](#system-overview)
2. [Data Fetching Architecture](#data-fetching-architecture)
3. [Order Book Management](#order-book-management)
4. [Data Merging Strategies](#data-merging-strategies)
5. [Depth Calculation](#depth-calculation)
6. [Spread Cost Calculation](#spread-cost-calculation)
7. [API Endpoints](#api-endpoints)
8. [Exchange-Specific Details](#exchange-specific-details)

---

## System Overview

The dashboard aggregates real-time order book data from 8 exchanges:
- **Lighter** (DEX)
- **Hyperliquid** (DEX)
- **Extended** (DEX)
- **Pacifica** (DEX)
- **EdgeX** (DEX)
- **Paradex** (DEX)
- **Binance** (CEX - Futures)
- **Bybit** (CEX - Linear Perpetuals)

### Data Flow

```
Exchange APIs → WebSocket Clients → OrderBookManager → Depth Calculation → API → Frontend
```

1. **WebSocket Clients** maintain persistent connections to each exchange
2. **OrderBookManager** stores raw order book state (price → size mappings)
3. **Depth Calculation** converts raw books to cumulative depth data
4. **API** serves processed data to frontend
5. **Frontend** calculates spread costs and visualizes depth

---

## Data Fetching Architecture

### Market Discovery

On startup, the system discovers available markets via `MarketDiscovery`:

1. **Fetches markets from Lighter API** (`/orderBookDetails`)
   - Filters for perpetual markets with `daily_volume > $1M`
   - Maps `market_id` → `symbol`

2. **Validates against Hyperliquid**
   - Only includes symbols that exist on Hyperliquid (required exchange)

3. **Maps to other exchanges**:
   - Extended: `BTC` → `BTC-USD`
   - Pacifica: `BTC` → `BTC`
   - EdgeX: `BTC` → `BTC`
   - Paradex: `BTC` → `BTC-USD-PERP` (special cases: `PEPE` → `kPEPE-USD-PERP`)
   - Binance: `BTC` → `BTCUSDT` (lowercase for WebSocket)
   - Bybit: `BTC` → `BTCUSDT`

4. **Registers markets** with `OrderBookManager`
   - Creates empty `OrderBookState` for each exchange/symbol combination

### WebSocket Client Architecture

Each exchange has a dedicated WebSocket client that:

1. **Maintains persistent connection** with reconnection logic
2. **Subscribes to order book streams** for registered markets
3. **Processes incoming messages** (snapshots/deltas)
4. **Updates OrderBookManager** via `update_*_book()` methods

#### Connection Patterns

| Exchange | Protocol | Update Type | Frequency |
|----------|----------|-------------|-----------|
| Lighter | WebSocket | Snapshot + Delta | Real-time |
| Hyperliquid | WebSocket | Snapshot | Real-time (4 connections) |
| Extended | WebSocket | Snapshot + Delta | ~100ms |
| Pacifica | WebSocket | Snapshot | 100ms (6 connections) |
| EdgeX | WebSocket | Snapshot + Delta | Real-time |
| Paradex | REST | Snapshot | 1s polling |
| Binance | WebSocket + REST | Snapshot + Delta | 100ms |
| Bybit | WebSocket | Snapshot + Delta | 200ms (1000 levels) |

---

## Order Book Management

### OrderBookState

The core data structure storing order book state:

```python
@dataclass
class OrderBookState:
    bids: Dict[float, float]  # price -> size
    asks: Dict[float, float]  # price -> size
    timestamp: Optional[int]
```

**Key operations:**
- `update_level(side, price, size)`: Set/remove a price level (size=0 removes)
- `apply_delta_level(side, price, size_change)`: Add/subtract from level (Extended-style)
- `set_full_book(bids, asks)`: Replace entire book (snapshot)
- `get_mid_price()`: Calculate `(best_bid + best_ask) / 2`

### OrderBookManager

Centralized manager storing order books for all exchanges:

**Storage structure:**
- `lighter_books[symbol]` → `OrderBookState`
- `hl_books_precise[symbol]` → `OrderBookState` (nSigFigs=5)
- `hl_books_medium[symbol]` → `OrderBookState` (nSigFigs=4)
- `hl_books_aggregated[symbol]` → `OrderBookState` (nSigFigs=3)
- `hl_books_deep[symbol]` → `OrderBookState` (nSigFigs=2)
- `extended_books[symbol]` → `OrderBookState`
- `pacifica_books_1[symbol]` → `OrderBookState` (agg_level=1)
- `pacifica_books_2[symbol]` → `OrderBookState` (agg_level=2)
- ... (agg_levels: 5, 10, 100, 1000)
- `edgex_books[symbol]` → `OrderBookState`
- `paradex_books_raw[symbol]` → `OrderBookState` (no aggregation)
- `paradex_books_tick_10[symbol]` → `OrderBookState` (price_tick=10, BTC/ETH only)
- `paradex_books_tick_50[symbol]` → `OrderBookState` (price_tick=50, BTC/ETH only)
- `paradex_books_tick_100[symbol]` → `OrderBookState` (price_tick=100, BTC/ETH only)
- `binance_books[symbol]` → `OrderBookState`
- `bybit_books[symbol]` → `OrderBookState`

**Thread safety:** All updates use `asyncio.Lock()` to prevent race conditions.

---

## Data Merging Strategies

Some exchanges provide multiple precision/aggregation levels. We merge them to maximize depth coverage without double-counting.

### Hyperliquid Merging

Hyperliquid provides 4 precision levels via separate WebSocket connections:
- **nSigFigs=5** (precise): ~20 levels, ~$1-4M depth
- **nSigFigs=4** (medium): Extends beyond precise
- **nSigFigs=3** (aggregated): Long-tail depth
- **nSigFigs=2** (deep): Maximum depth reach

**Merging algorithm** (`_merge_hl_books`):
1. Start with **precise** book (all levels)
2. Add **medium** levels that are **beyond** precise range (`price < worst_precise_bid` or `price > worst_precise_ask`)
3. Add **aggregated** levels beyond medium range
4. Add **deep** levels beyond aggregated range

**Result:** Layered depth: precise near mid → medium → aggregated → deep long-tail

**Usage:**
- **For spread calculation**: Use `hl_books_precise` (most accurate prices)
- **For depth chart**: Use merged book (maximum coverage)

### Pacifica Merging

Pacifica provides 6 aggregation levels (1, 2, 5, 10, 100, 1000):
- **agg_level=1**: Most precise (smallest price buckets)
- **agg_level=1000**: Most aggregated (deepest reach)

**Merging algorithm** (`_merge_pacifica_books`):
1. Start with most precise book (agg_level=1)
2. For each subsequent level, add levels **beyond** the previous range
3. Avoid double-counting by checking price boundaries

**Result:** Full depth coverage from precise to deep

### Paradex Merging

Paradex provides raw data + price_tick aggregations (10, 50, 100):
- **Raw (None)**: Full precision, works for ALL coins
- **tick_10/50/100**: Only for BTC/ETH (high-priced coins)

**Merging algorithm** (`_merge_paradex_books`):
1. Start with **raw** book (most precise)
2. For aggregated books, add levels that extend beyond raw range
3. For overlapping prices, prefer larger size (more conservative)

**Result:** Raw precision for all coins, extended coverage for BTC/ETH

---

## Depth Calculation

The `_calculate_depth_data()` method converts raw order books to cumulative depth data.

### Input: OrderBookState
```python
bids: {89500.0: 1.5, 89490.0: 2.3, 89480.0: 0.8}
asks: {89510.0: 0.8, 89520.0: 1.2, 89530.0: 0.5}
```

### Process

1. **Calculate mid price**: `(best_bid + best_ask) / 2`
   - Example: `(89500 + 89510) / 2 = 89505`

2. **Sort bids** by price descending (best bid first)
   - `[89500, 89490, 89480]`

3. **Sort asks** by price ascending (best ask first)
   - `[89510, 89520, 89530]`

4. **Calculate cumulative USD for bids** (from best bid outward):
   ```python
   cumulative_usd = 0
   for each bid level:
       level_usd = size * mid_price  # Convert size to USD
       cumulative_usd += level_usd
       price_pct = ((price - mid_price) / mid_price) * 100
       depth_point = (price_pct, cumulative_usd)
   ```
   - Example: Bid at 89500, size 1.5 BTC
     - `level_usd = 1.5 * 89505 = $134,257.50`
     - `price_pct = ((89500 - 89505) / 89505) * 100 = -0.0056%`
     - `depth_point = (-0.0056%, $134,257.50)`

5. **Calculate cumulative USD for asks** (from best ask outward):
   - Same process, but `price_pct` is positive (above mid)

### Output: DepthData
```python
{
    bids: [
        {price_pct: -0.0056%, cumulative_size: $134,257.50},
        {price_pct: -0.0168%, cumulative_size: $340,000.00},
        ...
    ],
    asks: [
        {price_pct: 0.0056%, cumulative_size: $71,604.00},
        {price_pct: 0.0168%, cumulative_size: $189,000.00},
        ...
    ],
    mid_price: 89505.0
}
```

**Key points:**
- `cumulative_size` is in **USD** (size × mid_price)
- `price_pct` is **deviation from mid price** (negative for bids, positive for asks)
- Data is sorted: bids descending by price_pct, asks ascending by price_pct

---

## Spread Cost Calculation

The frontend calculates spread costs using the `calculateSpreadBps()` function.

### Purpose

Calculate the **effective spread** (in basis points) for a given order size, accounting for:
1. **Price impact**: Larger orders fill at worse prices
2. **Exchange fees**: Taker fees added to spread

### Algorithm

**Input:**
- `depthData`: DepthData from API
- `orderSizeUsd`: Order size in USD (e.g., $10,000)
- `side`: 'buy' or 'sell'

**Process:**

1. **Convert cumulative depth to individual levels**:
   ```typescript
   for each level i:
       prevCumulative = levels[i-1].cumulative_size (or 0)
       levelSize = levels[i].cumulative_size - prevCumulative
   ```
   - Example: If cumulative is `[$100K, $250K, $500K]`
     - Level 1: `$100K - $0 = $100K`
     - Level 2: `$250K - $100K = $150K`
     - Level 3: `$500K - $250K = $250K`

2. **Check available liquidity**:
   ```typescript
   maxAvailableDepth = last_level.cumulativeUsd
   if (maxAvailableDepth < orderSizeUsd * 0.1):
       return null  // Insufficient liquidity
   ```

3. **Calculate effective order size**:
   ```typescript
   effectiveOrderSize = min(orderSizeUsd, maxAvailableDepth)
   ```
   - If order is larger than available depth, use maximum available

4. **Simulate order fill** (walk through levels):
   ```typescript
   remainingSize = effectiveOrderSize
   for each level:
       fillAmount = min(remainingSize, level.sizeUsd)
       remainingSize -= fillAmount
   ```

5. **Calculate volume-weighted average price deviation**:
   ```typescript
   weightedPricePct = 0
   remainingSize = effectiveOrderSize
   for each level:
       fillAmount = min(remainingSize, level.sizeUsd)
       weight = fillAmount / effectiveOrderSize
       weightedPricePct += weight * abs(level.pricePct)
       remainingSize -= fillAmount
   ```
   - Example: Fill $10K order
     - $5K at 0.1% deviation, $5K at 0.3% deviation
     - `weightedPricePct = (0.5 * 0.1) + (0.5 * 0.3) = 0.2%`

6. **Handle partial fills** (if order > available depth):
   ```typescript
   if (effectiveOrderSize < orderSizeUsd):
       unfilledRatio = (orderSizeUsd - effectiveOrderSize) / orderSizeUsd
       deepestLevel = last_level
       // Extrapolate using deepest level's price
       weightedPricePct = (weightedPricePct * filledRatio) + 
                         (abs(deepestLevel.pricePct) * unfilledRatio)
   ```

7. **Convert to basis points**:
   ```typescript
   spreadBps = weightedPricePct * 100
   // 0.2% = 20 bps
   ```

8. **Add exchange fee**:
   ```typescript
   totalCostBps = spreadBps + feeBps
   ```

### Example Calculation

**Scenario:** Buy $100K of BTC on Hyperliquid

**Depth data (asks):**
- Level 1: 0.1% deviation, $50K cumulative
- Level 2: 0.3% deviation, $150K cumulative

**Calculation:**
1. Individual levels:
   - Level 1: $50K size
   - Level 2: $100K size ($150K - $50K)

2. Fill simulation:
   - Fill $50K at Level 1 (0.1% deviation)
   - Fill $50K at Level 2 (0.3% deviation)

3. Weighted average:
   - `weightedPricePct = (0.5 * 0.1) + (0.5 * 0.3) = 0.2%`
   - `spreadBps = 0.2 * 100 = 20 bps`

4. Add fee:
   - Hyperliquid fee: 4.5 bps
   - `totalCostBps = 20 + 4.5 = 24.5 bps`

5. Total cost:
   - `cost = $100,000 * (24.5 / 10,000) = $245`

### Data Selection Strategy

For Hyperliquid, we use different data sources based on order size:

- **Small orders (< $1M)**: Use `hyperliquid_precise` (nSigFigs=5)
  - More accurate prices for tight spreads
  - ~20 levels, ~$1-4M depth

- **Large orders (≥ $1M)**: Use `hyperliquid` (merged: 5+4+3+2)
  - Better depth coverage for large orders
  - ~80 levels, ~$100M+ depth

---

## API Endpoints

### GET `/api/v1/markets`

Returns list of available markets.

**Response:**
```json
{
  "markets": [
    {
      "symbol": "BTC",
      "lighter_market_id": 1,
      "hl_coin": "BTC",
      "extended_market": "BTC-USD",
      "pacifica_symbol": "BTC",
      "edgex_symbol": "BTC",
      "paradex_symbol": "BTC-USD-PERP",
      "binance_symbol": "BTC",
      "bybit_symbol": "BTCUSDT"
    }
  ]
}
```

### GET `/api/v1/depth/{symbol}`

Returns depth data for a symbol from all exchanges.

**Process:**
1. Validates market exists
2. Requests WebSocket subscriptions (if not already subscribed)
3. Retrieves depth data from `OrderBookManager.get_depth_for_symbol()`
4. Returns `ExchangeDepthResponse`

**Response:**
```json
{
  "symbol": "BTC",
  "lighter": {
    "bids": [{"price_pct": -0.1, "cumulative_size": 1000000}, ...],
    "asks": [{"price_pct": 0.1, "cumulative_size": 1000000}, ...],
    "mid_price": 89505.0
  },
  "hyperliquid": {...},  // Merged (5+4+3+2)
  "hyperliquid_precise": {...},  // Precise only (nSigFigs=5)
  "extended": {...},
  "pacifica": {...},
  "edgex": {...},
  "paradex": {...},
  "binance": {...},
  "bybit": {...},
  "lighter_ready": true,
  "hyperliquid_ready": true,
  ...
}
```

### GET `/api/v1/health`

Returns connection status for all exchanges.

**Response:**
```json
{
  "status": "ok",
  "lighter_connected": true,
  "hyperliquid_connected": true,
  "extended_connected": true,
  "pacifica_connected": true,
  "edgex_connected": true,
  "paradex_connected": true,
  "binance_connected": true,
  "bybit_connected": true,
  "active_markets": 10
}
```

---

## Exchange-Specific Details

### Lighter

- **Protocol**: WebSocket (`wss://mainnet.zklighter.elliot.ai/stream`)
- **Update Type**: Snapshot + Delta
- **Subscription**: Subscribe to `market_id` (integer)
- **Data Format**: Full order book with incremental updates
- **Special**: Re-subscribes every 60s for fresh snapshots

### Hyperliquid

- **Protocol**: WebSocket (`wss://api.hyperliquid.xyz/ws`)
- **Update Type**: Snapshot (full replacement)
- **Subscription**: 4 separate connections with different `nSigFigs` (5, 4, 3, 2)
- **Data Format**: `l2Book` messages with `levels` array
- **Merging**: Layered approach (precise → medium → aggregated → deep)

### Extended

- **Protocol**: WebSocket (`wss://api.starknet.extended.exchange/...`)
- **Update Type**: Snapshot + Delta (signed quantities)
- **Subscription**: One connection per market
- **Data Format**: 
  - Snapshot: Absolute sizes
  - Delta: Signed quantity changes (`+q` = add, `-q` = subtract)
- **Special**: Periodic snapshots every ~60s

### Pacifica

- **Protocol**: WebSocket (`wss://ws.pacifica.fi/ws`)
- **Update Type**: Snapshot (full replacement)
- **Subscription**: 6 separate connections with different `agg_level` (1, 2, 5, 10, 100, 1000)
- **Data Format**: Aggregated levels with `{a: amount, p: price, n: order_count}`
- **Update Frequency**: 100ms
- **Merging**: Layered approach (precise → aggregated)

### EdgeX

- **Protocol**: WebSocket (`wss://quote.edgex.exchange/api/v1/public/ws`)
- **Update Type**: Snapshot + Delta
- **Subscription**: Uses contract IDs (fetched from metadata API)
- **Data Format**:
  - Snapshot: Full book replacement
  - Delta: Absolute sizes (size=0 removes level)
- **Special**: Requires fetching contract metadata first

### Paradex

- **Protocol**: REST API (`https://api.prod.paradex.trade/v1`)
- **Update Type**: Snapshot (polling)
- **Subscription**: REST polling every 1 second
- **Data Format**: Multiple precision levels via `price_tick` parameter
- **Strategy**: 
  - Raw (no aggregation) for all coins
  - `price_tick=10/50/100` for BTC/ETH only (extends coverage)
- **Merging**: Raw + aggregated for BTC/ETH

### Binance

- **Protocol**: WebSocket + REST (`wss://fstream.binance.com`, `https://fapi.binance.com`)
- **Update Type**: Diff. Depth Stream (snapshot + delta)
- **Subscription**: `{symbol}@depth@100ms` stream
- **Data Format**:
  - Initial: REST snapshot (`/fapi/v1/depth?limit=1000`)
  - Updates: WebSocket delta messages with `U` (first update ID) and `u` (final update ID)
- **Special**: 
  - Buffers WebSocket events until snapshot received
  - Validates update ID continuity (re-fetches snapshot on gap)
  - 1000 levels maximum

### Bybit

- **Protocol**: WebSocket (`wss://stream.bybit.com/v5/public/linear`)
- **Update Type**: Snapshot + Delta
- **Subscription**: `orderbook.1000.{symbol}` (1000 levels)
- **Data Format**:
  - Snapshot: Full book replacement
  - Delta: Absolute sizes (size=0 removes level)
- **Limitation**: API limited to 1000 levels, market liquidity typically extends ~0.2% from mid price
- **Update Frequency**: 200ms for 1000-level depth

---

## Key Design Decisions

### Why Multiple Precision Levels?

Some exchanges (Hyperliquid, Pacifica, Paradex) provide multiple precision/aggregation levels because:
- **Precise levels**: Better price accuracy, limited depth
- **Aggregated levels**: Less precision, deeper coverage

We merge them to get **best of both worlds**: precise near mid price, deep coverage in long tail.

### Why Different Update Strategies?

- **Snapshots only** (Hyperliquid, Pacifica): Simpler, full replacement each update
- **Snapshot + Delta** (Extended, EdgeX, Binance, Bybit): More efficient, incremental updates
- **REST polling** (Paradex): No WebSocket available, 1s polling acceptable

### Why Cumulative USD?

Depth charts show **cumulative liquidity** at each price level:
- "How much can I buy/sell up to this price deviation?"
- USD makes it comparable across different assets
- Percentage deviation makes it comparable across different price levels

### Why Basis Points for Spreads?

- **Basis points (bps)**: Standard unit for spreads/fees (1 bps = 0.01%)
- **Easy comparison**: "20 bps spread + 4.5 bps fee = 24.5 bps total"
- **Size-independent**: Same bps applies to $10K and $10M orders (though actual cost scales)

---

## Data Accuracy Considerations

### Timestamp Synchronization

Each order book update includes a timestamp:
- Used for debugging and stale data detection
- Not currently used for cross-exchange comparison (all exchanges polled independently)

### Stale Data Handling

- **Connection monitoring**: Each client tracks last message time
- **Reconnection**: Automatic reconnection on timeout (60s no messages)
- **Snapshot refresh**: Some exchanges (Lighter) re-subscribe periodically for fresh snapshots

### Price Precision

- **Storage**: Prices stored as `float` (Python) / `number` (TypeScript)
- **Calculation**: Mid price calculated from best bid/ask
- **Display**: Frontend formats to appropriate decimal places

### Depth Coverage

- **Limited by exchange API**: Bybit limited to 1000 levels (~0.2% coverage)
- **Market reality**: Some exchanges simply don't have orders far from mid price
- **Extrapolation**: For orders larger than available depth, we use deepest level as conservative estimate

---

## Performance Considerations

### Memory Usage

- **Order books**: Stored as `Dict[float, float]` (price → size)
- **Typical size**: ~100-2000 levels per symbol per exchange
- **Total**: ~10 markets × 8 exchanges × ~1000 levels = ~80,000 price points

### CPU Usage

- **Depth calculation**: O(n) where n = number of price levels
- **Merging**: O(n) for each merge operation
- **Spread calculation**: O(n) to walk through levels

### Network Usage

- **WebSocket connections**: ~15-20 persistent connections
- **Update frequency**: 10ms - 1s depending on exchange
- **REST polling**: Paradex only, 1 request/second

---

## Future Improvements

1. **Cross-exchange arbitrage detection**: Compare mid prices across exchanges
2. **Historical depth tracking**: Store depth snapshots over time
3. **Order routing optimization**: Suggest best exchange for given order size
4. **Real-time alerts**: Notify when spread costs exceed thresholds
5. **Multi-asset comparison**: Compare depth across multiple symbols simultaneously
