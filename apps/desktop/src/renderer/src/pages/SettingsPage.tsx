import { useState } from 'react';
import type {
  AppSettings,
  ProviderCatalogEntry,
  ProviderKind,
  SupportedLanguage,
  ThemeMode,
} from '../types';
import type { ElectronProviderConfig } from '../vite-env.d';
import { IconMoon, IconSun, ProviderIcon } from '../components/Icons';

interface SettingsPageProps {
  settings: AppSettings;
  onUpdateSettings: (patch: Partial<AppSettings>) => void;
  providerCatalog: ProviderCatalogEntry[];
  onProvidersUpdated: (providers: ElectronProviderConfig[]) => void;
}

const LANGUAGES: SupportedLanguage[] = ['English', 'Amharic', 'Afaan Oromoo', 'Tigrinya'];

type ProviderEntryView = ProviderCatalogEntry & {
  api_key_hint?: string | null;
  base_url?: string | null;
};

interface AgentProviderPayload {
  id: string;
  label?: string | null;
  kind?: ProviderKind | string | null;
  installed?: boolean;
  base_url?: string | null;
  baseUrl?: string | null;
  models?: string[];
  configured?: boolean;
  api_key_hint?: string | null;
  apiKeyPreview?: string | null;
}

function toElectronProviders(providers: AgentProviderPayload[]): ElectronProviderConfig[] {
  return providers.map((p) => ({
    id: p.id,
    label: p.label || p.id,
    kind: (p.kind as ProviderKind) || 'openai-compatible',
    installed: p.installed !== false,
    baseUrl: p.base_url ?? p.baseUrl ?? undefined,
    models: Array.isArray(p.models) ? p.models : [],
    hasApiKey: Boolean(p.configured),
    apiKeyPreview: p.api_key_hint ?? p.apiKeyPreview ?? undefined,
  }));
}

async function readApiError(resp: Response, fallback: string): Promise<string> {
  try {
    const data = (await resp.json()) as { detail?: unknown; message?: unknown };
    if (typeof data.detail === 'string' && data.detail.trim()) return data.detail;
    if (typeof data.message === 'string' && data.message.trim()) return data.message;
  } catch {
    // Ignore non-JSON error bodies
  }
  return fallback;
}

export function SettingsPage({
  settings,
  onUpdateSettings,
  providerCatalog,
  onProvidersUpdated,
}: SettingsPageProps) {
  const [apiKeyDrafts, setApiKeyDrafts] = useState<Record<string, string>>({});
  const [showKeyMap, setShowKeyMap] = useState<Record<string, boolean>>({});
  const [hintOverrides, setHintOverrides] = useState<Record<string, string | null>>({});
  const [baseUrlDrafts, setBaseUrlDrafts] = useState<Record<string, string>>({});
  const [modelsDrafts, setModelsDrafts] = useState<Record<string, string>>({});
  const [savingId, setSavingId] = useState<string | null>(null);
  const [testingId, setTestingId] = useState<string | null>(null);
  const [restarting, setRestarting] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  const [showCustomForm, setShowCustomForm] = useState(false);
  const [customId, setCustomId] = useState('');
  const [customLabel, setCustomLabel] = useState('');
  const [customKind, setCustomKind] = useState<ProviderKind>('openai-compatible');
  const [customBaseUrl, setCustomBaseUrl] = useState('');
  const [customApiKey, setCustomApiKey] = useState('');
  const [customModels, setCustomModels] = useState('');

  const catalogEntries = providerCatalog as ProviderEntryView[];
  const installedProviders = catalogEntries.filter((p) => p.installed !== false);
  const selectableProviders = installedProviders;
  const activeProviderEntry = selectableProviders.find(
    (entry) => entry.id.toLowerCase() === settings.provider.toLowerCase()
  );
  const activeProviderModels = activeProviderEntry?.models ?? [];

  const handleTestProvider = async (entry: ProviderEntryView) => {
    setTestingId(entry.id);
    setStatusMessage(null);
    try {
      const keyDraft = apiKeyDrafts[entry.id];
      const baseUrlDraft = baseUrlDrafts[entry.id];
      const trimmedKey = keyDraft?.trim() || undefined;
      const resolvedBaseUrl =
        baseUrlDraft !== undefined
          ? baseUrlDraft.trim() || undefined
          : (entry.baseUrl ?? entry.base_url ?? undefined);

      const conn = window.arsideskAgent
        ? await window.arsideskAgent.getConnection()
        : null;

      if (conn) {
        const resp = await fetch(
          `${conn.baseUrl}/providers/${encodeURIComponent(entry.id)}/test`,
          {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              Authorization: `Bearer ${conn.token}`,
            },
            body: JSON.stringify({
              api_key: trimmedKey ?? null,
              base_url: resolvedBaseUrl ?? null,
            }),
          }
        );
        if (!resp.ok) {
          throw new Error(await readApiError(resp, 'Failed to test provider.'));
        }
        const result = (await resp.json()) as { ok?: boolean; message?: string };
        setStatusMessage(
          result.message ||
            (result.ok ? 'Connection succeeded.' : 'Connection failed.')
        );
        return;
      }

      if (window.arsideskProviders) {
        const result = await window.arsideskProviders.test({
          id: entry.id,
          apiKey: trimmedKey,
          baseUrl: resolvedBaseUrl,
        });
        setStatusMessage(result.message);
        return;
      }

      setStatusMessage('Agent connection is unavailable.');
    } catch (err) {
      setStatusMessage(err instanceof Error ? err.message : 'Failed to test provider.');
    } finally {
      setTestingId(null);
    }
  };

  const handleSaveProvider = async (entry: ProviderEntryView) => {
    setSavingId(entry.id);
    setStatusMessage(null);
    try {
      const keyDraft = apiKeyDrafts[entry.id];
      const trimmedKey = keyDraft?.trim() || undefined;
      const baseUrlDraft = baseUrlDrafts[entry.id];
      const resolvedBaseUrl =
        baseUrlDraft !== undefined
          ? baseUrlDraft.trim() || undefined
          : (entry.baseUrl ?? entry.base_url ?? undefined);
      const modelsDraft = modelsDrafts[entry.id];
      const parsedModels =
        modelsDraft !== undefined
          ? modelsDraft
              .split(',')
              .map((m) => m.trim())
              .filter(Boolean)
          : entry.models;

      const conn = window.arsideskAgent
        ? await window.arsideskAgent.getConnection()
        : null;
      let agentProviders: AgentProviderPayload[] | null = null;

      if (conn) {
        const resp = await fetch(
          `${conn.baseUrl}/providers/${encodeURIComponent(entry.id)}/config`,
          {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              Authorization: `Bearer ${conn.token}`,
            },
            body: JSON.stringify({
              api_key: trimmedKey ?? null,
              base_url: resolvedBaseUrl ?? null,
              models: parsedModels,
              label: entry.label || entry.id,
              kind: (entry.kind as ProviderKind) || 'openai-compatible',
              enabled: true,
            }),
          }
        );
        if (!resp.ok) {
          throw new Error(await readApiError(resp, 'Failed to save provider.'));
        }
        const data = (await resp.json()) as { providers?: AgentProviderPayload[] };
        agentProviders = data.providers ?? null;
        const matched = agentProviders?.find(
          (p) => p.id.toLowerCase() === entry.id.toLowerCase()
        );
        if (matched) {
          setHintOverrides((prev) => ({
            ...prev,
            [entry.id]: matched.api_key_hint ?? null,
          }));
        }
      }

      if (window.arsideskProviders) {
        const updated = await window.arsideskProviders.upsert({
          id: entry.id,
          label: entry.label || entry.id,
          kind: (entry.kind as ProviderKind) || 'openai-compatible',
          installed: true,
          apiKey: trimmedKey,
          baseUrl: resolvedBaseUrl,
          models: parsedModels,
        });
        onProvidersUpdated(updated);
      } else if (agentProviders) {
        onProvidersUpdated(toElectronProviders(agentProviders));
      } else if (!conn) {
        throw new Error('Agent connection is unavailable.');
      }

      setApiKeyDrafts((prev) => ({ ...prev, [entry.id]: '' }));
      setShowKeyMap((prev) => ({ ...prev, [entry.id]: false }));
      setStatusMessage(`Saved ${entry.label || entry.id} configuration.`);
    } catch (err) {
      setStatusMessage(err instanceof Error ? err.message : 'Failed to save provider.');
    } finally {
      setSavingId(null);
    }
  };

  const handleClearApiKey = async (entry: ProviderEntryView) => {
    setSavingId(entry.id);
    setStatusMessage(null);
    try {
      const conn = window.arsideskAgent
        ? await window.arsideskAgent.getConnection()
        : null;
      let agentProviders: AgentProviderPayload[] | null = null;

      if (conn) {
        const resp = await fetch(
          `${conn.baseUrl}/providers/${encodeURIComponent(entry.id)}/config`,
          {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              Authorization: `Bearer ${conn.token}`,
            },
            body: JSON.stringify({ clear_api_key: true }),
          }
        );
        if (!resp.ok) {
          throw new Error(await readApiError(resp, 'Failed to clear API key.'));
        }
        const data = (await resp.json()) as { providers?: AgentProviderPayload[] };
        agentProviders = data.providers ?? null;
      }

      if (window.arsideskProviders) {
        const updated = await window.arsideskProviders.upsert({
          id: entry.id,
          clearApiKey: true,
        });
        onProvidersUpdated(updated);
      } else if (agentProviders) {
        onProvidersUpdated(toElectronProviders(agentProviders));
      } else if (!conn) {
        throw new Error('Agent connection is unavailable.');
      }

      setApiKeyDrafts((prev) => ({ ...prev, [entry.id]: '' }));
      setShowKeyMap((prev) => ({ ...prev, [entry.id]: false }));
      setHintOverrides((prev) => ({ ...prev, [entry.id]: null }));
      setStatusMessage(`Cleared API key for ${entry.label || entry.id}.`);
    } catch (err) {
      setStatusMessage(err instanceof Error ? err.message : 'Failed to clear API key.');
    } finally {
      setSavingId(null);
    }
  };

  const handleRemoveProvider = async (entry: ProviderEntryView) => {
    if (!window.arsideskProviders) return;
    setSavingId(entry.id);
    setStatusMessage(null);
    try {
      const updated = await window.arsideskProviders.remove(entry.id);
      onProvidersUpdated(updated);
      setStatusMessage(`Removed ${entry.label || entry.id}.`);
    } catch (err) {
      setStatusMessage(err instanceof Error ? err.message : 'Failed to remove provider.');
    } finally {
      setSavingId(null);
    }
  };

  const handleAddCustomProvider = async () => {
    const id = customId.trim().toLowerCase();
    if (!id) {
      setStatusMessage('Enter a provider ID (e.g., deepseek or ollama).');
      return;
    }
    setSavingId('__custom__');
    setStatusMessage(null);
    try {
      const models = customModels
        .split(',')
        .map((m) => m.trim())
        .filter(Boolean);
      const resolvedModels = models.length > 0 ? models : ['gpt-4.1-mini'];
      const resolvedLabel = customLabel.trim() || id;
      const resolvedBaseUrl = customBaseUrl.trim() || undefined;
      const resolvedApiKey = customApiKey.trim() || undefined;

      const conn = window.arsideskAgent
        ? await window.arsideskAgent.getConnection()
        : null;
      let agentProviders: AgentProviderPayload[] | null = null;

      if (conn) {
        const resp = await fetch(
          `${conn.baseUrl}/providers/${encodeURIComponent(id)}/config`,
          {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              Authorization: `Bearer ${conn.token}`,
            },
            body: JSON.stringify({
              label: resolvedLabel,
              kind: customKind,
              base_url: resolvedBaseUrl ?? null,
              api_key: resolvedApiKey ?? null,
              models: resolvedModels,
              enabled: true,
            }),
          }
        );
        if (!resp.ok) {
          throw new Error(await readApiError(resp, 'Failed to add custom provider.'));
        }
        const data = (await resp.json()) as { providers?: AgentProviderPayload[] };
        agentProviders = data.providers ?? null;
      }

      if (window.arsideskProviders) {
        const updated = await window.arsideskProviders.upsert({
          id,
          label: resolvedLabel,
          kind: customKind,
          installed: true,
          baseUrl: resolvedBaseUrl,
          apiKey: resolvedApiKey,
          models: resolvedModels,
        });
        onProvidersUpdated(updated);
      } else if (agentProviders) {
        onProvidersUpdated(toElectronProviders(agentProviders));
      } else if (!conn) {
        throw new Error('Agent connection is unavailable.');
      }

      setCustomId('');
      setCustomLabel('');
      setCustomKind('openai-compatible');
      setCustomBaseUrl('');
      setCustomApiKey('');
      setCustomModels('');
      setShowCustomForm(false);
      setStatusMessage(`Added custom provider "${id}".`);
    } catch (err) {
      setStatusMessage(err instanceof Error ? err.message : 'Failed to add custom provider.');
    } finally {
      setSavingId(null);
    }
  };

  const handleRestartFresh = async () => {
    setRestarting(true);
    setStatusMessage(null);
    try {
      localStorage.removeItem('arsidesk:settings');
      localStorage.removeItem('arsidesk:workspace');
      sessionStorage.clear();
      window.arsideskWindow?.setActiveTask(null);

      const conn = window.arsideskAgent
        ? await window.arsideskAgent.getConnection()
        : null;
      if (conn) {
        await fetch(`${conn.baseUrl}/memory/short-term`, {
          method: 'DELETE',
          headers: { Authorization: `Bearer ${conn.token}` },
        }).catch(() => undefined);
      }

      setApiKeyDrafts({});
      setShowKeyMap({});
      setHintOverrides({});
      setBaseUrlDrafts({});
      setModelsDrafts({});
      setCustomId('');
      setCustomLabel('');
      setCustomKind('openai-compatible');
      setCustomBaseUrl('');
      setCustomApiKey('');
      setCustomModels('');
      setShowCustomForm(false);

      window.location.reload();
    } finally {
      setRestarting(false);
    }
  };

  return (
    <div className="panel-body">
      <div className="panel-scroll">
        <div className="content-column">
          <h1 className="page-title">Settings</h1>
          <p className="page-subtitle">
            Configure appearance, input language, and system-stored API providers.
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
                    style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}
                    onClick={() => onUpdateSettings({ theme: mode })}
                  >
                    {mode === 'dark' ? <IconMoon size={13} /> : <IconSun size={13} />}
                    <span>{mode === 'dark' ? 'Dark' : 'Light'}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="settings-row">
              <div>
                <div className="settings-label">Active model</div>
                <div className="settings-desc">
                  Model selected for the active provider.
                </div>
              </div>
              <select
                className="select-input"
                aria-label="Active model"
                value={settings.model ?? activeProviderModels[0] ?? ''}
                disabled={activeProviderModels.length === 0}
                onChange={(e) => onUpdateSettings({ model: e.target.value })}
              >
                {activeProviderModels.length === 0 ? (
                  <option value="">No models configured</option>
                ) : (
                  activeProviderModels.map((modelName) => (
                    <option key={modelName} value={modelName}>
                      {modelName}
                    </option>
                  ))
                )}
              </select>
            </div>
          </div>

          <h2 className="section-heading">Language &amp; Active Model</h2>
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
                <div className="settings-label">Active provider</div>
                <div className="settings-desc">
                  Installed provider used by the task planner.
                </div>
              </div>
              <div className="segmented-control" role="group" aria-label="Model provider">
                {selectableProviders.map((entry) => (
                  <button
                    key={entry.id}
                    type="button"
                    className={`segment-btn ${
                      settings.provider.toLowerCase() === entry.id.toLowerCase() ? 'active' : ''
                    }`}
                    style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}
                    onClick={() =>
                      onUpdateSettings({
                        provider: entry.id,
                        model: entry.models[0] ?? '',
                      })
                    }
                  >
                    <ProviderIcon provider={entry.id} size={13} />
                    <span>{entry.label || entry.id}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="settings-row">
              <div>
                <div className="settings-label">Active model</div>
                <div className="settings-desc">
                  Model selected for the active provider.
                </div>
              </div>
              <select
                className="select-input"
                aria-label="Active model"
                value={settings.model ?? activeProviderModels[0] ?? ''}
                disabled={activeProviderModels.length === 0}
                onChange={(e) => onUpdateSettings({ model: e.target.value })}
              >
                {activeProviderModels.length === 0 ? (
                  <option value="">No models configured</option>
                ) : (
                  activeProviderModels.map((modelName) => (
                    <option key={modelName} value={modelName}>
                      {modelName}
                    </option>
                  ))
                )}
              </select>
            </div>
          </div>

          <div className="settings-section-header">
            <h2 className="section-heading" style={{ marginTop: 0, marginBottom: 0 }}>
              API Providers
            </h2>
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setShowCustomForm((prev) => !prev)}
            >
              {showCustomForm ? 'Close' : '+ Add Custom Provider'}
            </button>
          </div>
          <p className="settings-desc" style={{ marginBottom: 12 }}>
            API keys are encrypted in per-user system storage and never stored in plaintext or .env files.
          </p>

          {statusMessage && (
            <div className="settings-status-banner" role="status">
              {statusMessage}
            </div>
          )}

          {showCustomForm && (
            <div className="settings-group">
              <div className="provider-card">
                <div className="settings-label">New Custom Provider</div>
                <div className="provider-form-grid">
                  <input
                    type="text"
                    className="text-input"
                    placeholder="Provider ID (e.g. deepseek, ollama, vercel)"
                    value={customId}
                    onChange={(e) => setCustomId(e.target.value)}
                  />
                  <input
                    type="text"
                    className="text-input"
                    placeholder="Display name (e.g. DeepSeek)"
                    value={customLabel}
                    onChange={(e) => setCustomLabel(e.target.value)}
                  />
                  <select
                    className="select-input provider-form-full"
                    aria-label="Provider compatibility"
                    value={customKind}
                    onChange={(e) => setCustomKind(e.target.value as ProviderKind)}
                  >
                    <option value="openai-compatible">
                      OpenAI-Compatible (Vercel AI Gateway, Groq, OpenRouter, DeepSeek, Ollama)
                    </option>
                    <option value="anthropic">Anthropic (Claude / Anthropic-Compatible)</option>
                    <option value="openai">OpenAI</option>
                    <option value="gemini">Gemini</option>
                  </select>
                  <input
                    type="text"
                    className="text-input"
                    placeholder="Base URL (e.g. https://api.deepseek.com/v1)"
                    value={customBaseUrl}
                    onChange={(e) => setCustomBaseUrl(e.target.value)}
                  />
                  <input
                    type="password"
                    className="text-input"
                    placeholder="API Key (optional for local)"
                    value={customApiKey}
                    onChange={(e) => setCustomApiKey(e.target.value)}
                  />
                  <input
                    type="text"
                    className="text-input provider-form-full"
                    placeholder="Models (comma-separated, e.g. deepseek-chat, deepseek-reasoner)"
                    value={customModels}
                    onChange={(e) => setCustomModels(e.target.value)}
                  />
                </div>
                <div className="provider-card-actions">
                  <button
                    type="button"
                    className="btn-action"
                    disabled={savingId === '__custom__'}
                    onClick={() => void handleAddCustomProvider()}
                  >
                    {savingId === '__custom__' ? 'Adding...' : 'Add & Save'}
                  </button>
                </div>
              </div>
            </div>
          )}

          {installedProviders.length > 0 && (
            <div className="settings-group">
              {installedProviders.map((entry) => {
                const isActive =
                  settings.provider.toLowerCase() === entry.id.toLowerCase();
                const isBusy = savingId === entry.id;
                const keyDraft = apiKeyDrafts[entry.id] ?? '';
                const baseUrlDraft =
                  baseUrlDrafts[entry.id] ?? entry.baseUrl ?? entry.base_url ?? '';
                const modelsDraft =
                  modelsDrafts[entry.id] ?? entry.models.join(', ');
                const showKey = Boolean(showKeyMap[entry.id]);
                const keyHint =
                  hintOverrides[entry.id] !== undefined
                    ? hintOverrides[entry.id]
                    : (entry.api_key_hint ?? entry.apiKeyPreview ?? null);

                return (
                  <div key={entry.id} className="provider-card">
                    <div className="provider-card-header">
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        <ProviderIcon provider={entry.id} size={15} />
                        <span className="settings-label">
                          {entry.label || entry.id}
                        </span>
                        <span
                          className={`provider-badge ${
                            entry.configured ? 'configured' : 'missing'
                          }`}
                        >
                          {entry.configured ? 'Configured' : 'API key needed'}
                        </span>
                        {entry.configured && keyHint && (
                          <span className="provider-key-hint" title="Masked API key hint">
                            {keyHint}
                          </span>
                        )}
                        {isActive && (
                          <span className="provider-badge active">Active</span>
                        )}
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                        {!isActive && (
                          <button
                            type="button"
                            className="btn-secondary"
                            onClick={() =>
                              onUpdateSettings({
                                provider: entry.id,
                                model: entry.models[0] ?? '',
                              })
                            }
                          >
                            Use
                          </button>
                        )}
                        <button
                          type="button"
                          className="btn-secondary"
                          disabled={isBusy}
                          onClick={() => void handleRemoveProvider(entry)}
                        >
                          Remove
                        </button>
                      </div>
                    </div>

                    <div className="provider-form-grid">
                      <div className="provider-key-row">
                        <input
                          type={showKey ? 'text' : 'password'}
                          className="text-input"
                          placeholder={
                            entry.configured
                              ? keyHint
                                ? `Saved (${keyHint}) — enter new key to replace`
                                : 'Saved — enter new key to replace'
                              : `Enter ${entry.label || entry.id} API key`
                          }
                          value={keyDraft}
                          onChange={(e) =>
                            setApiKeyDrafts((prev) => ({
                              ...prev,
                              [entry.id]: e.target.value,
                            }))
                          }
                        />
                        <button
                          type="button"
                          className="btn-secondary"
                          onClick={() =>
                            setShowKeyMap((prev) => ({
                              ...prev,
                              [entry.id]: !showKey,
                            }))
                          }
                        >
                          {showKey ? 'Hide' : 'Show'}
                        </button>
                      </div>

                      {(entry.kind === 'openai' ||
                        entry.kind === 'openai-compatible' ||
                        entry.kind === 'anthropic') && (
                        <input
                          type="text"
                          className="text-input"
                          placeholder="Base URL (optional, default OpenAI)"
                          value={baseUrlDraft}
                          onChange={(e) =>
                            setBaseUrlDrafts((prev) => ({
                              ...prev,
                              [entry.id]: e.target.value,
                            }))
                          }
                        />
                      )}

                      <input
                        type="text"
                        className="text-input provider-form-full"
                        placeholder="Models (comma-separated, e.g. gemini-3.5-flash)"
                        value={modelsDraft}
                        onChange={(e) =>
                          setModelsDrafts((prev) => ({
                            ...prev,
                            [entry.id]: e.target.value,
                          }))
                        }
                      />
                    </div>

                    <div className="provider-card-actions">
                      <button
                        type="button"
                        className="btn-secondary"
                        disabled={isBusy || testingId === entry.id}
                        onClick={() => void handleTestProvider(entry)}
                      >
                        {testingId === entry.id ? 'Testing...' : 'Test'}
                      </button>
                      <button
                        type="button"
                        className="btn-secondary"
                        disabled={isBusy || !entry.configured}
                        onClick={() => void handleClearApiKey(entry)}
                      >
                        Clear
                      </button>
                      <button
                        type="button"
                        className="btn-action"
                        disabled={isBusy}
                        onClick={() => void handleSaveProvider(entry)}
                      >
                        {isBusy ? 'Saving...' : 'Save'}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          <h2 className="section-heading">Session &amp; Cache</h2>
          <div className="settings-group">
            <div className="settings-row">
              <div>
                <div className="settings-label">Restart from 0</div>
                <div className="settings-desc">
                  Clear cached settings, workspace, and session memory, then reload without saved cache.
                </div>
              </div>
              <button
                type="button"
                className="btn-secondary"
                disabled={restarting}
                onClick={() => void handleRestartFresh()}
              >
                {restarting ? 'Restarting...' : 'Restart'}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
