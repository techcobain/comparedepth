import { useState, useRef, useEffect } from 'react';
import type { MarketInfo } from '../types';

interface MarketSelectorProps {
  markets: MarketInfo[];
  selectedMarket: string | null;
  onSelect: (symbol: string) => void;
  loading: boolean;
}

export function MarketSelector({ markets, selectedMarket, onSelect, loading }: MarketSelectorProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [search, setSearch] = useState('');
  const dropdownRef = useRef<HTMLDivElement>(null);

  // Close dropdown when clicking outside
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsOpen(false);
      }
    }

    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const filteredMarkets = markets.filter(market =>
    market.symbol.toLowerCase().includes(search.toLowerCase())
  );

  const handleSelect = (symbol: string) => {
    onSelect(symbol);
    setIsOpen(false);
    setSearch('');
  };

  if (loading) {
    return (
      <div className="glass-panel px-3 sm:px-4 py-2.5 sm:py-3 w-full sm:min-w-[200px]">
        <div className="flex items-center gap-2">
          <div className="w-4 h-4 border-2 border-hyperliquid-500 border-t-transparent rounded-sm animate-spin" />
          <span className="text-xs sm:text-sm text-[var(--text-secondary)]">Loading markets...</span>
        </div>
      </div>
    );
  }

  return (
    <div className="relative w-full sm:w-auto" ref={dropdownRef}>
      <button
        onClick={() => setIsOpen(!isOpen)}
        className="glass-panel px-3 sm:px-4 py-2.5 sm:py-3 w-full sm:min-w-[200px] flex items-center justify-between gap-2 sm:gap-3 hover:border-[var(--hyperliquid-color)] transition-colors cursor-pointer min-h-[44px]"
      >
        <div className="flex items-center gap-1.5 sm:gap-2 flex-1 min-w-0">
          <span className="text-[var(--text-muted)] text-xs sm:text-sm whitespace-nowrap">Market:</span>
          <span className="font-semibold text-base sm:text-lg truncate">
            {selectedMarket || 'Select Market'}
          </span>
        </div>
        <svg
          className={`w-4 h-4 text-[var(--text-secondary)] transition-transform ${isOpen ? 'rotate-180' : ''}`}
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
        >
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
        </svg>
      </button>

      {isOpen && (
        <div className="absolute top-full left-0 mt-2 w-full sm:min-w-[280px] max-w-[calc(100vw-1.5rem)] glass-panel overflow-hidden z-50 shadow-xl">
          {/* Search input */}
          <div className="p-2 sm:p-3 border-b border-[var(--border-color)]">
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search markets..."
              className="w-full bg-[var(--bg-primary)] border border-[var(--border-color)] rounded px-3 py-2.5 sm:py-2 text-sm focus:outline-none focus:border-[var(--hyperliquid-color)] placeholder:text-[var(--text-muted)] min-h-[44px]"
              autoFocus
            />
          </div>

          {/* Market list */}
          <div className="max-h-[250px] sm:max-h-[300px] overflow-y-auto">
            {filteredMarkets.length === 0 ? (
              <div className="px-4 py-6 text-center text-[var(--text-muted)]">
                No markets found
              </div>
            ) : (
              filteredMarkets.map((market) => (
                <button
                  key={market.symbol}
                  onClick={() => handleSelect(market.symbol)}
                  className={`w-full px-3 sm:px-4 py-2.5 sm:py-3 flex items-center justify-between hover:bg-[var(--bg-tertiary)] transition-colors cursor-pointer min-h-[44px] ${
                    selectedMarket === market.symbol ? 'bg-[var(--bg-tertiary)]' : ''
                  }`}
                >
                  <span className="font-medium text-sm sm:text-base">{market.symbol}</span>
                  {selectedMarket === market.symbol && (
                    <svg className="w-4 h-4 text-[var(--hyperliquid-color)]" fill="currentColor" viewBox="0 0 20 20">
                      <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
                    </svg>
                  )}
                </button>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
