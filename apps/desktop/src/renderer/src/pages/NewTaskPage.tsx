import { useEffect, useMemo, useRef, useState } from 'react';
import type {
  AppSettings,
  AppToolName,
  ApprovalMode,
  ProviderCatalogEntry,
} from '../types';
import {
  AppToolBadge,
  ArsiDeskLogo,
  ArsiDeskLogolight,
  IconArrowUp,
  IconCheck,
  IconChevronDown,
  IconMic,
  IconNewTask,
  ProviderIcon,
  ArsiDeskborder
} from '../components/Icons';
import { useDictation } from '../hooks/useDictation';

const AUTOMATION_PROMPTS = [
  'What are we automating today?',
  'Describe a task across Word, Excel, PowerPoint, Edge, Chrome, or Files.',
  'Tell ArsiDesk what to create, organize, or update on your desktop.',
  'Pick an app or type a desktop instruction to get started.',
];

function getTimeGreeting(): string {
  const hour = new Date().getHours();
  if (hour >= 5 && hour < 12) return 'Good morning';
  if (hour >= 12 && hour < 17) return 'Good afternoon';
  return 'Good evening';
}

interface NewTaskPageProps {
  prompt: string;
  onPromptChange: (value: string) => void;
  contexts: string[];
  onAddContext: (label: string) => void;
  onRemoveContext: (label: string) => void;
  onSubmitTask: () => void;
  settings: AppSettings;
  onUpdateSettings: (patch: Partial<AppSettings>) => void;
  providerCatalog: ProviderCatalogEntry[];
}

const APPROVAL_OPTIONS: {
  id: ApprovalMode;
  label: string;
  description: string;
  danger?: boolean;
}[] = [
  {
    id: 'ask',
    label: 'Ask for approval',
    description: 'Always ask to edit external files and use the internet',
  },
  {
    id: 'approve-for-me',
    label: 'Approve for me',
    description: 'Only ask for actions detected as potentially unsafe',
  },
  {
    id: 'full-access',
    label: 'Full access',
    description: 'Unrestricted access to the internet and any file on your computer',
    danger: true,
  },
];

function ApprovalModeIcon({ mode }: { mode: ApprovalMode }) {
  if (mode === 'ask') {
    return (
      <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
        <path
          d="M5.5 8V3.75C5.5 3.2 5.95 2.75 6.5 2.75C7.05 2.75 7.5 3.2 7.5 3.75V7.5M7.5 7.5V2.75C7.5 2.2 7.95 1.75 8.5 1.75C9.05 1.75 9.5 2.2 9.5 2.75V7.5M9.5 7.5V3.5C9.5 2.95 9.95 2.5 10.5 2.5C11.05 2.5 11.5 2.95 11.5 3.5V9.5C11.5 12 9.75 13.75 7.5 13.75C5.5 13.75 4.25 12.5 3.5 10.75L2.75 9C2.5 8.45 2.75 7.85 3.3 7.6C3.8 7.38 4.4 7.6 4.65 8.1L5.5 9.75"
          stroke="currentColor"
          strokeWidth="1.25"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    );
  }
  if (mode === 'approve-for-me') {
    return (
      <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
        <path
          d="M8 2L13 4V7.75C13 10.95 10.85 13.25 8 14C5.15 13.25 3 10.95 3 7.75V4L8 2Z"
          stroke="currentColor"
          strokeWidth="1.25"
          strokeLinejoin="round"
        />
        <path
          d="M6 6.5L7.5 8L6 9.5M8.25 9.5H10"
          stroke="currentColor"
          strokeWidth="1.25"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    );
  }
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path
        d="M8 2L13 4V7.75C13 10.95 10.85 13.25 8 14C5.15 13.25 3 10.95 3 7.75V4L8 2Z"
        stroke="currentColor"
        strokeWidth="1.25"
        strokeLinejoin="round"
      />
      <path
        d="M8 5.25V8.25M8 10.5H8.01"
        stroke="currentColor"
        strokeWidth="1.35"
        strokeLinecap="round"
      />
    </svg>
  );
}

const SUPPORTED_APPS: AppToolName[] = [
  'PowerPoint',
  'Word',
  'Outlook',
  'Excel',
  'Files',
  'Edge',
  'Chrome',
  'Telegram',
];

export function NewTaskPage({
  prompt,
  onPromptChange,
  contexts,
  onAddContext,
  onRemoveContext,
  onSubmitTask,
  settings,
  onUpdateSettings,
  providerCatalog,
}: NewTaskPageProps) {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const footerRef = useRef<HTMLDivElement>(null);
  const [openMenu, setOpenMenu] = useState<'permission' | 'model' | null>(null);
  const [modelSearch, setModelSearch] = useState('');
  const approvalMode: ApprovalMode = settings.approvalMode ?? 'ask';
  const activeApproval =
    APPROVAL_OPTIONS.find((opt) => opt.id === approvalMode) ?? APPROVAL_OPTIONS[0];
  const installedProviderIds = useMemo(() => {
    if (settings.installedProviders && settings.installedProviders.length > 0) {
      return settings.installedProviders.map((id) => id.toLowerCase());
    }
    const defaults = providerCatalog
      .filter((p) => p.installedByDefault)
      .map((p) => p.id.toLowerCase());
    return defaults.length > 0 ? defaults : ['gemini'];
  }, [settings.installedProviders, providerCatalog]);

  const modelOptions = useMemo(() => {
    const options: Array<{ id: string; provider: string }> = [];
    const seen = new Set<string>();
    for (const entry of providerCatalog) {
      if (!installedProviderIds.includes(entry.id.toLowerCase())) continue;
      for (const modelId of entry.models) {
        const trimmed = modelId.trim();
        const key = `${entry.id.toLowerCase()}:${trimmed}`;
        if (trimmed && !seen.has(key)) {
          seen.add(key);
          options.push({ id: trimmed, provider: entry.id });
        }
      }
    }
    return options;
  }, [providerCatalog, installedProviderIds]);

  const filteredModelOptions = useMemo(() => {
    const query = modelSearch.trim().toLowerCase();
    if (!query) return modelOptions.slice(0, 10);
    return modelOptions
      .filter(
        (opt) =>
          opt.id.toLowerCase().includes(query) ||
          opt.provider.toLowerCase().includes(query)
      )
      .slice(0, 10);
  }, [modelOptions, modelSearch]);

  const activeModel =
    modelOptions.find(
      (opt) =>
        opt.id === settings.model &&
        opt.provider.toLowerCase() === settings.provider.toLowerCase()
    ) ??
    (settings.model
      ? { id: settings.model, provider: settings.provider || installedProviderIds[0] || 'gemini' }
      : undefined) ??
    modelOptions[0] ?? {
      id: 'Select model',
      provider: settings.provider || installedProviderIds[0] || 'gemini',
    };

  useEffect(() => {
    if (!openMenu) return;
    const handleMouseDown = (e: MouseEvent) => {
      if (footerRef.current && !footerRef.current.contains(e.target as Node)) {
        setOpenMenu(null);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setOpenMenu(null);
      }
    };
    window.addEventListener('mousedown', handleMouseDown);
    window.addEventListener('keydown', handleKeyDown);
    return () => {
      window.removeEventListener('mousedown', handleMouseDown);
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [openMenu]);
  const { isListening, isSupported, toggleListening } = useDictation({
    language: settings.language,
    onTranscript: (spoken) =>
      onPromptChange(prompt ? `${prompt.trimEnd()} ${spoken}` : spoken),
  });
  const greetingLine = useMemo(() => {
    const greeting = getTimeGreeting();
    const line =
      AUTOMATION_PROMPTS[Math.floor(Math.random() * AUTOMATION_PROMPTS.length)];
    return `${greeting} | ${line}`;
  }, []);

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
      e.preventDefault();
      if (prompt.trim()) {
        onSubmitTask();
      }
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    for (const file of Array.from(files)) {
      onAddContext(file.name);
    }
    e.target.value = '';
  };

  return (
    <div className="panel-body">
      <div className="panel-scroll">
        <div className="content-column">
          <div className="newnew">
          <ArsiDeskborder size={122.429} size2={93.957}/>
          {/* <h1 className="page-title">New task</h1> */}
          {/* <p className="page-subtitle">{greetingLine}</p> */}
          </div>
          <div className="composer-card">
            <textarea
              className="composer-textarea"
              placeholder="Ask ArsiDesk to do a task..."
              maxLength={4000}
              value={prompt}
              onChange={(e) => onPromptChange(e.target.value)}
              onKeyDown={handleKeyDown}
              aria-label="Task instruction"
            />

            {contexts.length > 0 && (
              <div className="composer-left-tools" style={{ marginTop: 8 }}>
                {contexts.map((ctx) => (
                  <button
                    key={ctx}
                    type="button"
                    className="context-chip"
                    onClick={() => onRemoveContext(ctx)}
                    title="Click to remove context"
                  >
                    <span>{ctx}</span>
                    <span aria-hidden="true">×</span>
                  </button>
                ))}
              </div>
            )}

            <div ref={footerRef} className="composer-footer">
              {openMenu && (
                <div
                  className="popover-backdrop"
                  aria-hidden="true"
                  onClick={() => setOpenMenu(null)}
                />
              )}
              <input
                ref={fileInputRef}
                type="file"
                multiple
                hidden
                onChange={handleFileChange}
              />

              <div className="composer-left-actions">
                <button
                  type="button"
                  className="composer-plus-btn"
                  onClick={() => fileInputRef.current?.click()}
                  title="Add context"
                  aria-label="Add context"
                >
                  <IconNewTask size={14} />
                </button>

                {/* <div className="composer-picker-wrap">
                  <button
                    type="button"
                    className={`composer-picker-btn ${activeApproval.danger ? 'danger' : ''}`}
                    onClick={() =>
                      setOpenMenu((prev) => (prev === 'permission' ? null : 'permission'))
                    }
                    aria-expanded={openMenu === 'permission'}
                    aria-haspopup="menu"
                    title="ArsiDesk action approval"
                  >
                    <ApprovalModeIcon mode={approvalMode} />
                    <span>{activeApproval.label}</span>
                    <IconChevronDown size={11} />
                  </button>

                  {openMenu === 'permission' && (
                    <div
                      className="composer-popover-menu permission-popover"
                      role="menu"
                      aria-label="How should ArsiDesk actions be approved?"
                    >
                      <div className="composer-popover-header">
                        <span>How should ArsiDesk actions be approved?</span>
                      </div>
                      {APPROVAL_OPTIONS.map((option) => {
                        const isSelected = option.id === approvalMode;
                        return (
                          <button
                            key={option.id}
                            type="button"
                            role="menuitemradio"
                            aria-checked={isSelected}
                            className={`composer-popover-item ${isSelected ? 'selected' : ''} ${
                              option.danger ? 'danger' : ''
                            }`}
                            onClick={() => {
                              onUpdateSettings({ approvalMode: option.id });
                              setOpenMenu(null);
                            }}
                          >
                            <span className="composer-popover-icon">
                              <ApprovalModeIcon mode={option.id} />
                            </span>
                            <span className="composer-popover-text">
                              <span className="composer-popover-title">{option.label}</span>
                              <span className="composer-popover-desc">{option.description}</span>
                            </span>
                            <span className="composer-popover-check">
                              {isSelected && <IconCheck size={12} />}
                            </span>
                          </button>
                        );
                      })
                      )}
                    </div>
                  )}
                </div> */}
              </div>

              <div className="composer-submit-group">
                <div className="composer-picker-wrap">
                  <button
                    type="button"
                    className="composer-picker-btn"
                    onClick={() =>
                      setOpenMenu((prev) => (prev === 'model' ? null : 'model'))
                    }
                    aria-expanded={openMenu === 'model'}
                    aria-haspopup="menu"
                    title="Select model"
                  >
                    {settings.model ? (
                      <ProviderIcon provider={activeModel.provider} size={13} />
                    ) : (
                      <ArsiDeskLogo size={14} />
                    )}
                    <span>{activeModel.id}</span>
                    <IconChevronDown size={11} />
                  </button>

                  {openMenu === 'model' && (
                    <div
                      className="composer-popover-menu model-popover"
                      role="menu"
                      aria-label="Select model"
                    >
                      <div className="model-popover-search-wrap">
                        <input
                          type="text"
                          className="model-popover-search"
                          placeholder="Search available models..."
                          value={modelSearch}
                          onChange={(e) => setModelSearch(e.target.value)}
                          autoFocus
                        />
                      </div>

                      {filteredModelOptions.length === 0 ? (
                        <div className="composer-popover-header">
                          {modelOptions.length === 0
                            ? 'Save an API key in Settings to load models.'
                            : 'No matching models found.'}
                        </div>
                      ) : (
                        filteredModelOptions.map((modelOption) => {
                        const isSelected =
                          activeModel.id === modelOption.id &&
                          activeModel.provider.toLowerCase() === modelOption.provider.toLowerCase();
                        return (
                          <button
                            key={`${modelOption.provider}:${modelOption.id}`}
                            type="button"
                            role="menuitemradio"
                            aria-checked={isSelected}
                            className={`composer-popover-item compact ${isSelected ? 'selected' : ''}`}
                            onClick={() => {
                              onUpdateSettings({
                                provider: modelOption.provider,
                                model: modelOption.id,
                              });
                              setOpenMenu(null);
                            }}
                          >
                            <span className="model-option-left">
                              <ProviderIcon provider={modelOption.provider} size={13} />
                              <span className="composer-popover-title">{modelOption.id}</span>
                            </span>
                            <span className="composer-popover-check">
                              {isSelected && <IconCheck size={12} />}
                            </span>
                          </button>
                        );
                      })
                      )}
                    </div>
                  )}
                </div>

                <button
                  type="button"
                  className={`dictate-btn ${isListening ? 'listening' : ''}`}
                  onClick={toggleListening}
                  disabled={!isSupported}
                  title={isListening ? 'Stop dictation' : 'Dictate'}
                  aria-label={isListening ? 'Stop dictation' : 'Dictate'}
                  aria-pressed={isListening}
                >
                  <IconMic size={13} />
                </button>
                <button
                  type="button"
                  className="btn-primary"
                  disabled={!prompt.trim()}
                  onClick={onSubmitTask}
                  aria-label="Send task"
                >
                  <IconArrowUp size={13} />
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      <aside className="inspector" aria-label="Task details">
        <div>
          <h3 className="inspector-section-title">Applications</h3>
          <div className="app-chip-list">
            {SUPPORTED_APPS.map((app) => (
              <span key={app} className="app-chip">
                <AppToolBadge app={app} />
                <span>{app}</span>
              </span>
            ))}
          </div>
        </div>

        <div>
          <h3 className="inspector-section-title">Context</h3>
          <button
            type="button"
            className="btn-secondary"
            style={{ width: '100%', justifyContent: 'flex-start' }}
            onClick={() => fileInputRef.current?.click()}
          >
            <IconNewTask size={12} />
            <span>Add files or instructions</span>
          </button>
        </div>

        <div className="whats-new-card">
          <span className="micro-badge">NEW</span>
          <div style={{ fontSize: 13, fontWeight: 500, marginTop: 6, marginBottom: 4 }}>
            Verified Trace Replay
          </div>
          <p style={{ margin: 0, fontSize: 12, lineHeight: '18px', color: 'var(--text-secondary)' }}>
            Replay successful, verified tasks in Traces with current policy checks applied.
          </p>
        </div>
      </aside>
    </div>
  );
}
