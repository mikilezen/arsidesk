import { useEffect, useMemo, useRef, useState } from 'react';
import {
  ArsiDeskLogo,
  IconCheck,
  IconChevronDown,
  IconSearch,
  ProviderIcon,
} from './Icons';

export interface ModelPickerOption {
  id: string;
  provider: string;
  providerName?: string;
}

interface ModelPickerProps {
  selectedModel: string;
  selectedProvider: string;
  options: ModelPickerOption[];
  onSelect: (option: { id: string; provider: string }) => void;
  direction?: 'up' | 'down';
  emptyMessage?: string;
  ariaLabel?: string;
  showProviderBadge?: boolean;
  maxTopVisible?: number;
}

export function ModelPicker({
  selectedModel,
  selectedProvider,
  options,
  onSelect,
  direction = 'up',
  emptyMessage = 'Save an API key in Settings to load models.',
  ariaLabel = 'Select model',
  showProviderBadge = false,
  maxTopVisible = 5,
}: ModelPickerProps) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState('');
  const wrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const handleMouseDown = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setOpen(false);
      }
    };
    window.addEventListener('mousedown', handleMouseDown);
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      window.removeEventListener('mousedown', handleMouseDown);
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [open]);

  const query = search.trim().toLowerCase();
  const visibleOptions = useMemo(() => {
    if (!query) return options.slice(0, maxTopVisible);
    return options.filter(
      (opt) =>
        opt.id.toLowerCase().includes(query) ||
        opt.provider.toLowerCase().includes(query) ||
        (opt.providerName?.toLowerCase().includes(query) ?? false)
    );
  }, [options, query, maxTopVisible]);

  const activeLabel = selectedModel || options[0]?.id || 'Select model';
  const activeProvider = selectedProvider || options[0]?.provider || 'gemini';
  const menuClass =
    direction === 'down'
      ? 'provider-select-menu model-popover'
      : 'composer-popover-menu model-popover';

  const handleSelect = (opt: { id: string; provider: string }) => {
    onSelect(opt);
    setOpen(false);
    setSearch('');
  };

  return (
    <div className="composer-picker-wrap" ref={wrapRef}>
      <button
        type="button"
        className="composer-picker-btn"
        onClick={() => {
          setOpen((prev) => !prev);
          setSearch('');
        }}
        aria-expanded={open}
        aria-haspopup="menu"
        aria-label={ariaLabel}
        title={ariaLabel}
      >
        {selectedModel || options.length > 0 ? (
          <ProviderIcon provider={activeProvider} size={13} />
        ) : (
          <ArsiDeskLogo size={14} />
        )}
        <span>{activeLabel}</span>
        <IconChevronDown size={11} />
      </button>

      {open && (
        <div className={menuClass} role="menu" aria-label={ariaLabel}>
          <div className="model-popover-search-wrap">
            <div className="model-popover-search-box">
              <IconSearch size={12} className="model-popover-search-icon" />
              <input
                type="text"
                className="model-popover-search"
                placeholder="Search models..."
                aria-label="Search models"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                autoFocus
              />
            </div>
          </div>

          {visibleOptions.length === 0 ? (
            <div className="composer-popover-header">
              {options.length === 0 ? emptyMessage : 'No matching models found.'}
            </div>
          ) : (
            visibleOptions.map((opt) => {
              const isSelected =
                activeLabel === opt.id &&
                activeProvider.toLowerCase() === opt.provider.toLowerCase();
              return (
                <button
                  key={`${opt.provider}:${opt.id}`}
                  type="button"
                  role="menuitemradio"
                  aria-checked={isSelected}
                  className={`composer-popover-item compact ${isSelected ? 'selected' : ''}`}
                  onClick={() => handleSelect({ id: opt.id, provider: opt.provider })}
                >
                  <span className="model-option-left">
                    <ProviderIcon provider={opt.provider} size={13} />
                    <span className="composer-popover-title">{opt.id}</span>
                  </span>
                  <span className="model-option-right">
                    {showProviderBadge && (
                      <span className="model-option-provider">
                        {opt.providerName || opt.provider}
                      </span>
                    )}
                    <span className="composer-popover-check">
                      {isSelected && <IconCheck size={12} />}
                    </span>
                  </span>
                </button>
              );
            })
          )}
        </div>
      )}
    </div>
  );
}
