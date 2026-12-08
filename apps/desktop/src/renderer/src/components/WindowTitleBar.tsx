import { useEffect, useState } from 'react';
import { ArsiDeskLogolight } from './Icons';

interface WindowTitleBarProps {
  title: string;
  sidebarCollapsed: boolean;
  onToggleSidebar: () => void;
  canGoBack: boolean;
  canGoForward: boolean;
  onGoBack: () => void;
  onGoForward: () => void;
}

export function WindowTitleBar({
  title,
  sidebarCollapsed,
  onToggleSidebar,
  canGoBack,
  canGoForward,
  onGoBack,
  onGoForward,
}: WindowTitleBarProps) {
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
        <ArsiDeskLogolight size={16} />
        <div className="titlebar-nav-actions">
          <button
            type="button"
            className="titlebar-nav-btn"
            onClick={onToggleSidebar}
            aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <rect
                x="2"
                y="3"
                width="12"
                height="10"
                rx="2.5"
                stroke="currentColor"
                strokeWidth="1.3"
              />
              <rect
                className={`sidebar-toggle-fill ${sidebarCollapsed ? 'collapsed' : ''}`}
                x="2.65"
                y="3.65"
                width="3.1"
                height="8.7"
                rx="1.2"
                fill="currentColor"
              />
              <path
                d="M5.75 3V13"
                stroke="currentColor"
                strokeWidth="1.3"
              />
            </svg>
          </button>

          <button
            type="button"
            className="titlebar-nav-btn"
            onClick={onGoBack}
            disabled={!canGoBack}
            aria-label="Back"
            title="Back"
          >
            <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path
                d="M10 3.5L5.5 8L10 12.5"
                stroke="currentColor"
                strokeWidth="1.4"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </button>

          <button
            type="button"
            className="titlebar-nav-btn"
            onClick={onGoForward}
            disabled={!canGoForward}
            aria-label="Forward"
            title="Forward"
          >
            <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path
                d="M6 3.5L10.5 8L6 12.5"
                stroke="currentColor"
                strokeWidth="1.4"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </button>
        </div>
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
