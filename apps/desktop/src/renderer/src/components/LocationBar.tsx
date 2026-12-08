import type { RefObject } from 'react';
import type { PageId } from '../types';
import { IconSearch } from './Icons';

interface LocationBarProps {
  activePage: PageId;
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

export function LocationBar({
  activePage,
  detailLabel,
  searchQuery,
  onSearchChange,
  searchInputRef,
}: LocationBarProps) {
  const showSearch = activePage === 'history' || activePage === 'traces';

  return (
    <header className="location-bar">
      <div className="breadcrumbs">
        <span className="breadcrumb-root">Workspace</span>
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
