# WebSocket Channels & Data Sources Reference

Complete reference for all WebSocket channels and APIs used to fetch order book data across integrated exchanges.

---

## Table of Contents

1. [Hyperliquid](#hyperliquid)
2. [Lighter](#lighter)
3. [Extended](#extended)
4. [Pacifica](#pacifica)
5. [EdgeX](#edgex)
6. [Paradex](#paradex)
7. [Binance](#binance)
8. [Bybit](#bybit)
9. [Summary Table](#summary-table)

---

## Hyperliquid

### Connection Details

| Property | Value |
|----------|-------|
| **Protocol** | WebSocket |
| **URL** | `wss://api.hyperliquid.xyz/ws` |
| **Connections** | 4 per market (different precision levels) |
| **Documentation** | [Hyperliquid WebSocket Docs](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/websocket/subscriptions) |

### Channel: `l2Book`

Subscribe to Level 2 order book data for a specific coin.

**Subscription Message:**
```json
{
  "method": "subscribe",
  "subscription": {
    "type": "l2Book",
    "coin": "BTC",
    "nSigFigs": 5
  }
}
```

**Parameters:**
| Parameter | Type | Description |
|-----------|------|-------------|
| `type` | string | Always `"l2Book"` |
| `coin` | string | Asset symbol (e.g., `"BTC"`, `"ETH"`, `"SOL"`) |
| `nSigFigs` | integer | Significant figures for price aggregation (2-5) |

**Precision Levels Used:**
| nSigFigs | Coverage | Purpose |
|----------|----------|---------|
| 5 | ~0.1% from mid | Best bid/ask precision, spread calculation |
| 4 | ~1% from mid | Near-mid coverage |
| 3 | ~5% from mid | Medium range depth |
| 2 | ~20% from mid | Long tail coverage |

**Subscription Response:**
```json
{
  "channel": "subscriptionResponse",
  "data": {
    "subscription": {
      "coin": "BTC",
      "nSigFigs": 5
    }
  }
}
```

**Order Book Update:**
```json
{
  "channel": "l2Book",
  "data": {
    "coin": "BTC",
    "time": 1749051881187,
    "levels": [
      [{"px": "89500.0", "sz": "1.5"}, {"px": "89490.0", "sz": "2.3"}],
      [{"px": "89510.0", "sz": "0.8"}, {"px": "89520.0", "sz": "1.2"}]
    ]
  }
}
```

**Response Fields:**
| Field | Description |
|-------|-------------|
| `levels[0]` | Bids array (highest to lowest price) |
| `levels[1]` | Asks array (lowest to highest price) |
| `px` | Price as string |
| `sz` | Size as string |
| `time` | Timestamp in milliseconds |

### Heartbeat

**Ping Message:**
```json
{"method": "ping"}
```

**Behavior:**
- Send ping after 30s of inactivity
- Reconnect if no message received for 60s
- Library automatically responds to server pings

---

## Lighter

### Connection Details

| Property | Value |
|----------|-------|
| **Protocol** | WebSocket |
| **URL** | `wss://mainnet.zklighter.elliot.ai/stream` |
| **Connections** | 1 per application |
| **Documentation** | Internal API |

### Channel: `order_book/{market_id}`

Subscribe to order book updates for a specific market.

**Subscription Message:**
```json
{
  "type": "subscribe",
  "channel": "order_book/{market_id}"
}
```

**Unsubscription Message:**
```json
{
  "type": "unsubscribe",
  "channel": "order_book/{market_id}"
}
```

**Market IDs:**
| Market | ID |
|--------|-----|
| BTC-USD | 0 |
| ETH-USD | 1 |
| SOL-USD | 2 |

**Subscription Confirmation:**
```json
{
  "type": "subscribed/order_book",
  "channel": "order_book:0"
}
```

**Snapshot/Update Message:**
```json
{
  "type": "subscribed/order_book",
  "channel": "order_book:0",
  "order_book": {
    "bids": [{"price": "89500.0", "size": "1.5"}],
    "asks": [{"price": "89510.0", "size": "0.8"}]
  },
  "timestamp": 1749051881187
}
```

**Response Fields:**
| Field | Description |
|-------|-------------|
| `type` | `"subscribed/order_book"` for snapshots, `"update/order_book"` for deltas |
| `channel` | Channel name with market ID |
| `order_book.bids` | Array of bid levels |
| `order_book.asks` | Array of ask levels |
| `timestamp` | Unix timestamp |

### Heartbeat

**Ping from Server:**
```json
{"type": "ping"}
```

**Pong Response:**
```json
{"type": "pong"}
```

**Behavior:**
- Re-subscribes every 60 seconds to get fresh snapshots
- Manual ping/pong handling required

---

## Extended

### Connection Details

| Property | Value |
|----------|-------|
| **Protocol** | WebSocket |
| **Base URL** | `wss://api.starknet.extended.exchange` |
| **Endpoint** | `/stream.extended.exchange/v1/orderbooks/{market}` |
| **Connections** | 1 per market |
| **Documentation** | [Extended WebSocket Format](./extended_websocket_format.md) |

### Channel: Order Book Stream

No explicit subscription message needed—connect directly to market-specific endpoint.

**Connection URL:**
```
wss://api.starknet.extended.exchange/stream.extended.exchange/v1/orderbooks/BTC-USD
```

**Market Symbols:**
- `BTC-USD`
- `ETH-USD`
- `SOL-USD`

**Snapshot Message:**
```json
{
  "type": "SNAPSHOT",
  "ts": 1749051881187,
  "seq": 1,
  "data": {
    "m": "BTC-USD",
    "b": [{"p": "89500.0", "q": "1.5"}],
    "a": [{"p": "89510.0", "q": "0.8"}]
  }
}
```

**Delta Message:**
```json
{
  "type": "DELTA",
  "ts": 1749051881287,
  "seq": 2,
  "data": {
    "m": "BTC-USD",
    "b": [{"p": "89500.0", "q": "-0.5"}],
    "a": [{"p": "89515.0", "q": "1.2"}]
  }
}
```

**Response Fields:**
| Field | Description |
|-------|-------------|
| `type` | `"SNAPSHOT"` or `"DELTA"` |
| `ts` | Timestamp in milliseconds |
| `seq` | Sequence number for ordering |
| `data.m` | Market symbol |
| `data.b` | Bids array |
| `data.a` | Asks array |
| `p` | Price as string |
| `q` | Quantity as string (signed for deltas) |

**Delta Quantity Handling:**
- Positive `q`: Add/increase level
- Negative `q`: Reduce level (remove if result ≤ 0)

### Heartbeat

**Behavior:**
- Server sends pings every 15 seconds
- Server expects pong within 10 seconds
- WebSocket library handles automatically
- Client sends ping every 20 seconds
- Reconnect if no message for 30 seconds
- Track sequence numbers; reconnect on gaps

---

## Pacifica

### Connection Details

| Property | Value |
|----------|-------|
| **Protocol** | WebSocket |
| **URL** | `wss://ws.pacifica.fi/ws` |
| **Connections** | 6 per market (different aggregation levels) |
| **Documentation** | Internal API |

### Channel: `book`

Subscribe to aggregated order book snapshots.

**Subscription Message:**
```json
{
  "method": "subscribe",
  "params": {
    "source": "book",
    "symbol": "BTC",
    "agg_level": 1
  }
}
```

**Parameters:**
| Parameter | Type | Description |
|-----------|------|-------------|
| `source` | string | Always `"book"` |
| `symbol` | string | Asset symbol (e.g., `"BTC"`, `"SOL"`) |
| `agg_level` | integer | Aggregation level (1, 2, 5, 10, 100, 1000) |

**Aggregation Levels Used:**
| agg_level | Coverage | Purpose |
|-----------|----------|---------|
| 1 | Tick-level | Best precision |
| 2 | 2-tick | Near-mid |
| 5 | 5-tick | Short range |
| 10 | 10-tick | Medium range |
| 100 | 100-tick | Wide range |
| 1000 | 1000-tick | Long tail coverage |

**Order Book Update:**
```json
{
  "channel": "book",
  "data": {
    "l": [
      [{"a": "1.5", "n": 3, "p": "89500.0"}],
      [{"a": "0.8", "n": 2, "p": "89510.0"}]
    ],
    "s": "BTC",
    "t": 1749051881187,
    "li": 1559885104
  }
}
```

**Response Fields:**
| Field | Description |
|-------|-------------|
| `l[0]` | Bids array |
| `l[1]` | Asks array |
| `a` | Amount (total size in aggregation bucket) |
| `n` | Number of orders (informational) |
| `p` | Price (highest for bids, lowest for asks in bucket) |
| `s` | Symbol |
| `t` | Timestamp in milliseconds |
| `li` | Exchange-wide nonce |

### Heartbeat

**Behavior:**
- Connection closes after 60 seconds of inactivity
- Connection closes after 24 hours lifetime
- Send WebSocket ping every 30 seconds
- Updates pushed every 100ms (snapshots, not deltas)

---

## EdgeX

### Connection Details

| Property | Value |
|----------|-------|
| **Protocol** | WebSocket |
| **URL** | `wss://quote.edgex.exchange/api/v1/public/ws` |
| **Metadata API** | `https://pro.edgex.exchange/api/v1/public/meta/getMetaData` |
| **Connections** | 1 per application |
| **Documentation** | [EdgeX WebSocket API](https://edgex-1.gitbook.io/edgeX-documentation/api/websocket-api) |

### Setup: Fetch Contract IDs

Before subscribing, fetch contract metadata to map symbols to contract IDs.

**Metadata Request:**
```
GET https://pro.edgex.exchange/api/v1/public/meta/getMetaData
```

**Metadata Response:**
```json
{
  "code": "SUCCESS",
  "data": {
    "contractList": [
      {
        "contractId": "10000001",
        "contractName": "BTCUSD",
        "enableTrade": true
      }
    ]
  }
}
```

### Channel: `depth.{contractId}.{levels}`

Subscribe to order book depth for a specific contract.

**Subscription Message:**
```json
{
  "type": "subscribe",
  "channel": "depth.10000001.200"
}
```

**Parameters:**
| Parameter | Description |
|-----------|-------------|
| `contractId` | Contract ID from metadata API |
| `levels` | Number of depth levels (default: 200) |

**Common Contract IDs:**
| Symbol | Contract ID |
|--------|-------------|
| BTC | 10000001 |
| ETH | 10000002 |

**Subscription Confirmation:**
```json
{
  "type": "subscribed",
  "channel": "depth.10000001.200"
}
```

**Snapshot Message:**
```json
{
  "type": "quote-event",
  "channel": "depth.10000001.200",
  "content": {
    "dataType": "Snapshot",
    "data": [{
      "contractId": "10000001",
      "depthType": "Snapshot",
      "bids": [{"price": "89500.0", "size": "1.5"}],
      "asks": [{"price": "89510.0", "size": "0.8"}],
      "startVersion": "100",
      "endVersion": "100"
    }]
  }
}
```

**Delta Message:**
```json
{
  "type": "quote-event",
  "channel": "depth.10000001.200",
  "content": {
    "dataType": "changed",
    "data": [{
      "contractId": "10000001",
      "depthType": "CHANGED",
      "bids": [{"price": "89500.0", "size": "0"}],
      "asks": [{"price": "89515.0", "size": "1.2"}]
    }]
  }
}
```

**Response Fields:**
| Field | Description |
|-------|-------------|
| `dataType` | `"Snapshot"` or `"changed"` |
| `depthType` | Same as dataType |
| `bids` | Array of bid levels |
| `asks` | Array of ask levels |
| `price` | Price as string |
| `size` | Size as string (`"0"` = delete level) |

**Delta Handling:**
- `size = "0"`: Delete level
- `size > 0`: Set/update level size

### Heartbeat

**Behavior:**
- Send WebSocket ping every 20 seconds
- Reconnect if no message for 60 seconds

---

## Paradex

### Connection Details

| Property | Value |
|----------|-------|
| **Protocol** | REST (polling) / WebSocket (available) |
| **REST URL** | `https://api.prod.paradex.trade/v1` |
| **WebSocket URL** | `wss://ws.api.prod.paradex.trade/v1` |
| **Documentation** | [Paradex API Docs](https://docs.paradex.trade/api-reference/prod/markets/get-orderbook) |

### Current Implementation: REST Polling

We use REST polling for simplicity and sufficient depth visualization.

**REST Endpoint:**
```
GET /v1/orderbook/{market}?depth=100&price_tick={tick}
```

**Parameters:**
| Parameter | Type | Description |
|-----------|------|-------------|
| `market` | string | Market symbol (e.g., `BTC-USD-PERP`) |
| `depth` | integer | Number of levels (default: 100) |
| `price_tick` | integer | Price aggregation bucket (optional) |

**Market Symbols:**
- `BTC-USD-PERP`
- `ETH-USD-PERP`
- `SOL-USD-PERP`
- `DOGE-USD-PERP`

**REST Response:**
```json
{
  "market": "BTC-USD-PERP",
  "seq_no": 123456,
  "last_updated_at": 1749051881,
  "bids": [["89500.1", "0.5"], ["89490.0", "1.2"]],
  "asks": [["89510.3", "0.8"], ["89520.0", "0.3"]]
}
```

**Price Tick Strategy:**

> ⚠️ **Important:** `price_tick` is an **absolute dollar amount**, not a percentage!

| Coin | Price Ticks Used | Reason |
|------|------------------|--------|
| BTC, ETH | `None`, 10, 50, 100 | High price, aggregation works |
| All others | `None` (raw only) | Low price, aggregation breaks |

### WebSocket Alternative (Not Currently Used)

Paradex also supports WebSocket for real-time order book updates.

**WebSocket URL:**
```
wss://ws.api.prod.paradex.trade/v1
```

**Subscription Message (JSON-RPC 2.0):**
```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "subscribe",
  "params": {
    "channel": "order_book",
    "market": "BTC-USD-PERP",
    "feed_type": "s",
    "refresh_rate": "100ms"
  }
}
```

**Parameters:**
| Parameter | Description |
|-----------|-------------|
| `channel` | `"order_book"` |
| `market` | Market symbol |
| `feed_type` | `"s"` for snapshot, `"d"` for deltas |
| `refresh_rate` | Update frequency |
| `price_tick` | Price aggregation (optional) |

**Snapshot Update:**
```json
{
  "jsonrpc": "2.0",
  "method": "subscription",
  "params": {
    "channel": "order_book",
    "data": {
      "market": "BTC-USD-PERP",
      "update_type": "s",
      "bids": [["89500.1", "0.5"]],
      "asks": [["89510.3", "0.8"]],
      "seq_no": 123456
    }
  }
}
```

**Delta Update:**
```json
{
  "jsonrpc": "2.0",
  "method": "subscription",
  "params": {
    "channel": "order_book",
    "data": {
      "market": "BTC-USD-PERP",
      "update_type": "d",
      "inserts": [{"side": "BUY", "price": "89495.0", "size": "0.3"}],
      "updates": [{"side": "SELL", "price": "89510.3", "size": "1.0"}],
      "deletes": [{"side": "BUY", "price": "89490.0"}],
      "seq_no": 123457
    }
  }
}
```

---

## Binance

### Connection Details

| Property | Value |
|----------|-------|
| **Protocol** | WebSocket + REST |
| **WebSocket URL** | `wss://fstream.binance.com` |
| **REST API URL** | `https://fapi.binance.com` |
| **Connections** | 1 per application |
| **Documentation** | [Binance Futures WebSocket](https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-market-streams) |

### Implementation: Diff. Depth Stream + REST Snapshot

We use the Diff. Depth Stream combined with REST API snapshots to get 1000 levels of order book depth.

**Process:**
1. Subscribe to the diff depth stream via WebSocket
2. Fetch initial snapshot from REST API (1000 levels)
3. Buffer WebSocket events until snapshot is received
4. Apply delta updates to maintain local order book

### Channel: Diff. Depth Stream

**Connection URL:**
```
wss://fstream.binance.com/ws
```

**Subscription Message:**
```json
{
  "method": "SUBSCRIBE",
  "params": ["btcusdt@depth@100ms"],
  "id": 1
}
```

**Parameters:**
| Parameter | Description |
|-----------|-------------|
| `symbol` | Lowercase symbol with USDT suffix (e.g., `btcusdt`, `ethusdt`) |
| `speed` | Update speed: `100ms` or `500ms` |

**Subscription Response:**
```json
{
  "result": null,
  "id": 1
}
```

**Depth Update Message (Delta):**
```json
{
  "e": "depthUpdate",
  "E": 1571889248277,
  "T": 1571889248276,
  "s": "BTCUSDT",
  "U": 390497796,
  "u": 390497878,
  "pu": 390497794,
  "b": [
    ["89500.00", "1.500"],
    ["89490.00", "0"]
  ],
  "a": [
    ["89510.00", "0.800"],
    ["89520.00", "1.200"]
  ]
}
```

**Response Fields:**
| Field | Description |
|-------|-------------|
| `e` | Event type (`depthUpdate`) |
| `E` | Event time (ms) |
| `T` | Transaction time (ms) |
| `s` | Symbol (uppercase) |
| `U` | First update ID in event |
| `u` | Final update ID in event |
| `pu` | Previous final update ID |
| `b` | Bids delta `[[price, qty], ...]` - qty=0 means remove |
| `a` | Asks delta `[[price, qty], ...]` - qty=0 means remove |

**Delta Processing:**
- If `qty > 0`: Update/insert the price level
- If `qty == 0`: Remove the price level
- Drop events where `u <= lastUpdateId` from snapshot
- First event after snapshot must have `U <= lastUpdateId+1`

### REST API: Order Book Snapshot

**REST Endpoint:**
```
GET https://fapi.binance.com/fapi/v1/depth?symbol=BTCUSDT&limit=1000
```

**Parameters:**
| Parameter | Type | Description |
|-----------|------|-------------|
| `symbol` | STRING | Required. Uppercase symbol (e.g., BTCUSDT) |
| `limit` | INT | Optional. Valid: 5, 10, 20, 50, 100, 500, 1000 |

**Response:**
```json
{
  "lastUpdateId": 390497794,
  "E": 1571889248277,
  "T": 1571889248276,
  "bids": [
    ["89500.00", "1.500"],
    ["89490.00", "2.300"]
  ],
  "asks": [
    ["89510.00", "0.800"],
    ["89520.00", "1.200"]
  ]
}
```

### Heartbeat

**Behavior:**
- Server sends ping frame every 3 minutes
- Client must respond with pong within 10 minutes
- Connection valid for 24 hours max
- Max 10 incoming messages per second
- Max 1024 streams per connection

---

## Bybit

### Connection Details

| Property | Value |
|----------|-------|
| **Protocol** | WebSocket |
| **URL** | `wss://stream.bybit.com/v5/public/linear` |
| **API URL** | `https://api.bybit.com` |
| **Connections** | 1 per application |
| **Documentation** | [Bybit V5 WebSocket Orderbook](https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook) |

### Channel: `orderbook.{depth}.{symbol}`

Subscribe to order book updates with snapshot + delta delivery.

**Subscription Message:**
```json
{
  "op": "subscribe",
  "args": ["orderbook.200.BTCUSDT"]
}
```

**Parameters:**
| Parameter | Description |
|-----------|-------------|
| `depth` | Number of levels: 1 (10ms), 50 (20ms), 200 (100ms), 1000 (200ms) |
| `symbol` | Uppercase symbol with USDT suffix (e.g., `BTCUSDT`, `ETHUSDT`) |

**Subscription Response:**
```json
{
  "success": true,
  "ret_msg": "",
  "op": "subscribe",
  "conn_id": "abc123"
}
```

**Snapshot Message:**
```json
{
  "topic": "orderbook.200.BTCUSDT",
  "type": "snapshot",
  "ts": 1672304486868,
  "data": {
    "s": "BTCUSDT",
    "b": [["89500.00", "1.5"], ["89490.00", "2.3"]],
    "a": [["89510.00", "0.8"], ["89520.00", "1.2"]],
    "u": 18521288,
    "seq": 7961638724
  },
  "cts": 1672304486838
}
```

**Delta Message:**
```json
{
  "topic": "orderbook.200.BTCUSDT",
  "type": "delta",
  "ts": 1672304486968,
  "data": {
    "s": "BTCUSDT",
    "b": [["89500.00", "0"]],
    "a": [["89515.00", "0.5"]],
    "u": 18521289,
    "seq": 7961638725
  },
  "cts": 1672304486938
}
```

**Response Fields:**
| Field | Description |
|-------|-------------|
| `topic` | Channel name |
| `type` | `"snapshot"` or `"delta"` |
| `ts` | Message timestamp (ms) |
| `cts` | Cross timestamp (ms) |
| `data.s` | Symbol |
| `data.b` | Bids array `[[price, size], ...]` |
| `data.a` | Asks array `[[price, size], ...]` |
| `data.u` | Update ID |
| `data.seq` | Cross sequence number |

**Delta Processing:**
- If `size == "0"`: Remove the price level
- If `size > 0`: Insert/update the price level

### Depth Levels

| Depth | Push Frequency | Use Case |
|-------|----------------|----------|
| 1 | 10ms | Scalping, HFT |
| 50 | 20ms | Active trading |
| 200 | 100ms | **Default** - Good balance |
| 1000 | 200ms | Deep analysis |

### Heartbeat

**Ping Message:**
```json
{"op": "ping"}
```

**Pong Response:**
```json
{"ret_msg": "pong", "op": "pong", "conn_id": "abc123"}
```

**Behavior:**
- Send ping every 20 seconds
- Server responds with pong
- Connection may close after extended inactivity
- Reconnect if no message for 60 seconds

---

## Summary Table

| Exchange | Protocol | URL | Connections | Update Type | Depth |
|----------|----------|-----|-------------|-------------|-------|
| **Hyperliquid** | WebSocket | `wss://api.hyperliquid.xyz/ws` | 4/market | Snapshots | Variable (nSigFigs) |
| **Lighter** | WebSocket | `wss://mainnet.zklighter.elliot.ai/stream` | 1 | Snapshot + Delta | Full |
| **Extended** | WebSocket | `wss://api.starknet.extended.exchange/...` | 1/market | Snapshot + Delta | Full |
| **Pacifica** | WebSocket | `wss://ws.pacifica.fi/ws` | 6/market | Snapshots | Variable (agg_level) |
| **EdgeX** | WebSocket | `wss://quote.edgex.exchange/api/v1/public/ws` | 1 | Snapshot + Delta | 200 levels |
| **Paradex** | REST | `https://api.prod.paradex.trade/v1` | N/A | Polling (1s) | 100 levels |
| **Binance** | WebSocket + REST | `wss://fstream.binance.com` | 1 | Snapshot + Delta | 1000 levels |
| **Bybit** | WebSocket | `wss://stream.bybit.com/v5/public/linear` | 1 | Snapshot + Delta | 200 levels |

### Data Merging Strategy

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Order Book Manager                            │
├─────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  Hyperliquid ──► 4x WS (nSigFigs 5→4→3→2) ──► Merged by precision  │
│                                                                      │
│  Pacifica ────► 6x WS (agg_level 1→2→5→10→100→1000) ──► Merged     │
│                                                                      │
│  Paradex ─────► REST (price_tick None→10→50→100 for BTC/ETH)       │
│                                                                      │
│  Binance ────► WS (depth@100ms) + REST snapshot ──► 1000 levels    │
│                                                                      │
│  Bybit ──────► WS (orderbook.200) snapshot + delta ──► 200 levels  │
│                                                                      │
│  Lighter, Extended, EdgeX ──► Single stream ──► Direct updates     │
│                                                                      │
└─────────────────────────────────────────────────────────────────────┘
```

**Merge Priority:** More precise data always takes precedence, with aggregated data filling gaps in the depth.

### Heartbeat Summary

| Exchange | Ping Interval | Reconnect Timeout | Notes |
|----------|---------------|-------------------|-------|
| Hyperliquid | 30s | 60s | Manual ping `{"method": "ping"}` |
| Lighter | On ping | - | Respond to server pings with pong |
| Extended | 20s | 30s | Server pings every 15s |
| Pacifica | 30s | 60s | Connection dies after 60s inactivity |
| EdgeX | 20s | 60s | WebSocket ping |
| Paradex | N/A | N/A | REST polling (1s interval) |
| Binance | 30s | 60s | Server pings every 3min, 24h max connection |
| Bybit | 20s | 60s | JSON ping `{"op": "ping"}` |

---

## Quick Reference: Subscription Messages

### Hyperliquid
```json
{"method": "subscribe", "subscription": {"type": "l2Book", "coin": "BTC", "nSigFigs": 5}}
```

### Lighter
```json
{"type": "subscribe", "channel": "order_book/0"}
```

### Extended
```
Connect to: wss://api.starknet.extended.exchange/stream.extended.exchange/v1/orderbooks/BTC-USD
```

### Pacifica
```json
{"method": "subscribe", "params": {"source": "book", "symbol": "BTC", "agg_level": 1}}
```

### EdgeX
```json
{"type": "subscribe", "channel": "depth.10000001.200"}
```

### Paradex (REST)
```
GET https://api.prod.paradex.trade/v1/orderbook/BTC-USD-PERP?depth=100
```

### Paradex (WebSocket - Alternative)
```json
{"jsonrpc": "2.0", "id": 1, "method": "subscribe", "params": {"channel": "order_book", "market": "BTC-USD-PERP", "feed_type": "s"}}
```

### Binance
```
Connect to: wss://fstream.binance.com/ws
Subscribe: {"method": "SUBSCRIBE", "params": ["btcusdt@depth@100ms"], "id": 1}
Snapshot: GET https://fapi.binance.com/fapi/v1/depth?symbol=BTCUSDT&limit=1000
```

### Bybit
```
Connect to: wss://stream.bybit.com/v5/public/linear
Subscribe: {"op": "subscribe", "args": ["orderbook.200.BTCUSDT"]}
```
