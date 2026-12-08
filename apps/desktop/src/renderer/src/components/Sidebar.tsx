import { useEffect, useState } from 'react';
import type { PageId } from '../types';
import {
  AppToolBadge,
  ArsiDeskLogo,
  IconChevronDown,
  IconChevronRight,
  IconCompose,
  IconDocument,
  IconHistory,
  IconNewTask,
  IconSearch,
  IconSettings,
  IconTraces,
} from './Icons';

interface SidebarProps {
  activePage: PageId;
  onNavigate: (page: PageId) => void;
  onFocusSearch: () => void;
  onSelectExample?: (prompt: string) => void;
  sidebarWidth: number;
  onSidebarWidthChange: (next: number | ((prev: number) => number)) => void;
}

export const DEFAULT_SIDEBAR_WIDTH = 244;
export const COLLAPSED_SIDEBAR_WIDTH = 60;
const MIN_EXPANDED_WIDTH = 90;
const HALF_COLLAPSE_POINT = (DEFAULT_SIDEBAR_WIDTH + COLLAPSED_SIDEBAR_WIDTH) / 2; // 152px
const MAX_WIDTH = 340;

export function Sidebar({
  activePage,
  onNavigate,
  onFocusSearch,
  onSelectExample,
  sidebarWidth,
  onSidebarWidthChange,
}: SidebarProps) {
  const [workspaceOpen, setWorkspaceOpen] = useState(true);
  const [examplesOpen, setExamplesOpen] = useState(true);
  const [isResizing, setIsResizing] = useState(false);

  const isCollapsed = sidebarWidth < MIN_EXPANDED_WIDTH;
  const showBrandText = !isCollapsed && sidebarWidth >= 220;

  useEffect(() => {
    if (!isResizing) return;

    const handleMouseMove = (e: MouseEvent) => {
      const nextWidth = Math.max(COLLAPSED_SIDEBAR_WIDTH, Math.min(MAX_WIDTH, e.clientX));
      onSidebarWidthChange(nextWidth);
    };

    const handleMouseUp = () => {
      onSidebarWidthChange((prev) => {
        if (prev < HALF_COLLAPSE_POINT) return COLLAPSED_SIDEBAR_WIDTH;
        if (prev < MIN_EXPANDED_WIDTH) return MIN_EXPANDED_WIDTH;
        return prev;
      });
      setIsResizing(false);
    };

    document.body.style.cursor = 'col-resize';
    document.body.style.userSelect = 'none';
    window.addEventListener('mousemove', handleMouseMove);
    window.addEventListener('mouseup', handleMouseUp);

    return () => {
      document.body.style.cursor = '';
      document.body.style.userSelect = '';
      window.removeEventListener('mousemove', handleMouseMove);
      window.removeEventListener('mouseup', handleMouseUp);
    };
  }, [isResizing, onSidebarWidthChange]);

  const toggleCollapse = () => {
    onSidebarWidthChange((prev) =>
      prev <= COLLAPSED_SIDEBAR_WIDTH ? DEFAULT_SIDEBAR_WIDTH : COLLAPSED_SIDEBAR_WIDTH
    );
  };

  return (
    <aside
      className={`sidebar ${isCollapsed ? 'collapsed' : ''} ${isResizing ? 'resizing' : ''}`}
      style={{ width: sidebarWidth, minWidth: sidebarWidth }}
      aria-label="Primary Navigation"
    >
      <div className="sidebar-header">
        <button
          type="button"
          className="workspace-brand"
          onClick={() => onNavigate('new-task')}
          title="ArsiDesk Workspace"
        >
          <ArsiDeskLogo size={24} />
          {showBrandText && (
            <>
              <span className="brand-name">arsidesk</span>
              {/* <span className="micro-badge">beta</span> */}
              <span className="micro-badge">alpha</span>
              <IconChevronDown size={12} />
            </>
          )}
        </button>

        {!isCollapsed && (
          <div className="sidebar-header-actions">
            <button
              type="button"
              className="icon-btn"
              onClick={onFocusSearch}
              title="Search (Ctrl+K)"
              aria-label="Search"
            >
              <IconSearch size={15} />
            </button>
            <button
              type="button"
              className="compose-btn"
              onClick={() => window.arsideskWindow?.enterMiniDesk()}
              title="New task (N)"
              aria-label="New task"
            >
              <IconCompose size={13} />
            </button>
          </div>
        )}
      </div>

      {isCollapsed && (
        <div className="sidebar-collapsed-actions">
          <button
            type="button"
            className="icon-btn"
            onClick={onFocusSearch}
            title="Search (Ctrl+K)"
            aria-label="Search"
          >
            <IconSearch size={15} />
          </button>
          <button
            type="button"
            className="compose-btn"
            onClick={() => window.arsideskWindow?.enterMiniDesk()}
            title="New task (N)"
            aria-label="New task"
          >
            <IconCompose size={13} />
          </button>
        </div>
      )}

      <nav className="sidebar-nav">
        <button
          type="button"
          className={`nav-item ${activePage === 'new-task' ? 'active' : ''}`}
          onClick={() => onNavigate('new-task')}
          title="New task (N)"
          aria-label="New task"
        >
          <span className="nav-item-left">
            <IconNewTask size={14} />
            {!isCollapsed && <span className="nav-item-label">New task</span>}
          </span>
          {!isCollapsed && <span className="kbd-hint">N</span>}
        </button>

        <button
          type="button"
          className={`nav-item ${activePage === 'history' ? 'active' : ''}`}
          onClick={() => onNavigate('history')}
          title="History"
          aria-label="History"
        >
          <span className="nav-item-left">
            <IconHistory size={14} />
            {!isCollapsed && <span className="nav-item-label">History</span>}
          </span>
        </button>

        <button
          type="button"
          className={`nav-item ${activePage === 'traces' ? 'active' : ''}`}
          onClick={() => onNavigate('traces')}
          title="Traces"
          aria-label="Traces"
        >
          <span className="nav-item-left">
            <IconTraces size={14} />
            {!isCollapsed && <span className="nav-item-label">Traces</span>}
          </span>
        </button>
      </nav>

      <div className="sidebar-section">
        {!isCollapsed && (
          <button
            type="button"
            className="sidebar-section-header"
            onClick={() => setWorkspaceOpen((v) => !v)}
          >
            {workspaceOpen ? <IconChevronDown size={11} /> : <IconChevronRight size={11} />}
            <span>Workspace</span>
          </button>
        )}
        {(workspaceOpen || isCollapsed) && (
          <div className="sidebar-nav">
            <button
              type="button"
              className="nav-item"
              onClick={() => onNavigate('new-task')}
              title="Applications (8)"
              aria-label="Applications"
            >
              <span className="nav-item-left">
                <AppToolBadge app="Files" />
                {!isCollapsed && <span className="nav-item-label">Applications</span>}
              </span>
              {!isCollapsed && <span className="sidebar-count">8</span>}
            </button>
          </div>
        )}
      </div>

      <div className="sidebar-section">
        {!isCollapsed && (
          <button
            type="button"
            className="sidebar-section-header"
            onClick={() => setExamplesOpen((v) => !v)}
          >
            {examplesOpen ? <IconChevronDown size={11} /> : <IconChevronRight size={11} />}
            <span>Examples</span>
          </button>
        )}
        {(examplesOpen || isCollapsed) && (
          <div className="sidebar-nav">
            <button
              type="button"
              className="nav-item"
              onClick={() =>
                onSelectExample?.('Draft a strategic planning brief in Word.')
              }
              title="Strategic planning"
              aria-label="Strategic planning"
            >
              <span className="nav-item-left">
                {isCollapsed && <IconDocument size={14} />}
                {!isCollapsed && <span className="nav-item-label">Strategic planning</span>}
              </span>
            </button>
            <button
              type="button"
              className="nav-item"
              onClick={() =>
                onSelectExample?.('Update quarterly objectives tracker in Excel with latest status.')
              }
              title="Objectives"
              aria-label="Objectives"
            >
              <span className="nav-item-left">
                {isCollapsed && <IconDocument size={14} />}
                {!isCollapsed && <span className="nav-item-label">Objectives</span>}
              </span>
            </button>
            <button
              type="button"
              className="nav-item"
              onClick={() =>
                onSelectExample?.('Verify report formatting and export summary slide in PowerPoint.')
              }
              title="Software verification"
              aria-label="Software verification"
            >
              <span className="nav-item-left">
                {isCollapsed && <IconDocument size={14} />}
                {!isCollapsed && <span className="nav-item-label">Software verification</span>}
              </span>
            </button>
          </div>
        )}
      </div>

      <div className="sidebar-spacer" />

      <div className="sidebar-footer">
        <button
          type="button"
          className={`nav-item ${activePage === 'settings' ? 'active' : ''}`}
          onClick={() => onNavigate('settings')}
          title="Settings"
          aria-label="Settings"
        >
          <span className="nav-item-left">
            <IconSettings size={14} />
            {!isCollapsed && <span className="nav-item-label">Settings</span>}
          </span>
        </button>
      </div>

      <div
        className={`sidebar-resizer ${isResizing ? 'active' : ''}`}
        onMouseDown={() => setIsResizing(true)}
        onDoubleClick={toggleCollapse}
        role="separator"
        aria-orientation="vertical"
        aria-label="Resize sidebar"
        title="Drag to resize (double-click to toggle)"
      />
    </aside>
  );
}
