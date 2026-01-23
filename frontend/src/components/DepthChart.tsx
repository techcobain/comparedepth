import { useMemo, useState, useEffect } from 'react';
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
  Label,
} from 'recharts';
import type { ExchangeDepthResponse, ChartDataPoint, DepthData } from '../types';
import type { VisibleExchanges } from '../App';

interface DepthChartProps {
  data: ExchangeDepthResponse | null;
  loading: boolean;
  visibleExchanges: VisibleExchanges;
  maxPctDeviation: number;
  onChartVisibilityChange?: (isOpen: boolean) => void;
}

// Colors (saturated for better visibility while maintaining cohesion)
const LIGHTER_COLOR = '#4a6a9a';
const HL_COLOR = '#5aad69';
const EXTENDED_COLOR = '#3a6b4a';
const PACIFICA_COLOR = '#5aa5d4';
const EDGEX_COLOR = '#6a6a6a';
const PARADEX_COLOR = '#9a7aa5';
const BINANCE_COLOR = '#9a8a4a';
const BYBIT_COLOR = '#9a7a5a';

/**
 * Process depth data into continuous cumulative depth points.
 * For each price % point, we carry forward the cumulative depth from the nearest price level.
 */
function processDepthData(
  lighter: DepthData | null,
  hyperliquid: DepthData | null,
  extended: DepthData | null,
  pacifica: DepthData | null,
  edgex: DepthData | null,
  paradex: DepthData | null,
  binance: DepthData | null,
  bybit: DepthData | null,
  visibleExchanges: VisibleExchanges,
  maxPct: number
): ChartDataPoint[] {
  const showLighter = visibleExchanges.lighter && lighter;
  const showHL = visibleExchanges.hyperliquid && hyperliquid;
  const showExtended = visibleExchanges.extended && extended;
  const showPacifica = visibleExchanges.pacifica && pacifica;
  const showEdgex = visibleExchanges.edgex && edgex;
  const showParadex = visibleExchanges.paradex && paradex;
  const showBinance = visibleExchanges.binance && binance;
  const showBybit = visibleExchanges.bybit && bybit;

  if (!showLighter && !showHL && !showExtended && !showPacifica && !showEdgex && !showParadex && !showBinance && !showBybit) return [];

  // Collect all unique price percentages and sort them
  const allPcts = new Set<number>();
  
  if (showLighter) {
    lighter.bids.forEach(p => { if (Math.abs(p.price_pct) <= maxPct) allPcts.add(p.price_pct); });
    lighter.asks.forEach(p => { if (Math.abs(p.price_pct) <= maxPct) allPcts.add(p.price_pct); });
  }
  if (showHL) {
    hyperliquid.bids.forEach(p => { if (Math.abs(p.price_pct) <= maxPct) allPcts.add(p.price_pct); });
    hyperliquid.asks.forEach(p => { if (Math.abs(p.price_pct) <= maxPct) allPcts.add(p.price_pct); });
  }
  if (showExtended) {
    extended.bids.forEach(p => { if (Math.abs(p.price_pct) <= maxPct) allPcts.add(p.price_pct); });
    extended.asks.forEach(p => { if (Math.abs(p.price_pct) <= maxPct) allPcts.add(p.price_pct); });
  }
  if (showPacifica) {
    pacifica.bids.forEach(p => { if (Math.abs(p.price_pct) <= maxPct) allPcts.add(p.price_pct); });
    pacifica.asks.forEach(p => { if (Math.abs(p.price_pct) <= maxPct) allPcts.add(p.price_pct); });
  }
  if (showEdgex) {
    edgex.bids.forEach(p => { if (Math.abs(p.price_pct) <= maxPct) allPcts.add(p.price_pct); });
    edgex.asks.forEach(p => { if (Math.abs(p.price_pct) <= maxPct) allPcts.add(p.price_pct); });
  }
  if (showParadex) {
    paradex.bids.forEach(p => { if (Math.abs(p.price_pct) <= maxPct) allPcts.add(p.price_pct); });
    paradex.asks.forEach(p => { if (Math.abs(p.price_pct) <= maxPct) allPcts.add(p.price_pct); });
  }
  if (showBinance) {
    binance.bids.forEach(p => { if (Math.abs(p.price_pct) <= maxPct) allPcts.add(p.price_pct); });
    binance.asks.forEach(p => { if (Math.abs(p.price_pct) <= maxPct) allPcts.add(p.price_pct); });
  }
  if (showBybit) {
    bybit.bids.forEach(p => { if (Math.abs(p.price_pct) <= maxPct) allPcts.add(p.price_pct); });
    bybit.asks.forEach(p => { if (Math.abs(p.price_pct) <= maxPct) allPcts.add(p.price_pct); });
  }

  // Add boundary points
  allPcts.add(-maxPct);
  allPcts.add(0);
  allPcts.add(maxPct);

  const sortedPcts = Array.from(allPcts).sort((a, b) => a - b);

  // Helper: get cumulative depth at a given % by finding the nearest level
  const getCumulativeAtPct = (
    data: DepthData,
    pct: number,
    side: 'bid' | 'ask'
  ): number => {
    const levels = side === 'bid' ? data.bids : data.asks;
    
    if (side === 'bid') {
      // For bids (negative %), we want cumulative from 0 going left (more negative)
      // At pct X, cumulative = sum of all sizes where price_pct >= X (closer to mid or at X)
      let cumulative = 0;
      for (const level of levels) {
        if (level.price_pct >= pct && level.price_pct <= 0) {
          cumulative = Math.max(cumulative, level.cumulative_size);
        }
      }
      // If pct is more negative than our deepest bid, use the max cumulative
      const minBidPct = Math.min(...levels.map(l => l.price_pct));
      if (pct <= minBidPct && levels.length > 0) {
        cumulative = Math.max(...levels.map(l => l.cumulative_size));
      }
      return cumulative;
    } else {
      // For asks (positive %), cumulative from 0 going right (more positive)
      // At pct X, cumulative = sum of all sizes where price_pct <= X
      let cumulative = 0;
      for (const level of levels) {
        if (level.price_pct <= pct && level.price_pct >= 0) {
          cumulative = Math.max(cumulative, level.cumulative_size);
        }
      }
      // If pct is beyond our deepest ask, use the max cumulative
      const maxAskPct = Math.max(...levels.map(l => l.price_pct));
      if (pct >= maxAskPct && levels.length > 0) {
        cumulative = Math.max(...levels.map(l => l.cumulative_size));
      }
      return cumulative;
    }
  };

  // Build chart data
  const chartData: ChartDataPoint[] = sortedPcts.map(pct => {
    const point: ChartDataPoint = { pricePct: pct };
    
    if (showLighter) {
      if (pct < 0) {
        point.lighterBid = getCumulativeAtPct(lighter, pct, 'bid');
      } else if (pct > 0) {
        point.lighterAsk = getCumulativeAtPct(lighter, pct, 'ask');
      } else {
        // At mid (0), both are 0
        point.lighterBid = 0;
        point.lighterAsk = 0;
      }
    }
    
    if (showHL) {
      if (pct < 0) {
        point.hyperliquidBid = getCumulativeAtPct(hyperliquid, pct, 'bid');
      } else if (pct > 0) {
        point.hyperliquidAsk = getCumulativeAtPct(hyperliquid, pct, 'ask');
      } else {
        point.hyperliquidBid = 0;
        point.hyperliquidAsk = 0;
      }
    }
    
    if (showExtended) {
      if (pct < 0) {
        point.extendedBid = getCumulativeAtPct(extended, pct, 'bid');
      } else if (pct > 0) {
        point.extendedAsk = getCumulativeAtPct(extended, pct, 'ask');
      } else {
        point.extendedBid = 0;
        point.extendedAsk = 0;
      }
    }
    
    if (showPacifica) {
      if (pct < 0) {
        point.pacificaBid = getCumulativeAtPct(pacifica, pct, 'bid');
      } else if (pct > 0) {
        point.pacificaAsk = getCumulativeAtPct(pacifica, pct, 'ask');
      } else {
        point.pacificaBid = 0;
        point.pacificaAsk = 0;
      }
    }
    
    if (showEdgex) {
      if (pct < 0) {
        point.edgexBid = getCumulativeAtPct(edgex, pct, 'bid');
      } else if (pct > 0) {
        point.edgexAsk = getCumulativeAtPct(edgex, pct, 'ask');
      } else {
        point.edgexBid = 0;
        point.edgexAsk = 0;
      }
    }
    
    if (showParadex) {
      if (pct < 0) {
        point.paradexBid = getCumulativeAtPct(paradex, pct, 'bid');
      } else if (pct > 0) {
        point.paradexAsk = getCumulativeAtPct(paradex, pct, 'ask');
      } else {
        point.paradexBid = 0;
        point.paradexAsk = 0;
      }
    }
    
    if (showBinance) {
      if (pct < 0) {
        point.binanceBid = getCumulativeAtPct(binance, pct, 'bid');
      } else if (pct > 0) {
        point.binanceAsk = getCumulativeAtPct(binance, pct, 'ask');
      } else {
        point.binanceBid = 0;
        point.binanceAsk = 0;
      }
    }
    
    if (showBybit) {
      if (pct < 0) {
        point.bybitBid = getCumulativeAtPct(bybit, pct, 'bid');
      } else if (pct > 0) {
        point.bybitAsk = getCumulativeAtPct(bybit, pct, 'ask');
      } else {
        point.bybitBid = 0;
        point.bybitAsk = 0;
      }
    }
    
    return point;
  });

  return chartData;
}

function formatUSD(value: number): string {
  if (value >= 1000000) {
    return `$${(value / 1000000).toFixed(1)}M`;
  }
  if (value >= 1000) {
    return `$${(value / 1000).toFixed(0)}K`;
  }
  return `$${value.toFixed(0)}`;
}

/**
 * Generate clean x-axis tick values based on max deviation.
 * Returns evenly spaced ticks including 0, with ~9-11 total ticks.
 */
function generateXTicks(maxPct: number): number[] {
  // Choose a nice interval based on the range - aim for ~9-11 ticks total
  let interval: number;
  if (maxPct <= 0.1) interval = 0.02;
  else if (maxPct <= 0.2) interval = 0.05;
  else if (maxPct <= 0.5) interval = 0.1;
  else if (maxPct <= 1) interval = 0.2;
  else if (maxPct <= 2) interval = 0.5;
  else if (maxPct <= 5) interval = 1;
  else interval = 2.5;
  
  const ticks: number[] = [0];
  for (let i = interval; i <= maxPct + 0.001; i += interval) {
    ticks.push(parseFloat(i.toFixed(2)));
    ticks.push(parseFloat((-i).toFixed(2)));
  }
  
  return ticks.sort((a, b) => a - b);
}

interface CustomTooltipProps {
  active?: boolean;
  payload?: Array<{
    name: string;
    value: number;
    color: string;
  }>;
  label?: number;
}

function CustomTooltip({ active, payload, label }: CustomTooltipProps) {
  if (!active || !payload || payload.length === 0) return null;

  const isNegative = (label || 0) < 0;
  const side = isNegative ? 'Bid' : 'Ask';

  return (
    <div className="glass-panel p-3 shadow-xl">
      <div className="text-sm text-[var(--text-muted)] mb-2">
        {label?.toFixed(2)}% from mid ({side} side)
      </div>
      {payload
        .filter(entry => entry.value !== undefined && entry.value !== null && entry.value > 0)
        .map((entry, index) => (
          <div key={index} className="flex items-center gap-2 text-sm">
            <div
              className="w-3 h-3 rounded"
              style={{ backgroundColor: entry.color }}
            />
            <span className="text-[var(--text-secondary)]">
              {entry.name.replace(/ Bid| Ask/, '')}:
            </span>
            <span className="font-medium">{formatUSD(entry.value)}</span>
          </div>
        ))}
    </div>
  );
}

export function DepthChart({ data, loading, visibleExchanges, maxPctDeviation, onChartVisibilityChange }: DepthChartProps) {
  const [showChart, setShowChart] = useState(false);
  const [showWarning, setShowWarning] = useState(false);
  
  // Notify parent when chart visibility changes
  useEffect(() => {
    onChartVisibilityChange?.(showChart);
  }, [showChart, onChartVisibilityChange]);

  // Only process chart data when chart is visible to save RAM
  const chartData = useMemo(() => {
    if (!showChart || !data) return [];
    return processDepthData(data.lighter, data.hyperliquid, data.extended, data.pacifica, data.edgex, data.paradex, data.binance, data.bybit, visibleExchanges, maxPctDeviation);
  }, [data, visibleExchanges, maxPctDeviation, showChart]);

  // Calculate max Y value for consistent axis scaling
  const maxYValue = useMemo(() => {
    if (chartData.length === 0) return 1000000;
    
    let max = 0;
    for (const point of chartData) {
      if (point.lighterBid !== undefined) max = Math.max(max, point.lighterBid);
      if (point.lighterAsk !== undefined) max = Math.max(max, point.lighterAsk);
      if (point.hyperliquidBid !== undefined) max = Math.max(max, point.hyperliquidBid);
      if (point.hyperliquidAsk !== undefined) max = Math.max(max, point.hyperliquidAsk);
      if (point.extendedBid !== undefined) max = Math.max(max, point.extendedBid);
      if (point.extendedAsk !== undefined) max = Math.max(max, point.extendedAsk);
      if (point.pacificaBid !== undefined) max = Math.max(max, point.pacificaBid);
      if (point.pacificaAsk !== undefined) max = Math.max(max, point.pacificaAsk);
      if (point.edgexBid !== undefined) max = Math.max(max, point.edgexBid);
      if (point.edgexAsk !== undefined) max = Math.max(max, point.edgexAsk);
      if (point.paradexBid !== undefined) max = Math.max(max, point.paradexBid);
      if (point.paradexAsk !== undefined) max = Math.max(max, point.paradexAsk);
      if (point.binanceBid !== undefined) max = Math.max(max, point.binanceBid);
      if (point.binanceAsk !== undefined) max = Math.max(max, point.binanceAsk);
      if (point.bybitBid !== undefined) max = Math.max(max, point.bybitBid);
      if (point.bybitAsk !== undefined) max = Math.max(max, point.bybitAsk);
    }
    
    // Add 10% padding
    return max * 1.1;
  }, [chartData]);

  // Calculate average mid price across all visible exchanges
  const avgMidPrice = useMemo(() => {
    const prices: number[] = [];
    
    if (visibleExchanges.lighter && data?.lighter?.mid_price) {
      prices.push(data.lighter.mid_price);
    }
    if (visibleExchanges.hyperliquid && data?.hyperliquid?.mid_price) {
      prices.push(data.hyperliquid.mid_price);
    }
    if (visibleExchanges.extended && data?.extended?.mid_price) {
      prices.push(data.extended.mid_price);
    }
    if (visibleExchanges.pacifica && data?.pacifica?.mid_price) {
      prices.push(data.pacifica.mid_price);
    }
    if (visibleExchanges.edgex && data?.edgex?.mid_price) {
      prices.push(data.edgex.mid_price);
    }
    if (visibleExchanges.paradex && data?.paradex?.mid_price) {
      prices.push(data.paradex.mid_price);
    }
    if (visibleExchanges.binance && data?.binance?.mid_price) {
      prices.push(data.binance.mid_price);
    }
    if (visibleExchanges.bybit && data?.bybit?.mid_price) {
      prices.push(data.bybit.mid_price);
    }
    
    if (prices.length === 0) return 0;
    return prices.reduce((sum, p) => sum + p, 0) / prices.length;
  }, [data, visibleExchanges]);

  const anyVisible = visibleExchanges.lighter || visibleExchanges.hyperliquid || visibleExchanges.extended || visibleExchanges.pacifica || visibleExchanges.edgex || visibleExchanges.paradex || visibleExchanges.binance || visibleExchanges.bybit;

  // Calculate max depth for each exchange within the selected range
  const maxDepths = useMemo(() => {
    const getMaxDepth = (depthData: DepthData | null | undefined): number => {
      if (!depthData) return 0;
      
      // Get max bid depth within range
      const maxBid = depthData.bids
        .filter(p => Math.abs(p.price_pct) <= maxPctDeviation)
        .reduce((max, p) => Math.max(max, p.cumulative_size), 0);
      
      // Get max ask depth within range
      const maxAsk = depthData.asks
        .filter(p => Math.abs(p.price_pct) <= maxPctDeviation)
        .reduce((max, p) => Math.max(max, p.cumulative_size), 0);
      
      // Return sum of both sides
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
  }, [data, maxPctDeviation]);

  // Format depth for legend
  const formatDepth = (depth: number): string => {
    if (depth >= 1_000_000_000) return `$${(depth / 1_000_000_000).toFixed(1)}B`;
    if (depth >= 1_000_000) return `$${(depth / 1_000_000).toFixed(1)}M`;
    if (depth >= 1_000) return `$${(depth / 1_000).toFixed(0)}K`;
    return `$${depth.toFixed(0)}`;
  };

  // Create sorted legend items (by depth, highest first)
  const sortedLegendItems = useMemo(() => {
    const items = [
      { key: 'lighter', name: 'Lighter', color: LIGHTER_COLOR, colorClass: 'text-lighter-400', depth: maxDepths.lighter, visible: visibleExchanges.lighter },
      { key: 'hyperliquid', name: 'Hyperliquid', color: HL_COLOR, colorClass: 'text-hyperliquid-400', depth: maxDepths.hyperliquid, visible: visibleExchanges.hyperliquid },
      { key: 'extended', name: 'Extended', color: EXTENDED_COLOR, colorClass: 'text-extended-400', depth: maxDepths.extended, visible: visibleExchanges.extended },
      { key: 'pacifica', name: 'Pacifica', color: PACIFICA_COLOR, colorClass: 'text-pacifica-400', depth: maxDepths.pacifica, visible: visibleExchanges.pacifica },
      { key: 'edgex', name: 'EdgeX', color: EDGEX_COLOR, colorClass: 'text-edgex-400', depth: maxDepths.edgex, visible: visibleExchanges.edgex },
      { key: 'paradex', name: 'Paradex', color: PARADEX_COLOR, colorClass: 'text-paradex-400', depth: maxDepths.paradex, visible: visibleExchanges.paradex },
      { key: 'binance', name: 'Binance', color: BINANCE_COLOR, colorClass: 'text-binance-400', depth: maxDepths.binance, visible: visibleExchanges.binance },
      { key: 'bybit', name: 'Bybit', color: BYBIT_COLOR, colorClass: 'text-bybit-400', depth: maxDepths.bybit, visible: visibleExchanges.bybit },
    ];
    
    return items
      .filter(item => item.visible)
      .sort((a, b) => b.depth - a.depth);
  }, [maxDepths, visibleExchanges]);

  if (loading) {
    return (
      <div className="glass-panel p-3 sm:p-6 h-[300px] sm:h-[500px] flex items-center justify-center">
        <div className="flex flex-col items-center gap-3">
          <div className="w-8 h-8 border-2 border-hyperliquid-500 border-t-transparent rounded-sm animate-spin" />
          <span className="text-[var(--text-secondary)]">Loading order book data...</span>
        </div>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="glass-panel p-3 sm:p-6 h-[300px] sm:h-[500px] flex items-center justify-center">
        <div className="text-center">
          <p className="text-[var(--text-secondary)]">Select a market to view depth chart</p>
        </div>
      </div>
    );
  }

  if (!anyVisible) {
    return (
      <div className="glass-panel p-3 sm:p-6 h-[300px] sm:h-[500px] flex items-center justify-center">
        <div className="text-center">
          <p className="text-[var(--text-secondary)]">Select at least one exchange to view depth</p>
        </div>
      </div>
    );
  }

  // Only show "waiting" message if chart is enabled but data is empty
  if (showChart && chartData.length === 0) {
    return (
      <div className="glass-panel p-3 sm:p-6 h-[300px] sm:h-[500px] flex items-center justify-center">
        <div className="text-center">
          <p className="text-[var(--text-secondary)]">Waiting for order book data...</p>
          <p className="text-sm text-[var(--text-muted)] mt-2">
            {visibleExchanges.lighter && `Lighter: ${data.lighter_ready ? 'Ready' : 'Waiting'}`}
            {visibleExchanges.lighter && visibleExchanges.hyperliquid && ' | '}
            {visibleExchanges.hyperliquid && `Hyperliquid: ${data.hyperliquid_ready ? 'Ready' : 'Waiting'}`}
            {(visibleExchanges.lighter || visibleExchanges.hyperliquid) && visibleExchanges.extended && ' | '}
            {visibleExchanges.extended && `Extended: ${data.extended_ready ? 'Ready' : 'Waiting'}`}
            {(visibleExchanges.lighter || visibleExchanges.hyperliquid || visibleExchanges.extended) && visibleExchanges.pacifica && ' | '}
            {visibleExchanges.pacifica && `Pacifica: ${data.pacifica_ready ? 'Ready' : 'Waiting'}`}
          </p>
        </div>
      </div>
    );
  }

  const getTitle = () => {
    const activeExchanges = [
      visibleExchanges.lighter && 'Lighter',
      visibleExchanges.hyperliquid && 'Hyperliquid',
      visibleExchanges.extended && 'Extended',
      visibleExchanges.pacifica && 'Pacifica',
      visibleExchanges.edgex && 'EdgeX',
      visibleExchanges.paradex && 'Paradex',
      visibleExchanges.binance && 'Binance',
      visibleExchanges.bybit && 'Bybit',
    ].filter(Boolean);
    
    if (activeExchanges.length > 1) {
      return `${data.symbol} Depth Comparison`;
    }
    if (activeExchanges.length === 1) {
      return `${data.symbol} Depth - ${activeExchanges[0]}`;
    }
    return `${data.symbol} Depth`;
  };

  // Count active exchanges
  const countActiveExchanges = Object.values(visibleExchanges).filter(Boolean).length;

  const handleToggleChart = () => {
    if (!showChart) {
      // Show warning before enabling chart
      setShowWarning(true);
    } else {
      setShowChart(false);
    }
  };

  const handleConfirmShow = () => {
    setShowWarning(false);
    setShowChart(true);
  };

  return (
    <div className="glass-panel p-3 sm:p-6">
      {/* RAM Warning Modal */}
      {showWarning && (
        <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 p-4">
          <div className="glass-panel p-6 max-w-md w-full shadow-2xl">
            <div className="flex items-center gap-3 mb-4">
              <div className="w-10 h-10 rounded-full bg-yellow-500/20 flex items-center justify-center">
                <svg className="w-5 h-5 text-yellow-500" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
                </svg>
              </div>
              <h3 className="text-lg font-semibold text-[var(--text-primary)]">RAM Usage Warning</h3>
            </div>
            <p className="text-[var(--text-secondary)] mb-6 leading-relaxed">
              The depth chart visualization requires significant memory to render. Be careful when enabling multiple exchanges at once, as this may slow down your browser.
              {countActiveExchanges > 4 && (
                <span className="block mt-2 font-medium text-yellow-400">
                  You currently have {countActiveExchanges} exchanges selected. Consider disabling some exchanges first for better performance.
                </span>
              )}
            </p>
            <div className="flex gap-3 justify-end">
              <button
                onClick={() => setShowWarning(false)}
                className="px-4 py-2 text-sm text-[var(--text-muted)] hover:text-[var(--text-primary)] transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={handleConfirmShow}
                className="px-4 py-2 text-sm bg-[var(--bg-tertiary)] text-[var(--text-primary)] rounded border border-[var(--border-color)] hover:border-[var(--text-muted)] transition-colors"
              >
                Show Chart
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between mb-4 sm:mb-6 gap-4">
        <div className="flex items-center gap-3">
          <div>
            <h2 className="text-lg sm:text-xl font-semibold">{getTitle()}</h2>
            <p className="text-xs sm:text-sm text-[var(--text-muted)] mt-1">
              Mid Price: ${avgMidPrice.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 4 })}
            </p>
          </div>
          {/* Toggle Button */}
          <button
            onClick={handleToggleChart}
            className={`ml-2 p-2 rounded transition-all ${
              showChart
                ? 'bg-[var(--bg-tertiary)] text-[var(--text-primary)] border border-[var(--text-muted)]'
                : 'text-[var(--text-muted)] border border-[var(--border-color)] hover:border-[var(--text-muted)] hover:text-[var(--text-secondary)]'
            }`}
            title={showChart ? 'Hide depth chart' : 'Show depth chart'}
          >
            <svg
              className={`w-5 h-5 transition-transform ${showChart ? 'rotate-180' : ''}`}
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
            >
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
            </svg>
          </button>
        </div>
        <div className="flex flex-wrap items-center gap-3 sm:gap-6 pb-2 sm:pb-0">
          {sortedLegendItems.map(item => (
            <div key={item.key} className="flex items-center gap-2">
              <div className="w-4 h-3 rounded-sm" style={{ backgroundColor: item.color }} />
              <span className="text-xs sm:text-sm text-[var(--text-secondary)]">
                {item.name} {item.depth > 0 && <span className={item.colorClass}>({formatDepth(item.depth)})</span>}
              </span>
              {item.key === 'bybit' && (
                <div className="relative group">
                  <svg
                    className="w-4 h-4 text-[var(--text-muted)] hover:text-bybit-400 cursor-help transition-colors"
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
                  <div className="absolute bottom-full right-0 mb-2 px-4 py-3 bg-[var(--bg-secondary)] border border-[var(--border-color)] rounded text-xs text-[var(--text-primary)] opacity-0 invisible group-hover:opacity-100 group-hover:visible transition-all duration-200 pointer-events-none z-50 shadow-lg w-64">
                    <div className="font-semibold mb-1 text-bybit-400">Bybit API Limitation</div>
                    <div className="text-[var(--text-secondary)] leading-relaxed">
                      Limited to 1000 levels by Bybit API.
                    </div>
                    <span className="absolute top-full right-4 -mt-1 border-4 border-transparent border-t-[var(--border-color)]"></span>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Chart (collapsible) */}
      {showChart && (
      <div className="h-[300px] sm:h-[400px]">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart
            data={chartData}
            margin={{ top: 5, right: 10, left: 50, bottom: 35 }}
          >
            <defs>
              <linearGradient id="lighterGradient" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={LIGHTER_COLOR} stopOpacity={0.2} />
                <stop offset="100%" stopColor={LIGHTER_COLOR} stopOpacity={0.02} />
              </linearGradient>
              <linearGradient id="hlGradient" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={HL_COLOR} stopOpacity={0.2} />
                <stop offset="100%" stopColor={HL_COLOR} stopOpacity={0.02} />
              </linearGradient>
              <linearGradient id="extendedGradient" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={EXTENDED_COLOR} stopOpacity={0.2} />
                <stop offset="100%" stopColor={EXTENDED_COLOR} stopOpacity={0.02} />
              </linearGradient>
              <linearGradient id="pacificaGradient" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={PACIFICA_COLOR} stopOpacity={0.2} />
                <stop offset="100%" stopColor={PACIFICA_COLOR} stopOpacity={0.02} />
              </linearGradient>
              <linearGradient id="edgexGradient" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={EDGEX_COLOR} stopOpacity={0.2} />
                <stop offset="100%" stopColor={EDGEX_COLOR} stopOpacity={0.02} />
              </linearGradient>
              <linearGradient id="paradexGradient" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={PARADEX_COLOR} stopOpacity={0.2} />
                <stop offset="100%" stopColor={PARADEX_COLOR} stopOpacity={0.02} />
              </linearGradient>
              <linearGradient id="binanceGradient" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={BINANCE_COLOR} stopOpacity={0.2} />
                <stop offset="100%" stopColor={BINANCE_COLOR} stopOpacity={0.02} />
              </linearGradient>
              <linearGradient id="bybitGradient" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={BYBIT_COLOR} stopOpacity={0.2} />
                <stop offset="100%" stopColor={BYBIT_COLOR} stopOpacity={0.02} />
              </linearGradient>
            </defs>

            <CartesianGrid
              strokeDasharray="3 3"
              stroke="var(--border-color)"
              opacity={0.5}
            />

            <XAxis
              dataKey="pricePct"
              type="number"
              tickFormatter={(value) => `${value.toFixed(1)}%`}
              tick={{ fill: 'var(--text-secondary)', fontSize: 10 }}
              axisLine={{ stroke: 'var(--border-color)' }}
              tickLine={{ stroke: 'var(--border-color)' }}
              domain={[-maxPctDeviation, maxPctDeviation]}
              ticks={generateXTicks(maxPctDeviation)}
              allowDataOverflow={false}
              interval={0}
              label={{
                value: '% Price Deviation from Mid',
                position: 'bottom',
                offset: 10,
                fill: 'var(--text-muted)',
                fontSize: 11,
              }}
            />

            {/* Left Y-Axis with label */}
            <YAxis
              yAxisId="left"
              orientation="left"
              tickFormatter={formatUSD}
              tick={{ fill: 'var(--text-secondary)', fontSize: 10 }}
              axisLine={{ stroke: 'var(--border-color)' }}
              tickLine={{ stroke: 'var(--border-color)' }}
              domain={[0, maxYValue]}
              width={50}
            >
              <Label
                value="Cumulative Depth ($)"
                angle={-90}
                position="insideLeft"
                offset={-45}
                style={{ 
                  fill: 'var(--text-muted)', 
                  fontSize: 11,
                  textAnchor: 'middle'
                }}
              />
            </YAxis>


            <Tooltip content={<CustomTooltip />} />

            <ReferenceLine
              yAxisId="left"
              x={0}
              stroke="var(--text-muted)"
              strokeDasharray="5 5"
              label={{
                value: 'Mid',
                position: 'top',
                fill: 'var(--text-muted)',
                fontSize: 10,
              }}
            />

            {/* Lighter areas */}
            {visibleExchanges.lighter && (
              <>
                <Area
                  yAxisId="left"
                  type="stepAfter"
                  dataKey="lighterBid"
                  name="Lighter Bid"
                  stroke={LIGHTER_COLOR}
                  strokeWidth={2}
                  fill="url(#lighterGradient)"
                  isAnimationActive={false}
                />
                <Area
                  yAxisId="left"
                  type="stepBefore"
                  dataKey="lighterAsk"
                  name="Lighter Ask"
                  stroke={LIGHTER_COLOR}
                  strokeWidth={2}
                  fill="url(#lighterGradient)"
                  isAnimationActive={false}
                />
              </>
            )}

            {/* Hyperliquid areas */}
            {visibleExchanges.hyperliquid && (
              <>
                <Area
                  yAxisId="left"
                  type="stepAfter"
                  dataKey="hyperliquidBid"
                  name="Hyperliquid Bid"
                  stroke={HL_COLOR}
                  strokeWidth={2}
                  fill="url(#hlGradient)"
                  isAnimationActive={false}
                />
                <Area
                  yAxisId="left"
                  type="stepBefore"
                  dataKey="hyperliquidAsk"
                  name="Hyperliquid Ask"
                  stroke={HL_COLOR}
                  strokeWidth={2}
                  fill="url(#hlGradient)"
                  isAnimationActive={false}
                />
              </>
            )}

            {/* Extended areas */}
            {visibleExchanges.extended && (
              <>
                <Area
                  yAxisId="left"
                  type="stepAfter"
                  dataKey="extendedBid"
                  name="Extended Bid"
                  stroke={EXTENDED_COLOR}
                  strokeWidth={2}
                  fill="url(#extendedGradient)"
                  isAnimationActive={false}
                />
                <Area
                  yAxisId="left"
                  type="stepBefore"
                  dataKey="extendedAsk"
                  name="Extended Ask"
                  stroke={EXTENDED_COLOR}
                  strokeWidth={2}
                  fill="url(#extendedGradient)"
                  isAnimationActive={false}
                />
              </>
            )}

            {/* Pacifica areas */}
            {visibleExchanges.pacifica && (
              <>
                <Area
                  yAxisId="left"
                  type="stepAfter"
                  dataKey="pacificaBid"
                  name="Pacifica Bid"
                  stroke={PACIFICA_COLOR}
                  strokeWidth={2}
                  fill="url(#pacificaGradient)"
                  isAnimationActive={false}
                />
                <Area
                  yAxisId="left"
                  type="stepBefore"
                  dataKey="pacificaAsk"
                  name="Pacifica Ask"
                  stroke={PACIFICA_COLOR}
                  strokeWidth={2}
                  fill="url(#pacificaGradient)"
                  isAnimationActive={false}
                />
              </>
            )}
            {visibleExchanges.edgex && (
              <>
                <Area
                  yAxisId="left"
                  type="stepAfter"
                  dataKey="edgexBid"
                  name="EdgeX Bid"
                  stroke={EDGEX_COLOR}
                  strokeWidth={2}
                  fill="url(#edgexGradient)"
                  isAnimationActive={false}
                />
                <Area
                  yAxisId="left"
                  type="stepBefore"
                  dataKey="edgexAsk"
                  name="EdgeX Ask"
                  stroke={EDGEX_COLOR}
                  strokeWidth={2}
                  fill="url(#edgexGradient)"
                  isAnimationActive={false}
                />
              </>
            )}
            {visibleExchanges.paradex && (
              <>
                <Area
                  yAxisId="left"
                  type="stepAfter"
                  dataKey="paradexBid"
                  name="Paradex Bid"
                  stroke={PARADEX_COLOR}
                  strokeWidth={2}
                  fill="url(#paradexGradient)"
                  isAnimationActive={false}
                />
                <Area
                  yAxisId="left"
                  type="stepBefore"
                  dataKey="paradexAsk"
                  name="Paradex Ask"
                  stroke={PARADEX_COLOR}
                  strokeWidth={2}
                  fill="url(#paradexGradient)"
                  isAnimationActive={false}
                />
              </>
            )}
            {visibleExchanges.binance && (
              <>
                <Area
                  yAxisId="left"
                  type="stepAfter"
                  dataKey="binanceBid"
                  name="Binance Bid"
                  stroke={BINANCE_COLOR}
                  strokeWidth={2}
                  fill="url(#binanceGradient)"
                  isAnimationActive={false}
                />
                <Area
                  yAxisId="left"
                  type="stepBefore"
                  dataKey="binanceAsk"
                  name="Binance Ask"
                  stroke={BINANCE_COLOR}
                  strokeWidth={2}
                  fill="url(#binanceGradient)"
                  isAnimationActive={false}
                />
              </>
            )}
            {visibleExchanges.bybit && (
              <>
                <Area
                  yAxisId="left"
                  type="stepAfter"
                  dataKey="bybitBid"
                  name="Bybit Bid"
                  stroke={BYBIT_COLOR}
                  strokeWidth={2}
                  fill="url(#bybitGradient)"
                  isAnimationActive={false}
                />
                <Area
                  yAxisId="left"
                  type="stepBefore"
                  dataKey="bybitAsk"
                  name="Bybit Ask"
                  stroke={BYBIT_COLOR}
                  strokeWidth={2}
                  fill="url(#bybitGradient)"
                  isAnimationActive={false}
                />
              </>
            )}
          </AreaChart>
        </ResponsiveContainer>
      </div>
      )}

      {/* Collapsed state hint */}
      {!showChart && (
        <div className="py-4 text-center">
          <p className="text-sm text-[var(--text-muted)]">
            Click the arrow above to expand the depth chart visualization
          </p>
        </div>
      )}
    </div>
  );
}
