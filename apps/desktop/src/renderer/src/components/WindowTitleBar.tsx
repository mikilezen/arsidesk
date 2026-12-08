import { useEffect, useState } from 'react';
import { ArsiDeskLogo } from './Icons';

interface WindowTitleBarProps {
  title: string;
}

export function WindowTitleBar({ title }: WindowTitleBarProps) {
  const [isMaximized, setIsMaximized] = useState(false);

  useEffect(() => {
    const api = window.arsideskWindow;
    if (!api) return;

    void api.isMaximized().then(setIsMaximized);
    return api.onMaximizedChange(setIsMaximized);
  }, []);

  const handleMinimize = () => window.arsideskWindow?.minimize();
  const handleToggleMaximize = () => window.arsideskWindow?.toggleMaximize();
  const handleClose = () => window.arsideskWindow?.close();

  return (
    <div className="window-titlebar" onDoubleClick={handleToggleMaximize}>
      <div className="window-titlebar-drag" style={{ gap: 8 }}>
        <ArsiDeskLogo size={16} />
        <span className="window-titlebar-label">{title}</span>
      </div>

      <div className="window-controls">
        <button
          type="button"
          className="window-control-btn"
          onClick={handleMinimize}
          aria-label="Minimize window"
          title="Minimize"
        >
          <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
            <path d="M1.5 5H8.5" stroke="currentColor" strokeWidth="1.1" strokeLinecap="round" />
          </svg>
        </button>

        <button
          type="button"
          className="window-control-btn"
          onClick={handleToggleMaximize}
          aria-label={isMaximized ? 'Restore window' : 'Maximize window'}
          title={isMaximized ? 'Restore' : 'Maximize'}
        >
          {isMaximized ? (
            <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
              <rect x="1.5" y="3" width="5.5" height="5.5" stroke="currentColor" strokeWidth="1.05" />
              <path d="M3 3V1.5H8.5V7H7" stroke="currentColor" strokeWidth="1.05" />
            </svg>
          ) : (
            <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
              <rect x="1.5" y="1.5" width="7" height="7" stroke="currentColor" strokeWidth="1.05" />
            </svg>
          )}
        </button>

        <button
          type="button"
          className="window-control-btn close"
          onClick={handleClose}
          aria-label="Close window"
          title="Close"
        >
          <svg width="10" height="10" viewBox="0 0 10 10" fill="none" aria-hidden="true">
            <path d="M2 2L8 8M8 2L2 8" stroke="currentColor" strokeWidth="1.1" strokeLinecap="round" />
          </svg>
        </button>
      </div>
    </div>
  );
}
