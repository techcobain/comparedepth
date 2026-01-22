interface DeviationSelectorProps {
  value: number;
  onChange: (value: number) => void;
}

const DEVIATION_OPTIONS = [0.1, 0.2, 0.5, 1, 2, 5, 10];

export function DeviationSelector({ value, onChange }: DeviationSelectorProps) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-xs sm:text-sm text-[var(--text-muted)]">Range:</span>
      <div className="flex flex-wrap items-center gap-1">
        {DEVIATION_OPTIONS.map((option) => (
          <button
            key={option}
            onClick={() => onChange(option)}
            className={`px-1.5 py-0.5 sm:px-2 sm:py-1 text-[10px] sm:text-xs font-medium rounded-sm transition-all min-h-[44px] min-w-[44px] ${
              value === option
                ? 'bg-[var(--bg-secondary)] text-[var(--text-primary)] border border-[var(--text-muted)]'
                : 'text-[var(--text-muted)] hover:text-[var(--text-secondary)] border border-transparent'
            }`}
          >
            ±{option}%
          </button>
        ))}
      </div>
    </div>
  );
}
