import type { RefObject } from 'react';
import type { PageId } from '../types';
import { IconSearch } from './Icons';

interface LocationBarProps {
  activePage: PageId;
  workspacePath: string | null;
  onSelectWorkspace: () => void;
  detailLabel?: string;
  searchQuery: string;
  onSearchChange: (value: string) => void;
  searchInputRef: RefObject<HTMLInputElement | null>;
}

const PAGE_LABELS: Record<PageId, string> = {
  'new-task': 'New task',
  history: 'History',
  traces: 'Traces',
  settings: 'Settings',
};

function getWorkspaceLabel(workspacePath: string | null): string {
  if (!workspacePath) return 'Workspace';
  const trimmed = workspacePath.replace(/[\\/]+$/, '');
  if (!trimmed) return workspacePath;
  const parts = trimmed.split(/[\\/]/).filter(Boolean);
  return parts[parts.length - 1] ?? workspacePath;
}

export function LocationBar({
  activePage,
  workspacePath,
  onSelectWorkspace,
  detailLabel,
  searchQuery,
  onSearchChange,
  searchInputRef,
}: LocationBarProps) {
  const showSearch = activePage === 'history' || activePage === 'traces';
  const workspaceLabel = getWorkspaceLabel(workspacePath);

  return (
    <header className="location-bar">
      <div className="breadcrumbs">
        <button
          type="button"
          className="breadcrumb-root breadcrumb-button"
          onClick={onSelectWorkspace}
          title={workspacePath ?? 'Choose workspace folder'}
          aria-label={
            workspacePath
              ? `Workspace folder: ${workspacePath}`
              : 'Choose workspace folder'
          }
        >
          {workspaceLabel}
        </button>
        <span className="breadcrumb-sep">/</span>
        <span className="breadcrumb-current">{PAGE_LABELS[activePage]}</span>
        {detailLabel && (
          <>
            <span className="breadcrumb-sep">/</span>
            <span className="breadcrumb-current">{detailLabel}</span>
          </>
        )}
      </div>

      <div className="location-actions">
        {activePage === 'new-task' && <span className="draft-badge">Draft</span>}
        {showSearch && (
          <label className="search-box" aria-label="Search current view">
            <IconSearch size={14} />
            <input
              ref={searchInputRef}
              type="text"
              className="search-input"
              placeholder="search"
              value={searchQuery}
              onChange={(e) => onSearchChange(e.target.value)}
            />
            <span className="kbd-hint">Ctrl K</span>
          </label>
        )}
      </div>
    </header>
  );
}
