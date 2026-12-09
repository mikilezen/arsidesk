import { useEffect, useRef, useState } from 'react';
import { IconCheck, IconChevronDown, IconCloud, IconDesktop } from './Icons';

export function AgentToolbar() {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;

    const handleClickOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };

    const handleEscape = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setOpen(false);
      }
    };

    window.addEventListener('mousedown', handleClickOutside);
    window.addEventListener('keydown', handleEscape);
    return () => {
      window.removeEventListener('mousedown', handleClickOutside);
      window.removeEventListener('keydown', handleEscape);
    };
  }, [open]);

  return (
    <footer className="agent-toolbar" style={{ justifyContent: 'flex-end' }}>
      <div className="toolbar-dropdown-wrap" ref={containerRef}>
        {open && (
          <div
            className="popover-backdrop"
            aria-hidden="true"
            onClick={() => setOpen(false)}
          />
        )}
        {open && (
          <div className="toolbar-dropdown-menu" role="menu" aria-label="Execution target">
            <button
              type="button"
              className="toolbar-dropdown-item active"
              role="menuitem"
              onClick={() => setOpen(false)}
            >
              <span className="toolbar-dropdown-item-left">
                <IconDesktop size={13} />
                <span>Local</span>
              </span>
              <IconCheck size={12} />
            </button>

            <button
              type="button"
              className="toolbar-dropdown-item disabled"
              role="menuitem"
              disabled
            >
              <span className="toolbar-dropdown-item-left">
                <IconCloud size={13} />
                <span>Cloud server (Remote)</span>
              </span>
              <span className="micro-badge">Coming Soon</span>
            </button>
          </div>
        )}

        <button
          type="button"
          className="agent-status-trigger"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          aria-haspopup="menu"
          title="Execution environment"
        >
          <IconDesktop size={13} />
          <span>Local</span>
          <IconChevronDown size={11} />
        </button>
      </div>
    </footer>
  );
}
