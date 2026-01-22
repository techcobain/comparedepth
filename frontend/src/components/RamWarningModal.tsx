interface RamWarningModalProps {
  isOpen: boolean;
  onClose: () => void;
  onConfirm: () => void;
}

export function RamWarningModal({ isOpen, onClose, onConfirm }: RamWarningModalProps) {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      {/* Backdrop */}
      <div 
        className="absolute inset-0 bg-black/60 backdrop-blur-sm"
        onClick={onClose}
      />
      
      {/* Modal */}
      <div className="relative z-10 glass-panel p-4 sm:p-6 max-w-md w-full mx-4 shadow-2xl">
        <div className="flex items-start gap-3 sm:gap-4">
          {/* Warning Icon */}
          <div className="flex-shrink-0">
            <div className="w-10 h-10 sm:w-12 sm:h-12 rounded-sm bg-yellow-500/10 flex items-center justify-center">
              <svg
                className="w-5 h-5 sm:w-6 sm:h-6 text-yellow-400"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"
                />
              </svg>
            </div>
          </div>

          {/* Content */}
          <div className="flex-1 min-w-0">
            <h3 className="text-base sm:text-lg font-semibold text-[var(--text-primary)] mb-2">
              High RAM Consumption Warning
            </h3>
            <p className="text-xs sm:text-sm text-[var(--text-secondary)] mb-3 sm:mb-4 leading-relaxed">
              Enabling more than 4 exchanges simultaneously will significantly increase RAM usage. 
              This may cause performance issues, especially on devices with limited memory.
            </p>
            <p className="text-[10px] sm:text-xs text-[var(--text-muted)] mb-4">
              Are you sure you want to continue?
            </p>

            {/* Actions */}
            <div className="flex flex-col sm:flex-row gap-2 sm:gap-3">
              <button
                onClick={onClose}
                className="flex-1 px-4 py-3 sm:py-2 rounded border border-[var(--border-color)] bg-transparent text-[var(--text-secondary)] hover:bg-[var(--bg-secondary)] transition-colors text-sm font-medium min-h-[44px]"
              >
                Cancel
              </button>
              <button
                onClick={() => {
                  onConfirm();
                  onClose();
                }}
                className="flex-1 px-4 py-3 sm:py-2 rounded bg-yellow-500/10 border border-yellow-500/30 text-yellow-400/80 hover:bg-yellow-500/15 transition-colors text-sm font-medium min-h-[44px]"
              >
                I Understand, Continue
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
