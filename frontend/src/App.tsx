import { useState, useEffect } from 'react';
import { MarketSelector } from './components/MarketSelector';
import { DepthChart } from './components/DepthChart';
import { ConnectionStatus } from './components/ConnectionStatus';
import { ExchangeToggle } from './components/ExchangeToggle';
import { DeviationSelector } from './components/DeviationSelector';
import { SpreadCostCards } from './components/SpreadCostCards';
import { RamWarningModal } from './components/RamWarningModal';
import { useMarkets, useOrderBook, useHealth } from './hooks/useOrderBook';

export type VisibleExchanges = {
  lighter: boolean;
  hyperliquid: boolean;
  extended: boolean;
  pacifica: boolean;
  edgex: boolean;
  paradex: boolean;
  binance: boolean;
  bybit: boolean;
};

function App() {
  const { markets, loading: marketsLoading, error: marketsError } = useMarkets();
  const [selectedMarket, setSelectedMarket] = useState<string | null>(null);
  const { data: depthData, loading: depthLoading, error: depthError } = useOrderBook(selectedMarket);
  const connectionStatus = useHealth();
  
  // Exchange visibility toggles - only show key exchanges by default
  const [visibleExchanges, setVisibleExchanges] = useState<VisibleExchanges>({
    lighter: true,
    hyperliquid: true,
    extended: false,
    pacifica: false,
    edgex: false,
    paradex: false,
    binance: false,
    bybit: false,
  });

  // Max % deviation for chart
  const [maxPctDeviation, setMaxPctDeviation] = useState<number>(2);

  // RAM warning modal state
  const [showRamWarning, setShowRamWarning] = useState(false);
  const [pendingExchange, setPendingExchange] = useState<'lighter' | 'hyperliquid' | 'extended' | 'pacifica' | 'edgex' | 'paradex' | 'binance' | 'bybit' | null>(null);
  const [isDepthChartOpen, setIsDepthChartOpen] = useState(false);

  // Auto-select first market when loaded
  useEffect(() => {
    if (markets.length > 0 && !selectedMarket) {
      setSelectedMarket(markets[0].symbol);
    }
  }, [markets, selectedMarket]);

  // Count active exchanges
  const countActiveExchanges = (exchanges: VisibleExchanges): number => {
    return Object.values(exchanges).filter(Boolean).length;
  };

  const toggleExchange = (exchange: 'lighter' | 'hyperliquid' | 'extended' | 'pacifica' | 'edgex' | 'paradex' | 'binance' | 'bybit') => {
    const currentlyActive = countActiveExchanges(visibleExchanges);
    const isEnabling = !visibleExchanges[exchange];

    // If enabling and would exceed 4 exchanges, show warning only if depth chart is open
    if (isEnabling && currentlyActive >= 4 && isDepthChartOpen) {
      setPendingExchange(exchange);
      setShowRamWarning(true);
      return;
    }

    // Otherwise, toggle normally
    setVisibleExchanges(prev => ({
      ...prev,
      [exchange]: !prev[exchange],
    }));
  };

  const handleRamWarningConfirm = () => {
    if (pendingExchange) {
      setVisibleExchanges(prev => ({
        ...prev,
        [pendingExchange]: true,
      }));
      setPendingExchange(null);
    }
  };

  return (
    <div className="min-h-screen bg-[var(--bg-primary)]">
      {/* Background gradient */}
      <div className="fixed inset-0 pointer-events-none">
        <div className="absolute top-0 left-1/4 w-96 h-96 bg-lighter-500/2 blur-3xl" />
        <div className="absolute top-1/3 right-1/4 w-96 h-96 bg-hyperliquid-500/2 blur-3xl" />
      </div>

      {/* Content */}
      <div className="relative z-10 container mx-auto px-3 sm:px-4 py-4 sm:py-8 max-w-6xl">
        {/* Header */}
        <header className="mb-4 sm:mb-8">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
            <div>
              <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-[var(--text-primary)]">
                Depth Comparison
              </h1>
            </div>
            <ConnectionStatus
              lighterConnected={connectionStatus.lighter}
              hyperliquidConnected={connectionStatus.hyperliquid}
              extendedConnected={connectionStatus.extended}
              pacificaConnected={connectionStatus.pacifica}
              edgexConnected={connectionStatus.edgex}
              paradexConnected={connectionStatus.paradex}
              binanceConnected={connectionStatus.binance}
              bybitConnected={connectionStatus.bybit}
            />
          </div>
        </header>

        {/* Controls */}
        <div className="mb-4 sm:mb-6 flex flex-wrap items-center gap-2 sm:gap-4">
          <MarketSelector
            markets={markets}
            selectedMarket={selectedMarket}
            onSelect={setSelectedMarket}
            loading={marketsLoading}
          />
          
          <ExchangeToggle
            visibleExchanges={visibleExchanges}
            onToggle={toggleExchange}
          />
          
          <DeviationSelector
            value={maxPctDeviation}
            onChange={setMaxPctDeviation}
          />
          
          {marketsError && (
            <div className="px-3 py-2 bg-red-500/10 border border-red-500/30 rounded-lg text-red-400 text-sm">
              {marketsError}
            </div>
          )}
          
          {depthError && (
            <div className="px-3 py-2 bg-red-500/10 border border-red-500/30 rounded-lg text-red-400 text-sm">
              {depthError}
            </div>
          )}
        </div>

        {/* Depth Chart */}
        <DepthChart 
          data={depthData} 
          loading={depthLoading} 
          visibleExchanges={visibleExchanges}
          maxPctDeviation={maxPctDeviation}
          onChartVisibilityChange={setIsDepthChartOpen}
        />

        {/* Spread Cost Cards */}
        <SpreadCostCards 
          data={depthData}
          visibleExchanges={visibleExchanges}
          selectedMarket={selectedMarket}
        />

        {/* Footer */}
        <footer className="mt-8 sm:mt-12 text-center text-xs sm:text-sm text-[var(--text-muted)]">
          <p>
            Updated every 500ms • Built by{' '}
            <a
              href="https://x.com/StayRoamer"
              target="_blank"
              rel="noopener noreferrer"
              className="text-[var(--text-primary)] hover:underline"
            >
              Supertramp
            </a>
          </p>
        </footer>
      </div>

      {/* RAM Warning Modal */}
      <RamWarningModal
        isOpen={showRamWarning}
        onClose={() => {
          setShowRamWarning(false);
          setPendingExchange(null);
        }}
        onConfirm={handleRamWarningConfirm}
      />
    </div>
  );
}

export default App;
