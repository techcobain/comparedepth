interface ConnectionStatusProps {
  lighterConnected: boolean;
  hyperliquidConnected: boolean;
  extendedConnected: boolean;
  pacificaConnected: boolean;
  edgexConnected: boolean;
  paradexConnected: boolean;
  binanceConnected: boolean;
  bybitConnected: boolean;
}

export function ConnectionStatus({ lighterConnected, hyperliquidConnected, extendedConnected, pacificaConnected, edgexConnected, paradexConnected, binanceConnected, bybitConnected }: ConnectionStatusProps) {
  return (
    <div className="flex flex-wrap items-center gap-2 sm:gap-4">
      <StatusIndicator name="Lighter" connected={lighterConnected} color="lighter" />
      <StatusIndicator name="Hyperliquid" connected={hyperliquidConnected} color="hyperliquid" />
      <StatusIndicator name="Extended" connected={extendedConnected} color="extended" />
      <StatusIndicator name="Pacifica" connected={pacificaConnected} color="pacifica" />
      <StatusIndicator name="EdgeX" connected={edgexConnected} color="edgex" />
      <StatusIndicator name="Paradex" connected={paradexConnected} color="paradex" />
      <StatusIndicator name="Binance" connected={binanceConnected} color="binance" />
      <StatusIndicator name="Bybit" connected={bybitConnected} color="bybit" />
    </div>
  );
}

interface StatusIndicatorProps {
  name: string;
  connected: boolean;
  color: 'lighter' | 'hyperliquid' | 'extended' | 'pacifica' | 'edgex' | 'paradex' | 'binance' | 'bybit';
}

function StatusIndicator({ name, connected, color }: StatusIndicatorProps) {
  const colorMap = {
    lighter: {
      dot: 'bg-lighter-500',
      glow: 'shadow-[0_0_6px_rgba(74,106,154,0.3)]',
    },
    hyperliquid: {
      dot: 'bg-hyperliquid-500',
      glow: 'shadow-[0_0_6px_rgba(90,173,105,0.3)]',
    },
    extended: {
      dot: 'bg-extended-500',
      glow: 'shadow-[0_0_6px_rgba(58,107,74,0.3)]',
    },
    pacifica: {
      dot: 'bg-pacifica-500',
      glow: 'shadow-[0_0_6px_rgba(90,165,212,0.3)]',
    },
    edgex: {
      dot: 'bg-edgex-500',
      glow: 'shadow-[0_0_6px_rgba(106,106,106,0.3)]',
    },
    paradex: {
      dot: 'bg-paradex-500',
      glow: 'shadow-[0_0_6px_rgba(154,122,165,0.3)]',
    },
    binance: {
      dot: 'bg-binance-500',
      glow: 'shadow-[0_0_6px_rgba(154,138,74,0.3)]',
    },
    bybit: {
      dot: 'bg-bybit-500',
      glow: 'shadow-[0_0_6px_rgba(154,122,90,0.3)]',
    },
  };

  const dotColor = connected ? colorMap[color].dot : 'bg-red-500';
  const glowClass = connected ? colorMap[color].glow : 'shadow-[0_0_6px_rgba(138,90,90,0.3)]';

  return (
    <div className="flex items-center gap-2 group relative">
      <div className={`w-3 h-3 sm:w-2 sm:h-2 rounded-sm ${dotColor} ${glowClass} ${connected ? 'animate-pulse' : ''}`} />
      <span className="hidden sm:inline text-sm text-[var(--text-secondary)]">{name}</span>
      {/* Mobile tooltip */}
      <span className="sm:hidden absolute bottom-full left-1/2 -translate-x-1/2 mb-2 px-2 py-1 bg-[var(--bg-secondary)] border border-[var(--border-color)] rounded text-xs text-[var(--text-primary)] opacity-0 invisible group-hover:opacity-100 group-hover:visible transition-all duration-200 pointer-events-none z-50 whitespace-nowrap">
        {name}: {connected ? 'Connected' : 'Disconnected'}
        <span className="absolute top-full left-1/2 -translate-x-1/2 -mt-1 border-4 border-transparent border-t-[var(--border-color)]"></span>
      </span>
    </div>
  );
}
