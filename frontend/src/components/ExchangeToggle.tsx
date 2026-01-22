import type { VisibleExchanges } from '../App';

interface ExchangeToggleProps {
  visibleExchanges: VisibleExchanges;
  onToggle: (exchange: 'lighter' | 'hyperliquid' | 'extended' | 'pacifica' | 'edgex' | 'paradex' | 'binance' | 'bybit') => void;
}

export function ExchangeToggle({ visibleExchanges, onToggle }: ExchangeToggleProps) {
  return (
    <div className="flex flex-wrap items-center gap-1 sm:gap-2">
      <ToggleButton
        label="Lighter"
        active={visibleExchanges.lighter}
        onClick={() => onToggle('lighter')}
        color="lighter"
      />
      <ToggleButton
        label="Hyperliquid"
        active={visibleExchanges.hyperliquid}
        onClick={() => onToggle('hyperliquid')}
        color="hyperliquid"
      />
      <ToggleButton
        label="Binance"
        active={visibleExchanges.binance}
        onClick={() => onToggle('binance')}
        color="binance"
      />
      <ToggleButton
        label="Bybit"
        active={visibleExchanges.bybit}
        onClick={() => onToggle('bybit')}
        color="bybit"
      />
      <ToggleButton
        label="Extended"
        active={visibleExchanges.extended}
        onClick={() => onToggle('extended')}
        color="extended"
      />
      <ToggleButton
        label="Pacifica"
        active={visibleExchanges.pacifica}
        onClick={() => onToggle('pacifica')}
        color="pacifica"
      />
      <ToggleButton
        label="Paradex"
        active={visibleExchanges.paradex}
        onClick={() => onToggle('paradex')}
        color="paradex"
      />
      <ToggleButton
        label="EdgeX"
        active={visibleExchanges.edgex}
        onClick={() => onToggle('edgex')}
        color="edgex"
      />
    </div>
  );
}

interface ToggleButtonProps {
  label: string;
  active: boolean;
  onClick: () => void;
  color: 'lighter' | 'hyperliquid' | 'extended' | 'pacifica' | 'edgex' | 'paradex' | 'binance' | 'bybit';
  tooltip?: string;
}

function ToggleButton({ label, active, onClick, color, tooltip }: ToggleButtonProps) {
  const baseClasses = "px-2 py-1.5 sm:px-4 sm:py-2 rounded text-xs sm:text-sm font-medium transition-all cursor-pointer border relative group min-h-[44px]";
  
  const colorClasses = {
    lighter: {
      active: "bg-lighter-500/10 border-lighter-500/50 text-lighter-400",
      dot: "bg-lighter-500",
    },
    hyperliquid: {
      active: "bg-hyperliquid-500/10 border-hyperliquid-500/50 text-hyperliquid-400",
      dot: "bg-hyperliquid-500",
    },
    extended: {
      active: "bg-extended-500/10 border-extended-500/50 text-extended-400",
      dot: "bg-extended-500",
    },
    pacifica: {
      active: "bg-pacifica-500/10 border-pacifica-500/50 text-pacifica-400",
      dot: "bg-pacifica-500",
    },
    edgex: {
      active: "bg-edgex-500/10 border-edgex-500/50 text-edgex-400",
      dot: "bg-edgex-500",
    },
    paradex: {
      active: "bg-paradex-500/10 border-paradex-500/50 text-paradex-400",
      dot: "bg-paradex-500",
    },
    binance: {
      active: "bg-binance-500/10 border-binance-500/50 text-binance-400",
      dot: "bg-binance-500",
    },
    bybit: {
      active: "bg-bybit-500/10 border-bybit-500/50 text-bybit-400",
      dot: "bg-bybit-500",
    },
  };
  
  const inactiveClasses = "bg-transparent border-[var(--border-color)] text-[var(--text-muted)] hover:border-[var(--text-muted)]";
  
  return (
    <button
      onClick={onClick}
      className={`${baseClasses} ${active ? colorClasses[color].active : inactiveClasses}`}
    >
      <span className="flex items-center gap-2">
        <span
          className={`w-2 h-2 rounded-sm ${
            active ? colorClasses[color].dot : 'bg-[var(--text-muted)]'
          }`}
        />
        {label}
      </span>
      {tooltip && (
        <span className="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 px-3 py-2 bg-[var(--bg-secondary)] border border-[var(--border-color)] rounded text-xs text-[var(--text-primary)] opacity-0 invisible group-hover:opacity-100 group-hover:visible transition-all duration-200 pointer-events-none z-50 shadow-lg max-w-xs text-center">
          {tooltip}
          <span className="absolute top-full left-1/2 -translate-x-1/2 -mt-1 border-4 border-transparent border-t-[var(--border-color)]"></span>
        </span>
      )}
    </button>
  );
}
