import { useMemo, useState } from 'react';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell } from 'recharts';
import type { ExchangeDepthResponse, DepthData } from '../types';
import type { VisibleExchanges } from '../App';

interface SpreadCostCardsProps {
  data: ExchangeDepthResponse | null;
  visibleExchanges: VisibleExchanges;
  selectedMarket: string | null;
}

type LighterFeeType = 'free' | 'premium';
type HyperliquidFeeType = 'standard' | 'custom';
type ExtendedFeeType = 'standard' | 'custom';
type PacificaFeeType = 'standard' | 'custom';
type EdgexFeeType = 'standard' | 'custom';
type ParadexFeeType = 'standard' | 'custom';
type BinanceFeeType = 'standard' | 'custom';
type BybitFeeType = 'standard' | 'custom';

const ORDER_SIZES = [10_000, 100_000, 1_000_000, 10_000_000];
const ORDER_SIZE_LABELS = ['$10K', '$100K', '$1M', '$10M'];

// Fee rates in basis points
const LIGHTER_FEES = {
  free: 0,
  premium: 2, // 2 bps
};

const HL_STANDARD_FEE = 4.5; // 4.5 bps
const EXTENDED_STANDARD_FEE = 2.5; // 2.5 bps (typical DEX fee)
const PACIFICA_STANDARD_FEE = 4; // 4 bps
const EDGEX_STANDARD_FEE = 3.8; // 3.8 bps
const PARADEX_STANDARD_FEE = 2; // 2 bps (Paradex taker fee)
const BINANCE_STANDARD_FEE = 5; // 5 bps (Binance Futures taker fee)
const BYBIT_STANDARD_FEE = 5.5; // 5.5 bps (Bybit Linear taker fee)

/**
 * Calculate the spread cost for a given order size using depth data.
 * Returns the spread in basis points (average fill price vs mid price).
 * 
 * If exact order size isn't available, uses the nearest higher cumulative level.
 * For example: if looking for $10M and nearest levels are $8M and $12M, uses $12M.
 */
function calculateSpreadBps(
  depthData: DepthData | null,
  orderSizeUsd: number,
  side: 'buy' | 'sell'
): number | null {
  if (!depthData || !depthData.mid_price) return null;
  
  const levels = side === 'buy' ? depthData.asks : depthData.bids;
  
  if (levels.length === 0) return null;
  
  // Convert cumulative depth to individual level sizes
  // levels are sorted: asks by price_pct ascending, bids by price_pct descending
  const individualLevels: { pricePct: number; sizeUsd: number; cumulativeUsd: number }[] = [];
  
  for (let i = 0; i < levels.length; i++) {
    const prevCumulative = i === 0 ? 0 : levels[i - 1].cumulative_size;
    const levelSize = levels[i].cumulative_size - prevCumulative;
    if (levelSize > 0) {
      individualLevels.push({
        pricePct: levels[i].price_pct,
        sizeUsd: levelSize,
        cumulativeUsd: levels[i].cumulative_size,
      });
    }
  }
  
  if (individualLevels.length === 0) return null;
  
  // Find total available depth
  const maxAvailableDepth = individualLevels[individualLevels.length - 1].cumulativeUsd;
  
  // If not enough liquidity, use the deepest available level as approximation
  // This gives us a conservative estimate (cost at maximum available depth)
  const effectiveOrderSize = Math.min(orderSizeUsd, maxAvailableDepth);
  
  // If we have less than 10% of needed liquidity, return null (truly insufficient)
  if (maxAvailableDepth < orderSizeUsd * 0.1) {
    return null;
  }
  
  // Walk through levels to fill the effective order size
  let remainingSize = effectiveOrderSize;
  let totalFilled = 0;
  
  for (const level of individualLevels) {
    if (remainingSize <= 0) break;
    
    const fillAmount = Math.min(remainingSize, level.sizeUsd);
    totalFilled += fillAmount;
    remainingSize -= fillAmount;
  }
  
  // Calculate volume-weighted average price deviation
  let weightedPricePct = 0;
  remainingSize = effectiveOrderSize;
  
  for (const level of individualLevels) {
    if (remainingSize <= 0) break;
    
    const fillAmount = Math.min(remainingSize, level.sizeUsd);
    weightedPricePct += (fillAmount / effectiveOrderSize) * Math.abs(level.pricePct);
    remainingSize -= fillAmount;
  }
  
  // If we couldn't fill the full order, extrapolate using the deepest level's price
  // This gives a conservative estimate for larger orders
  if (effectiveOrderSize < orderSizeUsd) {
    // Use the worst (deepest) price level for the unfilled portion
    const deepestLevel = individualLevels[individualLevels.length - 1];
    const unfilledRatio = (orderSizeUsd - effectiveOrderSize) / orderSizeUsd;
    const filledRatio = effectiveOrderSize / orderSizeUsd;
    
    // Weighted average: filled portion at VWAP + unfilled portion at deepest price
    weightedPricePct = (weightedPricePct * filledRatio) + (Math.abs(deepestLevel.pricePct) * unfilledRatio);
  }
  
  // Convert to basis points (1% = 100 bps)
  return weightedPricePct * 100;
}

function formatBps(bps: number | null): string {
  if (bps === null) return '—';
  if (bps < 0.1) return '<0.1';
  return bps.toFixed(1);
}

function formatTotalCost(orderSize: number, totalBps: number | null): string {
  if (totalBps === null) return '—';
  const cost = orderSize * (totalBps / 10000);
  if (cost >= 1000) {
    return `$${(cost / 1000).toFixed(1)}K`;
  }
  return `$${cost.toFixed(0)}`;
}

/**
 * Component to display "—" with an info icon and tooltip when value is null (insufficient liquidity)
 */
function InsufficientLiquidityDisplay() {
  return (
    <span className="inline-flex items-center gap-1">
      <span>—</span>
      <div className="relative group">
        <svg
          className="w-3.5 h-3.5 text-[var(--text-muted)] cursor-help"
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeWidth={2}
            d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
          />
        </svg>
        <div className="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 px-3 py-2 bg-[var(--bg-secondary)] border border-[var(--border-color)] rounded text-xs text-[var(--text-primary)] opacity-0 invisible group-hover:opacity-100 group-hover:visible transition-all duration-200 pointer-events-none z-50 shadow-lg whitespace-nowrap">
          This order exceeds available liquidity
          <span className="absolute top-full left-1/2 -translate-x-1/2 -mt-1 border-4 border-transparent border-t-[var(--border-color)]"></span>
        </div>
      </div>
    </span>
  );
}

// Exchange colors for the chart - matching DepthChart colors
const exchangeColors: Record<string, string> = {
  'Lighter': '#4a6a9a',      // LIGHTER_COLOR
  'Hyperliquid': '#5aad69',  // HL_COLOR
  'Extended': '#3a6b4a',     // EXTENDED_COLOR
  'Pacifica': '#5aa5d4',     // PACIFICA_COLOR
  'EdgeX': '#6a6a6a',        // EDGEX_COLOR
  'Paradex': '#9a7aa5',      // PARADEX_COLOR
  'Binance': '#9a8a4a',      // BINANCE_COLOR
  'Bybit': '#9a7a5a',        // BYBIT_COLOR
};

export function SpreadCostCards({ data, visibleExchanges, selectedMarket }: SpreadCostCardsProps) {
  const [viewMode, setViewMode] = useState<'cards' | 'chart'>('cards');
  const [chartSizeIndex, setChartSizeIndex] = useState<number>(0); // Default to $10K
  const [lighterFee, setLighterFee] = useState<LighterFeeType>('free');
  const [hlFeeType, setHlFeeType] = useState<HyperliquidFeeType>('standard');
  const [hlCustomFee, setHlCustomFee] = useState<string>('4.5');
  const [extendedFeeType, setExtendedFeeType] = useState<ExtendedFeeType>('standard');
  const [extendedCustomFee, setExtendedCustomFee] = useState<string>('2.5');
  const [pacificaFeeType, setPacificaFeeType] = useState<PacificaFeeType>('standard');
  const [pacificaCustomFee, setPacificaCustomFee] = useState<string>('4');
  const [edgexFeeType, setEdgexFeeType] = useState<EdgexFeeType>('standard');
  const [edgexCustomFee, setEdgexCustomFee] = useState<string>('3.8');
  const [paradexFeeType, setParadexFeeType] = useState<ParadexFeeType>('standard');
  const [paradexCustomFee, setParadexCustomFee] = useState<string>('2');
  const [binanceFeeType, setBinanceFeeType] = useState<BinanceFeeType>('standard');
  const [binanceCustomFee, setBinanceCustomFee] = useState<string>('5');
  const [bybitFeeType, setBybitFeeType] = useState<BybitFeeType>('standard');
  const [bybitCustomFee, setBybitCustomFee] = useState<string>('5.5');
  
  const hlFeeRate = hlFeeType === 'standard' ? HL_STANDARD_FEE : parseFloat(hlCustomFee) || 0;
  const lighterFeeRate = LIGHTER_FEES[lighterFee];
  const extendedFeeRate = extendedFeeType === 'standard' ? EXTENDED_STANDARD_FEE : parseFloat(extendedCustomFee) || 0;
  const pacificaFeeRate = pacificaFeeType === 'standard' ? PACIFICA_STANDARD_FEE : parseFloat(pacificaCustomFee) || 0;
  const edgexFeeRate = edgexFeeType === 'standard' ? EDGEX_STANDARD_FEE : parseFloat(edgexCustomFee) || 0;
  const paradexFeeRate = paradexFeeType === 'standard' ? PARADEX_STANDARD_FEE : parseFloat(paradexCustomFee) || 0;
  const binanceFeeRate = binanceFeeType === 'standard' ? BINANCE_STANDARD_FEE : parseFloat(binanceCustomFee) || 0;
  const bybitFeeRate = bybitFeeType === 'standard' ? BYBIT_STANDARD_FEE : parseFloat(bybitCustomFee) || 0;
  
  // Calculate spreads for all order sizes
  // Use hyperliquid_precise (nSigFigs=5) for accurate spread calculation on smaller orders
  // Fall back to merged data for larger orders where precise data lacks depth
  const spreads = useMemo(() => {
    return ORDER_SIZES.map(size => {
      const lighterBuySpread = calculateSpreadBps(data?.lighter ?? null, size, 'buy');
      const lighterSellSpread = calculateSpreadBps(data?.lighter ?? null, size, 'sell');
      
      // For HL: try precise first, but use merged for large orders ($1M+) to get better depth coverage
      // Precise has ~20 levels (~$1-4M depth), merged has ~80 levels (~$100M+ depth)
      const hlData = size >= 1_000_000 
        ? (data?.hyperliquid ?? data?.hyperliquid_precise ?? null)  // Prefer merged for large orders
        : (data?.hyperliquid_precise ?? data?.hyperliquid ?? null); // Prefer precise for small orders
      
      const hlBuySpread = calculateSpreadBps(hlData, size, 'buy');
      const hlSellSpread = calculateSpreadBps(hlData, size, 'sell');
      
      // Extended spread calculation
      const extendedBuySpread = calculateSpreadBps(data?.extended ?? null, size, 'buy');
      const extendedSellSpread = calculateSpreadBps(data?.extended ?? null, size, 'sell');
      
      // Pacifica spread calculation
      const pacificaBuySpread = calculateSpreadBps(data?.pacifica ?? null, size, 'buy');
      const pacificaSellSpread = calculateSpreadBps(data?.pacifica ?? null, size, 'sell');
      
      // EdgeX spread calculation
      const edgexBuySpread = calculateSpreadBps(data?.edgex ?? null, size, 'buy');
      const edgexSellSpread = calculateSpreadBps(data?.edgex ?? null, size, 'sell');
      
      // Paradex spread calculation
      const paradexBuySpread = calculateSpreadBps(data?.paradex ?? null, size, 'buy');
      const paradexSellSpread = calculateSpreadBps(data?.paradex ?? null, size, 'sell');
      
      // Binance spread calculation
      const binanceBuySpread = calculateSpreadBps(data?.binance ?? null, size, 'buy');
      const binanceSellSpread = calculateSpreadBps(data?.binance ?? null, size, 'sell');
      
      // Bybit spread calculation
      const bybitBuySpread = calculateSpreadBps(data?.bybit ?? null, size, 'buy');
      const bybitSellSpread = calculateSpreadBps(data?.bybit ?? null, size, 'sell');
      
      // Average of buy and sell spread
      const lighterAvgSpread = lighterBuySpread !== null && lighterSellSpread !== null
        ? (lighterBuySpread + lighterSellSpread) / 2
        : lighterBuySpread ?? lighterSellSpread;
      
      const hlAvgSpread = hlBuySpread !== null && hlSellSpread !== null
        ? (hlBuySpread + hlSellSpread) / 2
        : hlBuySpread ?? hlSellSpread;
      
      const extendedAvgSpread = extendedBuySpread !== null && extendedSellSpread !== null
        ? (extendedBuySpread + extendedSellSpread) / 2
        : extendedBuySpread ?? extendedSellSpread;
      
      const pacificaAvgSpread = pacificaBuySpread !== null && pacificaSellSpread !== null
        ? (pacificaBuySpread + pacificaSellSpread) / 2
        : pacificaBuySpread ?? pacificaSellSpread;
      
      const edgexAvgSpread = edgexBuySpread !== null && edgexSellSpread !== null
        ? (edgexBuySpread + edgexSellSpread) / 2
        : edgexBuySpread ?? edgexSellSpread;
      
      const paradexAvgSpread = paradexBuySpread !== null && paradexSellSpread !== null
        ? (paradexBuySpread + paradexSellSpread) / 2
        : paradexBuySpread ?? paradexSellSpread;
      
      const binanceAvgSpread = binanceBuySpread !== null && binanceSellSpread !== null
        ? (binanceBuySpread + binanceSellSpread) / 2
        : binanceBuySpread ?? binanceSellSpread;
      
      const bybitAvgSpread = bybitBuySpread !== null && bybitSellSpread !== null
        ? (bybitBuySpread + bybitSellSpread) / 2
        : bybitBuySpread ?? bybitSellSpread;
      
      return {
        size,
        lighter: {
          spread: lighterAvgSpread,
          total: lighterAvgSpread !== null ? lighterAvgSpread + lighterFeeRate : null,
        },
        hyperliquid: {
          spread: hlAvgSpread,
          total: hlAvgSpread !== null ? hlAvgSpread + hlFeeRate : null,
        },
        extended: {
          spread: extendedAvgSpread,
          total: extendedAvgSpread !== null ? extendedAvgSpread + extendedFeeRate : null,
        },
        pacifica: {
          spread: pacificaAvgSpread,
          total: pacificaAvgSpread !== null ? pacificaAvgSpread + pacificaFeeRate : null,
        },
        edgex: {
          spread: edgexAvgSpread,
          total: edgexAvgSpread !== null ? edgexAvgSpread + edgexFeeRate : null,
        },
        paradex: {
          spread: paradexAvgSpread,
          total: paradexAvgSpread !== null ? paradexAvgSpread + paradexFeeRate : null,
        },
        binance: {
          spread: binanceAvgSpread,
          total: binanceAvgSpread !== null ? binanceAvgSpread + binanceFeeRate : null,
        },
        bybit: {
          spread: bybitAvgSpread,
          total: bybitAvgSpread !== null ? bybitAvgSpread + bybitFeeRate : null,
        },
      };
    });
  }, [data, lighterFeeRate, hlFeeRate, extendedFeeRate, pacificaFeeRate, edgexFeeRate, paradexFeeRate, binanceFeeRate, bybitFeeRate]);
  
  // Calculate max depth for each exchange (for sorting)
  const maxDepths = useMemo(() => {
    const getMaxDepth = (depthData: DepthData | null | undefined): number => {
      if (!depthData) return 0;
      const maxBid = depthData.bids.length > 0 
        ? depthData.bids[depthData.bids.length - 1].cumulative_size 
        : 0;
      const maxAsk = depthData.asks.length > 0 
        ? depthData.asks[depthData.asks.length - 1].cumulative_size 
        : 0;
      return maxBid + maxAsk;
    };
    
    return {
      lighter: getMaxDepth(data?.lighter),
      hyperliquid: getMaxDepth(data?.hyperliquid),
      extended: getMaxDepth(data?.extended),
      pacifica: getMaxDepth(data?.pacifica),
      edgex: getMaxDepth(data?.edgex),
      paradex: getMaxDepth(data?.paradex),
      binance: getMaxDepth(data?.binance),
      bybit: getMaxDepth(data?.bybit),
    };
  }, [data]);

  // Create sorted exchange list (by depth, highest first)
  type ExchangeKey = 'lighter' | 'hyperliquid' | 'extended' | 'pacifica' | 'edgex' | 'paradex' | 'binance' | 'bybit';
  
  const sortedExchanges = useMemo(() => {
    const items: { key: ExchangeKey; name: string; colorClass: string; depth: number; visible: boolean; feeRate: number }[] = [
      { key: 'lighter', name: 'Lighter', colorClass: 'lighter', depth: maxDepths.lighter, visible: visibleExchanges.lighter, feeRate: lighterFeeRate },
      { key: 'hyperliquid', name: 'Hyperliquid', colorClass: 'hyperliquid', depth: maxDepths.hyperliquid, visible: visibleExchanges.hyperliquid, feeRate: hlFeeRate },
      { key: 'extended', name: 'Extended', colorClass: 'extended', depth: maxDepths.extended, visible: visibleExchanges.extended, feeRate: extendedFeeRate },
      { key: 'pacifica', name: 'Pacifica', colorClass: 'pacifica', depth: maxDepths.pacifica, visible: visibleExchanges.pacifica, feeRate: pacificaFeeRate },
      { key: 'edgex', name: 'EdgeX', colorClass: 'edgex', depth: maxDepths.edgex, visible: visibleExchanges.edgex, feeRate: edgexFeeRate },
      { key: 'paradex', name: 'Paradex', colorClass: 'paradex', depth: maxDepths.paradex, visible: visibleExchanges.paradex, feeRate: paradexFeeRate },
      { key: 'binance', name: 'Binance', colorClass: 'binance', depth: maxDepths.binance, visible: visibleExchanges.binance, feeRate: binanceFeeRate },
      { key: 'bybit', name: 'Bybit', colorClass: 'bybit', depth: maxDepths.bybit, visible: visibleExchanges.bybit, feeRate: bybitFeeRate },
    ];
    
    return items
      .filter(item => item.visible)
      .sort((a, b) => b.depth - a.depth);
  }, [maxDepths, visibleExchanges, lighterFeeRate, hlFeeRate, extendedFeeRate, pacificaFeeRate, edgexFeeRate, paradexFeeRate, binanceFeeRate, bybitFeeRate]);

  // Prepare chart data for the selected size
  // Must be before early return to satisfy Rules of Hooks
  const chartData = useMemo(() => {
    const selectedSpread = spreads[chartSizeIndex];
    if (!selectedSpread) return [];

    return sortedExchanges
      .map(exchange => {
        const spreadData = selectedSpread[exchange.key];
        return {
          exchange: exchange.name,
          cost: spreadData.total,
          isMissing: spreadData.total === null,
        };
      })
      .sort((a, b) => {
        // Sort by cost ascending, but put missing values at the end
        if (a.isMissing && b.isMissing) return 0;
        if (a.isMissing) return 1;
        if (b.isMissing) return -1;
        return (a.cost ?? 0) - (b.cost ?? 0);
      });
  }, [spreads, chartSizeIndex, sortedExchanges]);
  
  if (!data) return null;

  // Custom tooltip for the chart
  const CustomTooltip = ({ active, payload }: any) => {
    if (active && payload && payload.length) {
      const data = payload[0].payload;
      return (
        <div className="bg-[var(--bg-secondary)] border border-[var(--border-color)] rounded px-3 py-2 shadow-lg">
          <p className="text-[var(--text-primary)] font-medium mb-1">
            {data.exchange}
          </p>
          <p className="text-[var(--text-muted)] text-sm">
            {data.isMissing ? '—' : `${data.cost.toFixed(1)} bps`}
          </p>
        </div>
      );
    }
    return null;
  };
  
  return (
    <div className="mt-6">
      {/* View Toggle */}
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-base sm:text-lg font-semibold text-[var(--text-primary)]">
          Execution Costs
        </h2>
        <div className="flex gap-2">
          <button
            onClick={() => setViewMode('cards')}
            className={`px-3 py-1.5 text-xs sm:text-sm rounded transition-all ${
              viewMode === 'cards'
                ? 'bg-[var(--bg-secondary)] text-[var(--text-primary)] border border-[var(--text-muted)]'
                : 'text-[var(--text-muted)] border border-[var(--border-color)] hover:border-[var(--text-muted)]'
            }`}
          >
            Cards
          </button>
          <button
            onClick={() => setViewMode('chart')}
            className={`px-3 py-1.5 text-xs sm:text-sm rounded transition-all ${
              viewMode === 'chart'
                ? 'bg-[var(--bg-secondary)] text-[var(--text-primary)] border border-[var(--text-muted)]'
                : 'text-[var(--text-muted)] border border-[var(--border-color)] hover:border-[var(--text-muted)]'
            }`}
          >
            Chart
          </button>
        </div>
      </div>

      {/* Fee Selectors */}
      <div className="flex flex-col sm:flex-row sm:flex-wrap items-start sm:items-center gap-3 sm:gap-6 mb-4">
        {/* Lighter Fee Selector */}
        {visibleExchanges.lighter && (
          <div className="flex flex-col sm:flex-row sm:items-center gap-2 sm:gap-3">
            <span className="text-xs sm:text-sm text-lighter-400 font-medium">Lighter Fees:</span>
            <div className="flex gap-1">
              <button
                onClick={() => setLighterFee('free')}
                className={`px-3 py-1 text-xs rounded transition-all ${
                  lighterFee === 'free'
                    ? 'bg-lighter-500/10 text-lighter-400 border border-lighter-500/50'
                    : 'text-[var(--text-muted)] border border-[var(--border-color)] hover:border-[var(--text-muted)]'
                }`}
              >
                Free
              </button>
              <button
                onClick={() => setLighterFee('premium')}
                className={`px-3 py-1 text-xs rounded transition-all ${
                  lighterFee === 'premium'
                    ? 'bg-lighter-500/10 text-lighter-400 border border-lighter-500/50'
                    : 'text-[var(--text-muted)] border border-[var(--border-color)] hover:border-[var(--text-muted)]'
                }`}
              >
                Premium (2bps)
              </button>
            </div>
          </div>
        )}
        
        {/* Hyperliquid Fee Selector */}
        {visibleExchanges.hyperliquid && (
          <div className="flex flex-col sm:flex-row sm:items-center gap-2 sm:gap-3">
            <span className="text-xs sm:text-sm text-hyperliquid-400 font-medium">Hyperliquid Fees:</span>
            <div className="flex gap-1 items-center">
              <button
                onClick={() => setHlFeeType('standard')}
                className={`px-3 py-1 text-xs rounded transition-all ${
                  hlFeeType === 'standard'
                    ? 'bg-hyperliquid-500/10 text-hyperliquid-400 border border-hyperliquid-500/50'
                    : 'text-[var(--text-muted)] border border-[var(--border-color)] hover:border-[var(--text-muted)]'
                }`}
              >
                Standard (4.5bps)
              </button>
              <button
                onClick={() => setHlFeeType('custom')}
                className={`px-3 py-1 text-xs rounded transition-all ${
                  hlFeeType === 'custom'
                    ? 'bg-hyperliquid-500/10 text-hyperliquid-400 border border-hyperliquid-500/50'
                    : 'text-[var(--text-muted)] border border-[var(--border-color)] hover:border-[var(--text-muted)]'
                }`}
              >
                Custom
              </button>
              {hlFeeType === 'custom' && (
                <div className="flex items-center gap-1 ml-1">
                  <input
                    type="number"
                    value={hlCustomFee}
                    onChange={(e) => setHlCustomFee(e.target.value)}
                    className="w-16 px-2 py-1 text-xs bg-[var(--bg-secondary)] border border-[var(--border-color)] rounded text-[var(--text-primary)] focus:outline-none focus:border-hyperliquid-500"
                    step="0.1"
                    min="0"
                  />
                  <span className="text-xs text-[var(--text-muted)]">bps</span>
                </div>
              )}
            </div>
          </div>
        )}
        
        {/* Extended Fee Selector */}
        {visibleExchanges.extended && (
          <div className="flex flex-col sm:flex-row sm:items-center gap-2 sm:gap-3">
            <span className="text-xs sm:text-sm text-extended-400 font-medium">Extended Fees:</span>
            <div className="flex gap-1 items-center">
              <button
                onClick={() => setExtendedFeeType('standard')}
                className={`px-3 py-1 text-xs rounded transition-all ${
                  extendedFeeType === 'standard'
                    ? 'bg-extended-500/10 text-extended-400 border border-extended-500/50'
                    : 'text-[var(--text-muted)] border border-[var(--border-color)] hover:border-[var(--text-muted)]'
                }`}
              >
                Standard (2.5bps)
              </button>
              <button
                onClick={() => setExtendedFeeType('custom')}
                className={`px-3 py-1 text-xs rounded transition-all ${
                  extendedFeeType === 'custom'
                    ? 'bg-extended-500/10 text-extended-400 border border-extended-500/50'
                    : 'text-[var(--text-muted)] border border-[var(--border-color)] hover:border-[var(--text-muted)]'
                }`}
              >
                Custom
              </button>
              {extendedFeeType === 'custom' && (
                <div className="flex items-center gap-1 ml-1">
                  <input
                    type="number"
                    value={extendedCustomFee}
                    onChange={(e) => setExtendedCustomFee(e.target.value)}
                    className="w-16 px-2 py-1 text-xs bg-[var(--bg-secondary)] border border-[var(--border-color)] rounded text-[var(--text-primary)] focus:outline-none focus:border-extended-500"
                    step="0.1"
                    min="0"
                  />
                  <span className="text-xs text-[var(--text-muted)]">bps</span>
                </div>
              )}
            </div>
          </div>
        )}
        
        {/* Pacifica Fee Selector */}
        {visibleExchanges.pacifica && (
          <div className="flex flex-col sm:flex-row sm:items-center gap-2 sm:gap-3">
            <span className="text-xs sm:text-sm text-pacifica-400 font-medium">Pacifica Fees:</span>
            <div className="flex gap-1 items-center">
              <button
                onClick={() => setPacificaFeeType('standard')}
                className={`px-3 py-1 text-xs rounded transition-all ${
                  pacificaFeeType === 'standard'
                    ? 'bg-pacifica-500/10 text-pacifica-400 border border-pacifica-500/50'
                    : 'text-[var(--text-muted)] border border-[var(--border-color)] hover:border-[var(--text-muted)]'
                }`}
              >
                Standard (4bps)
              </button>
              <button
                onClick={() => setPacificaFeeType('custom')}
                className={`px-3 py-1 text-xs rounded transition-all ${
                  pacificaFeeType === 'custom'
                    ? 'bg-pacifica-500/10 text-pacifica-400 border border-pacifica-500/50'
                    : 'text-[var(--text-muted)] border border-[var(--border-color)] hover:border-[var(--text-muted)]'
                }`}
              >
                Custom
              </button>
              {pacificaFeeType === 'custom' && (
                <div className="flex items-center gap-1 ml-1">
                  <input
                    type="number"
                    value={pacificaCustomFee}
                    onChange={(e) => setPacificaCustomFee(e.target.value)}
                    className="w-16 px-2 py-1 text-xs bg-[var(--bg-secondary)] border border-[var(--border-color)] rounded text-[var(--text-primary)] focus:outline-none focus:border-pacifica-500"
                    step="0.1"
                    min="0"
                  />
                  <span className="text-xs text-[var(--text-muted)]">bps</span>
                </div>
              )}
            </div>
          </div>
        )}
        
        {/* EdgeX Fee Selector */}
        {visibleExchanges.edgex && (
          <div className="flex flex-col sm:flex-row sm:items-center gap-2 sm:gap-3">
            <span className="text-xs sm:text-sm text-edgex-400 font-medium">EdgeX Fees:</span>
            <div className="flex gap-1 items-center">
              <button
                onClick={() => setEdgexFeeType('standard')}
                className={`px-3 py-1 text-xs rounded transition-all ${
                  edgexFeeType === 'standard'
                    ? 'bg-edgex-500/10 text-edgex-400 border border-edgex-500/50'
                    : 'text-[var(--text-muted)] border border-[var(--border-color)] hover:border-[var(--text-muted)]'
                }`}
              >
                Standard (3.8bps)
              </button>
              <button
                onClick={() => setEdgexFeeType('custom')}
                className={`px-3 py-1 text-xs rounded transition-all ${
                  edgexFeeType === 'custom'
                    ? 'bg-edgex-500/10 text-edgex-400 border border-edgex-500/50'
                    : 'text-[var(--text-muted)] border border-[var(--border-color)] hover:border-[var(--text-muted)]'
                }`}
              >
                Custom
              </button>
              {edgexFeeType === 'custom' && (
                <div className="flex items-center gap-1 ml-1">
                  <input
                    type="number"
                    value={edgexCustomFee}
                    onChange={(e) => setEdgexCustomFee(e.target.value)}
                    className="w-16 px-2 py-1 text-xs bg-[var(--bg-secondary)] border border-[var(--border-color)] rounded text-[var(--text-primary)] focus:outline-none focus:border-edgex-500"
                    step="0.1"
                    min="0"
                  />
                  <span className="text-xs text-[var(--text-muted)]">bps</span>
                </div>
              )}
            </div>
          </div>
        )}
        
        {/* Paradex Fee Selector */}
        {visibleExchanges.paradex && (
          <div className="flex flex-col sm:flex-row sm:items-center gap-2 sm:gap-3">
            <span className="text-xs sm:text-sm text-paradex-400 font-medium">Paradex Fees:</span>
            <div className="flex gap-1 items-center">
              <button
                onClick={() => setParadexFeeType('standard')}
                className={`px-3 py-1 text-xs rounded transition-all ${
                  paradexFeeType === 'standard'
                    ? 'bg-paradex-500/10 text-paradex-400 border border-paradex-500/50'
                    : 'text-[var(--text-muted)] border border-[var(--border-color)] hover:border-[var(--text-muted)]'
                }`}
              >
                Standard (2bps)
              </button>
              <button
                onClick={() => setParadexFeeType('custom')}
                className={`px-3 py-1 text-xs rounded transition-all ${
                  paradexFeeType === 'custom'
                    ? 'bg-paradex-500/10 text-paradex-400 border border-paradex-500/50'
                    : 'text-[var(--text-muted)] border border-[var(--border-color)] hover:border-[var(--text-muted)]'
                }`}
              >
                Custom
              </button>
              {paradexFeeType === 'custom' && (
                <div className="flex items-center gap-1 ml-1">
                  <input
                    type="number"
                    value={paradexCustomFee}
                    onChange={(e) => setParadexCustomFee(e.target.value)}
                    className="w-16 px-2 py-1 text-xs bg-[var(--bg-secondary)] border border-[var(--border-color)] rounded text-[var(--text-primary)] focus:outline-none focus:border-paradex-500"
                    step="0.1"
                    min="0"
                  />
                  <span className="text-xs text-[var(--text-muted)]">bps</span>
                </div>
              )}
            </div>
          </div>
        )}
        
        {/* Binance Fee Selector */}
        {visibleExchanges.binance && (
          <div className="flex flex-col sm:flex-row sm:items-center gap-2 sm:gap-3">
            <span className="text-xs sm:text-sm text-binance-400 font-medium">Binance Fees:</span>
            <div className="flex gap-1 items-center">
              <button
                onClick={() => setBinanceFeeType('standard')}
                className={`px-3 py-1 text-xs rounded transition-all ${
                  binanceFeeType === 'standard'
                    ? 'bg-binance-500/10 text-binance-400 border border-binance-500/50'
                    : 'text-[var(--text-muted)] border border-[var(--border-color)] hover:border-[var(--text-muted)]'
                }`}
              >
                Standard (5bps)
              </button>
              <button
                onClick={() => setBinanceFeeType('custom')}
                className={`px-3 py-1 text-xs rounded transition-all ${
                  binanceFeeType === 'custom'
                    ? 'bg-binance-500/10 text-binance-400 border border-binance-500/50'
                    : 'text-[var(--text-muted)] border border-[var(--border-color)] hover:border-[var(--text-muted)]'
                }`}
              >
                Custom
              </button>
              {binanceFeeType === 'custom' && (
                <div className="flex items-center gap-1 ml-1">
                  <input
                    type="number"
                    value={binanceCustomFee}
                    onChange={(e) => setBinanceCustomFee(e.target.value)}
                    className="w-16 px-2 py-1 text-xs bg-[var(--bg-secondary)] border border-[var(--border-color)] rounded text-[var(--text-primary)] focus:outline-none focus:border-binance-500"
                    step="0.1"
                    min="0"
                  />
                  <span className="text-xs text-[var(--text-muted)]">bps</span>
                </div>
              )}
            </div>
          </div>
        )}
        
        {/* Bybit Fee Selector */}
        {visibleExchanges.bybit && (
          <div className="flex flex-col sm:flex-row sm:items-center gap-2 sm:gap-3">
            <span className="text-xs sm:text-sm text-bybit-400 font-medium">Bybit Fees:</span>
            <div className="flex gap-1 items-center">
              <button
                onClick={() => setBybitFeeType('standard')}
                className={`px-3 py-1 text-xs rounded transition-all ${
                  bybitFeeType === 'standard'
                    ? 'bg-bybit-500/10 text-bybit-400 border border-bybit-500/50'
                    : 'text-[var(--text-muted)] border border-[var(--border-color)] hover:border-[var(--text-muted)]'
                }`}
              >
                Standard (5.5bps)
              </button>
              <button
                onClick={() => setBybitFeeType('custom')}
                className={`px-3 py-1 text-xs rounded transition-all ${
                  bybitFeeType === 'custom'
                    ? 'bg-bybit-500/10 text-bybit-400 border border-bybit-500/50'
                    : 'text-[var(--text-muted)] border border-[var(--border-color)] hover:border-[var(--text-muted)]'
                }`}
              >
                Custom
              </button>
              {bybitFeeType === 'custom' && (
                <div className="flex items-center gap-1 ml-1">
                  <input
                    type="number"
                    value={bybitCustomFee}
                    onChange={(e) => setBybitCustomFee(e.target.value)}
                    className="w-16 px-2 py-1 text-xs bg-[var(--bg-secondary)] border border-[var(--border-color)] rounded text-[var(--text-primary)] focus:outline-none focus:border-bybit-500"
                    step="0.1"
                    min="0"
                  />
                  <span className="text-xs text-[var(--text-muted)]">bps</span>
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Chart View */}
      {viewMode === 'chart' && (
        <div className="glass-panel p-4 sm:p-6">
          {/* Chart Header with Market and Size Toggle */}
          <div className="mb-4 sm:mb-6">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 sm:gap-4 mb-3">
              <div>
                <h3 className="text-sm sm:text-base font-semibold text-[var(--text-primary)]">
                  {selectedMarket || 'Select Market'} • {ORDER_SIZE_LABELS[chartSizeIndex]}
                </h3>
              </div>
              {/* Size Toggle */}
              <div className="flex gap-1 bg-[var(--bg-secondary)] p-1 rounded">
                {ORDER_SIZE_LABELS.map((label, index) => (
                  <button
                    key={label}
                    onClick={() => setChartSizeIndex(index)}
                    className={`px-2 sm:px-3 py-1 text-xs sm:text-sm font-medium rounded transition-all ${
                      chartSizeIndex === index
                        ? 'bg-[var(--bg-tertiary)] text-[var(--text-primary)]'
                        : 'text-[var(--text-muted)] hover:text-[var(--text-secondary)]'
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* Bar Chart */}
          <div className="w-full" style={{ height: '400px' }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={chartData}
                layout="vertical"
                margin={{ top: 20, right: 30, left: 20, bottom: 20 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border-color)" />
                <XAxis
                  type="number"
                  stroke="var(--text-muted)"
                  tick={{ fill: 'var(--text-secondary)', fontSize: 12 }}
                  tickFormatter={(value) => `${value.toFixed(1)} bps`}
                />
                <YAxis
                  type="category"
                  dataKey="exchange"
                  stroke="var(--text-muted)"
                  tick={{ fill: 'var(--text-secondary)', fontSize: 12 }}
                  width={100}
                />
                <Tooltip content={<CustomTooltip />} />
                <Bar
                  dataKey="cost"
                  radius={[0, 4, 4, 0]}
                  isAnimationActive={true}
                  animationDuration={500}
                  animationEasing="ease-in-out"
                >
                  {chartData.map((entry, index) => (
                    <Cell
                      key={`cell-${index}`}
                      fill={entry.isMissing ? 'var(--text-muted)' : (exchangeColors[entry.exchange] || '#3b82f6')}
                      opacity={entry.isMissing ? 0.3 : 1}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}
      
      {/* Spread Cost Cards */}
      {viewMode === 'cards' && (
      <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-3 sm:gap-4">
        {spreads.map((spread, index) => {
          // Sort exchanges by lowest execution cost for this specific order size
          const sortedByExecutionCost = [...sortedExchanges].sort((a, b) => {
            const costA = spread[a.key].total;
            const costB = spread[b.key].total;
            // Put null values (no data) at the end
            if (costA === null && costB === null) return 0;
            if (costA === null) return 1;
            if (costB === null) return -1;
            return costA - costB; // Lowest cost first
          });
          
          return (
            <div key={spread.size} className="glass-panel p-3 sm:p-4">
              <div className="text-xs sm:text-sm font-medium text-[var(--text-primary)] mb-3 flex items-center gap-1.5">
                <span>{ORDER_SIZE_LABELS[index]} Taker</span>
                <div className="relative group">
                  <svg
                    className="w-3.5 h-3.5 text-[var(--text-muted)] cursor-help"
                    fill="none"
                    viewBox="0 0 24 24"
                    stroke="currentColor"
                  >
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth={2}
                      d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
                    />
                  </svg>
                  <div className="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 px-3 py-2 bg-[var(--bg-secondary)] border border-[var(--border-color)] rounded text-xs text-[var(--text-primary)] opacity-0 invisible group-hover:opacity-100 group-hover:visible transition-all duration-200 pointer-events-none z-50 shadow-lg w-[280px] sm:w-80 whitespace-normal">
                    Execution costs are calculated as the average of buy and sell spreads. Buy orders use ask liquidity, sell orders use bid liquidity. The displayed cost is the average of both sides.
                    <span className="absolute top-full left-1/2 -translate-x-1/2 -mt-1 border-4 border-transparent border-t-[var(--border-color)]"></span>
                  </div>
                </div>
              </div>
              
              {sortedByExecutionCost.map((exchange, exchangeIndex) => {
                const spreadData = spread[exchange.key];
                const isLast = exchangeIndex === sortedByExecutionCost.length - 1;
                
                return (
                  <div key={exchange.key} className={isLast ? '' : 'mb-2'}>
                    <div className="flex items-center justify-between">
                      <span className={`text-[10px] sm:text-xs text-${exchange.colorClass}-400`}>{exchange.name}</span>
                      <span className="text-[10px] sm:text-xs text-[var(--text-muted)]">
                        {spreadData.spread === null ? '—' : `${formatBps(spreadData.spread)} + ${exchange.feeRate} bps`}
                      </span>
                    </div>
                    <div className="flex items-center justify-between mt-1">
                      <span className={`text-xs sm:text-sm font-semibold text-${exchange.colorClass}-400`}>
                        {spreadData.total === null ? (
                          <InsufficientLiquidityDisplay />
                        ) : (
                          `${formatBps(spreadData.total)} bps`
                        )}
                      </span>
                      <span className="text-[10px] sm:text-xs text-[var(--text-muted)]">
                        ≈ {formatTotalCost(spread.size, spreadData.total)}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          );
        })}
      </div>
      )}
    </div>
  );
}
