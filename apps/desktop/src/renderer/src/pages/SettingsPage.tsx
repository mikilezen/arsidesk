import { useEffect, useMemo, useRef, useState } from 'react';
import type {
  AppSettings,
  ProviderCatalogEntry,
  ProviderKeyStatus,
  SupportedLanguage,
  ThemeMode,
} from '../types';
import { IconCheck, IconChevronDown, IconPlus, IconTrash, ProviderIcon } from '../components/Icons';
import { ModelPicker } from '../components/ModelPicker';

interface ProviderKeyTestResult {
  valid: boolean;
  message: string;
  models?: string[];
}

interface SettingsPageProps {
  settings: AppSettings;
  onUpdateSettings: (patch: Partial<AppSettings>) => void;
  providerCatalog: ProviderCatalogEntry[];
  providerKeyStatus: Record<string, ProviderKeyStatus>;
  providerModelErrors?: Record<string, string | null>;
  onSetProviderKey: (providerId: string, apiKey: string) => Promise<void>;
  onTestProviderKey: (
    providerId: string,
    draftKey?: string
  ) => Promise<ProviderKeyTestResult>;
  onResetSettings: () => void;
}

const LANGUAGES: SupportedLanguage[] = ['English', 'Amharic', 'Afaan Oromoo', 'Tigrinya'];

const FALLBACK_PROVIDERS: ProviderCatalogEntry[] = [
  {
    id: 'gemini',
    name: 'Gemini',
    description: 'Google Gemini models (pre-installed).',
    installedByDefault: true,
    models: [],
    configured: false,
  },
  {
    id: 'anthropic',
    name: 'Anthropic',
    description: 'Anthropic Claude models.',
    installedByDefault: false,
    models: [],
    configured: false,
  },
  {
    id: 'openai',
    name: 'OpenAI',
    description: 'OpenAI GPT and reasoning models.',
    installedByDefault: false,
    models: [],
    configured: false,
  },
  {
    id: 'groq',
    name: 'Groq',
    description: 'Ultra-fast inference via Groq Cloud.',
    installedByDefault: false,
    models: [],
    configured: false,
  },
  {
    id: 'openrouter',
    name: 'OpenRouter',
    description: 'Unified gateway to multiple model providers.',
    installedByDefault: false,
    models: [],
    configured: false,
  },
  {
    id: 'nvidia',
    name: 'NVIDIA',
    description: 'NVIDIA NIM inference API (OpenAI-compatible).',
    installedByDefault: false,
    models: [],
    configured: false,
  },
];

export function SettingsPage({
  settings,
  onUpdateSettings,
  providerCatalog,
  providerKeyStatus,
  providerModelErrors,
  onSetProviderKey,
  onTestProviderKey,
  onResetSettings,
}: SettingsPageProps) {
  const [keyDrafts, setKeyDrafts] = useState<Record<string, string>>({});
  const [savingProvider, setSavingProvider] = useState<string | null>(null);
  const [testingProvider, setTestingProvider] = useState<string | null>(null);
  const [testResults, setTestResults] = useState<Record<string, ProviderKeyTestResult | undefined>>({});
  const [confirmRemoveProvider, setConfirmRemoveProvider] = useState<ProviderCatalogEntry | null>(null);
  const [providerMenuOpen, setProviderMenuOpen] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const providerWrapRef = useRef<HTMLDivElement>(null);
  const moreWrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!moreOpen && !providerMenuOpen) return;
    const onMouseDown = (e: MouseEvent) => {
      if (moreWrapRef.current && !moreWrapRef.current.contains(e.target as Node)) {
        setMoreOpen(false);
      }
      if (providerWrapRef.current && !providerWrapRef.current.contains(e.target as Node)) {
        setProviderMenuOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setMoreOpen(false);
        setProviderMenuOpen(false);
      }
    };
    window.addEventListener('mousedown', onMouseDown);
    window.addEventListener('keydown', onKeyDown);
    return () => {
      window.removeEventListener('mousedown', onMouseDown);
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [moreOpen, providerMenuOpen]);

  const providers = providerCatalog.length > 0 ? providerCatalog : FALLBACK_PROVIDERS;
  const installedIds = useMemo(() => {
    const list = settings.installedProviders;
    if (list && list.length > 0) return list.map((id) => id.toLowerCase());
    return providers.filter((p) => p.installedByDefault).map((p) => p.id.toLowerCase());
  }, [settings.installedProviders, providers]);

  const installedProviders = providers.filter((p) =>
    installedIds.includes(p.id.toLowerCase())
  );
  const availableMoreProviders = providers.filter(
    (p) => !installedIds.includes(p.id.toLowerCase())
  );

  const activeProviderEntry =
    installedProviders.find(
      (p) => p.id.toLowerCase() === settings.provider.toLowerCase()
    ) ?? installedProviders[0];
  const activeModels = activeProviderEntry?.models ?? [];
  const activeModelOptions = useMemo(
    () =>
      activeModels.map((id) => ({
        id,
        provider: activeProviderEntry?.id ?? settings.provider,
        providerName: activeProviderEntry?.name || activeProviderEntry?.id,
      })),
    [activeModels, activeProviderEntry, settings.provider]
  );

  const handleToggleInstall = (entry: ProviderCatalogEntry) => {
    const id = entry.id.toLowerCase();
    const isInstalled = installedIds.includes(id);
    if (isInstalled) {
      if (installedIds.length <= 1) return;
      const nextInstalled = installedIds.filter((item) => item !== id);
      const nextProvider =
        settings.provider.toLowerCase() === id
          ? (nextInstalled[0] ?? 'gemini')
          : settings.provider;
      const nextEntry = providers.find((p) => p.id.toLowerCase() === nextProvider);
      const nextModels = nextEntry?.models ?? [];
      onUpdateSettings({
        installedProviders: nextInstalled,
        provider: nextProvider,
        model:
          settings.provider.toLowerCase() === id
            ? (nextModels[0] ?? '')
            : settings.model,
      });
    } else {
      const nextInstalled = [...installedIds, id];
      onUpdateSettings({
        installedProviders: nextInstalled,
        provider: entry.id,
        model: entry.models[0] ?? settings.model ?? '',
      });
    }
  };

  const handleSaveKey = async (providerId: string) => {
    const draft = (keyDrafts[providerId] ?? '').trim();
    if (!draft) return;
    setSavingProvider(providerId);
    try {
      await onSetProviderKey(providerId, draft);
      setKeyDrafts((prev) => ({ ...prev, [providerId]: '' }));
    } finally {
      setSavingProvider(null);
    }
  };

  const handleClearKey = async (providerId: string) => {
    setSavingProvider(providerId);
    try {
      await onSetProviderKey(providerId, '');
      setKeyDrafts((prev) => ({ ...prev, [providerId]: '' }));
      setTestResults((prev) => ({ ...prev, [providerId]: undefined }));
    } finally {
      setSavingProvider(null);
    }
  };

  const handleTestKey = async (providerId: string) => {
    setTestingProvider(providerId);
    try {
      const result = await onTestProviderKey(providerId, keyDrafts[providerId]);
      setTestResults((prev) => ({ ...prev, [providerId]: result }));
    } catch {
      setTestResults((prev) => ({
        ...prev,
        [providerId]: { valid: false, message: 'Failed to check API key' },
      }));
    } finally {
      setTestingProvider(null);
    }
  };
  return (
    <div className="panel-body">
      <div className="panel-scroll">
        <div className="content-column">
          <h1 className="page-title">Settings</h1>
          <p className="page-subtitle">
            Configure appearance, input language, model provider, and action safeguards.
          </p>

          <h2 className="section-heading">Appearance</h2>
          <div className="settings-group">
            <div className="settings-row">
              <div>
                <div className="settings-label">Theme</div>
                <div className="settings-desc">
                  Switch between Linear-native Dark and Light surfaces.
                </div>
              </div>
              <div className="segmented-control" role="group" aria-label="Theme">
                {(['dark', 'light'] as ThemeMode[]).map((mode) => (
                  <button
                    key={mode}
                    type="button"
                    className={`segment-btn ${settings.theme === mode ? 'active' : ''}`}
                    onClick={() => onUpdateSettings({ theme: mode })}
                  >
                    {mode === 'dark' ? 'Dark' : 'Light'}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <h2 className="section-heading">Language &amp; Model</h2>
          <div className="settings-group">
            <div className="settings-row">
              <div>
                <div className="settings-label">Instruction language</div>
                <div className="settings-desc">
                  Supported text and voice input language.
                </div>
              </div>
              <select
                className="select-input"
                aria-label="Instruction language"
                value={settings.language}
                onChange={(e) =>
                  onUpdateSettings({ language: e.target.value as SupportedLanguage })
                }
              >
                {LANGUAGES.map((lang) => (
                  <option key={lang} value={lang}>
                    {lang}
                  </option>
                ))}
              </select>
            </div>

            <div className="settings-row">
              <div>
                <div className="settings-label">Language model provider</div>
                <div className="settings-desc">
                  Active installed provider used by the task planner.
                </div>
              </div>
              <div className="provider-select-wrap" ref={providerWrapRef}>
                <button
                  type="button"
                  className="composer-picker-btn"
                  onClick={() => setProviderMenuOpen((prev) => !prev)}
                  aria-expanded={providerMenuOpen}
                  aria-haspopup="menu"
                  aria-label="Language model provider"
                >
                  <ProviderIcon provider={activeProviderEntry?.id ?? settings.provider} size={13} />
                  <span>{activeProviderEntry?.name || activeProviderEntry?.id || settings.provider}</span>
                  <IconChevronDown size={11} />
                </button>

                {providerMenuOpen && (
                  <div
                    className="provider-select-menu"
                    role="menu"
                    aria-label="Language model provider"
                  >
                    {installedProviders.map((entry) => {
                      const isSelected =
                        (activeProviderEntry?.id ?? settings.provider).toLowerCase() ===
                        entry.id.toLowerCase();
                      return (
                        <button
                          key={entry.id}
                          type="button"
                          role="menuitemradio"
                          aria-checked={isSelected}
                          className={`composer-popover-item compact ${isSelected ? 'selected' : ''}`}
                          onClick={() => {
                            onUpdateSettings({
                              provider: entry.id,
                              model: entry.models[0] ?? '',
                            });
                            setProviderMenuOpen(false);
                          }}
                        >
                          <span className="model-option-left">
                            <ProviderIcon provider={entry.id} size={13} />
                            <span className="composer-popover-title">{entry.name || entry.id}</span>
                          </span>
                          <span className="composer-popover-check">
                            {isSelected && <IconCheck size={12} />}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>

            {activeProviderEntry && (
              <div className="settings-row">
                <div>
                  <div className="settings-label">Model</div>
                  <div className="settings-desc">
                    Top frontier models from {activeProviderEntry.name || activeProviderEntry.id} API.
                  </div>
                </div>
                {activeModels.length > 0 ? (
                  <ModelPicker
                    selectedModel={settings.model || activeModels[0]}
                    selectedProvider={activeProviderEntry.id}
                    options={activeModelOptions}
                    onSelect={(opt) => onUpdateSettings({ model: opt.id })}
                    direction="down"
                    ariaLabel="Model"
                    maxTopVisible={5}
                  />
                ) : (
                  <span className="settings-desc">
                    {providerModelErrors?.[activeProviderEntry.id]
                      ? `Failed to load models: ${providerModelErrors[activeProviderEntry.id]}`
                      : 'Save an API key below to load models.'}
                  </span>
                )}
              </div>
            )}
          </div>

          <div className="provider-section-header">
            <h2 className="section-heading" style={{ margin: 0 }}>
              Provider Library &amp; API Keys
            </h2>
            {availableMoreProviders.length > 0 && (
              <div className="provider-more-wrap" ref={moreWrapRef}>
                <button
                  type="button"
                  className="btn-secondary"
                  style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}
                  onClick={() => setMoreOpen((prev) => !prev)}
                  aria-expanded={moreOpen}
                  aria-haspopup="menu"
                >
                  <IconPlus size={13} />
                  <span>More</span>
                  <IconChevronDown size={11} />
                </button>

                {moreOpen && (
                  <div
                    className="provider-more-menu"
                    role="menu"
                    aria-label="Add provider"
                  >
                    {availableMoreProviders.map((entry) => {
                      const keyStatus = providerKeyStatus[entry.id];
                      const isConfigured = keyStatus?.configured ?? entry.configured;
                      return (
                        <button
                          key={entry.id}
                          type="button"
                          role="menuitem"
                          className="provider-more-item"
                          onClick={() => {
                            handleToggleInstall(entry);
                            setMoreOpen(false);
                          }}
                        >
                          <ProviderIcon provider={entry.id} size={15} />
                          <span className="provider-more-item-text">
                            <span className="settings-label">
                              {entry.name || entry.id}
                              {isConfigured ? ' · Key saved' : ''}
                            </span>
                            <span className="settings-desc" style={{ marginTop: 0 }}>
                              {entry.description || `${entry.id} provider`}
                            </span>
                          </span>
                          <IconPlus size={13} />
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            )}
          </div>

          <div className="settings-group">
            {installedProviders.map((entry) => {
              const keyStatus = providerKeyStatus[entry.id];
              const isConfigured = keyStatus?.configured ?? entry.configured;
              const isSaving = savingProvider === entry.id;
              const isTesting = testingProvider === entry.id;
              const hasDraft = Boolean((keyDrafts[entry.id] ?? '').trim());
              const testResult = testResults[entry.id];

              return (
                <div key={entry.id} className="provider-library-item">
                  <div className="settings-row" style={{ borderBottom: 'none' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                      <ProviderIcon provider={entry.id} size={16} />
                      <div>
                        <div className="settings-label" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                          <span>{entry.name || entry.id}</span>
                          <span className="provider-badge">Added</span>
                          {isConfigured && (
                            <span className="provider-badge configured">
                              <span>Key saved{keyStatus?.masked ? ` (${keyStatus.masked})` : ''}</span>
                              <button
                                type="button"
                                className="provider-badge-delete"
                                disabled={isSaving}
                                onClick={() => void handleClearKey(entry.id)}
                                title={`Delete ${entry.name || entry.id} API key`}
                                aria-label={`Delete ${entry.name || entry.id} API key`}
                              >
                                <IconTrash size={11} />
                              </button>
                            </span>
                          )}
                        </div>
                        <div className="settings-desc">
                          {entry.description || `${entry.id} provider`}
                        </div>
                      </div>
                    </div>
                    <button
                      type="button"
                      className="btn-secondary"
                      disabled={installedIds.length <= 1}
                      onClick={() => {
                        if (isConfigured) {
                          setConfirmRemoveProvider(entry);
                        } else {
                          handleToggleInstall(entry);
                        }
                      }}
                      title={`Remove ${entry.name || entry.id}`}
                      aria-label={`Remove ${entry.name || entry.id}`}
                    >
                      Remove
                    </button>
                  </div>

                  <div className="provider-library-body">
                    <div className="provider-field-row">
                      <input
                        type="password"
                        className="settings-text-input"
                        placeholder={
                          isConfigured
                            ? `Update ${entry.name || entry.id} API key...`
                            : `Enter ${entry.name || entry.id} API key...`
                        }
                        value={keyDrafts[entry.id] ?? ''}
                        onChange={(e) =>
                          setKeyDrafts((prev) => ({ ...prev, [entry.id]: e.target.value }))
                        }
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' && (keyDrafts[entry.id] ?? '').trim()) {
                            e.preventDefault();
                            void handleSaveKey(entry.id);
                          }
                        }}
                        aria-label={`${entry.name || entry.id} API key`}
                      />
                      <button
                        type="button"
                        className="btn-secondary"
                        disabled={isTesting || (!hasDraft && !isConfigured)}
                        onClick={() => void handleTestKey(entry.id)}
                      >
                        {isTesting ? 'Testing...' : 'Test API Key'}
                      </button>
                      <button
                        type="button"
                        className="btn-primary"
                        disabled={isSaving || !hasDraft}
                        onClick={() => void handleSaveKey(entry.id)}
                        title={isSaving ? 'Saving...' : 'Save key'}
                        aria-label={isSaving ? 'Saving...' : 'Save key'}
                      >
                        <IconCheck size={14} />
                      </button>
                    </div>
                    <div
                      className={`provider-test-status ${
                        testResult ? (testResult.valid ? 'valid' : 'invalid') : ''
                      }`}
                    >
                      {isTesting
                        ? 'Checking API key...'
                        : testResult
                          ? testResult.message
                          : 'Not tested'}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          <h2 className="section-heading">Policy &amp; Safety</h2>
          <div className="settings-group">
            <div className="settings-row">
              <div>
                <div className="settings-label">Allow Replace / Delete actions</div>
                <div className="settings-desc">
                  Disabled by default. Even when enabled, each action requires individual approval.
                </div>
              </div>
              <button
                type="button"
                className={`btn-secondary`}
                onClick={() =>
                  onUpdateSettings({ allowReplaceDelete: !settings.allowReplaceDelete })
                }
              >
                {settings.allowReplaceDelete ? 'Enabled (Approval required)' : 'Disabled'}
              </button>
            </div>
            <div className="settings-row">
              <div>
                <div className="settings-label">Reset settings</div>
                <div className="settings-desc">
                  Clear saved preferences and start fresh with the top model from your configured provider.
                </div>
              </div>
              <button
                type="button"
                className="btn-secondary"
                onClick={onResetSettings}
              >
                Reset
              </button>
            </div>
          </div>
        </div>
      </div>

      {confirmRemoveProvider && (
        <div className="settings-confirm-toast" role="alertdialog" aria-label="Confirm remove provider">
          <div className="settings-confirm-toast-text">
            Are you sure you want to remove{' '}
            <strong>{confirmRemoveProvider.name || confirmRemoveProvider.id}</strong> and delete its saved API key?
          </div>
          <div className="settings-confirm-toast-actions">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setConfirmRemoveProvider(null)}
            >
              Cancel
            </button>
            <button
              type="button"
              className="btn-toast-remove"
              onClick={async () => {
                const target = confirmRemoveProvider;
                setConfirmRemoveProvider(null);
                await handleClearKey(target.id);
                handleToggleInstall(target);
              }}
            >
              Remove
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
