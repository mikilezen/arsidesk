import { Component, type ErrorInfo, type ReactNode, useEffect, useRef, useState } from 'react';
import { AgentToolbar } from './components/AgentToolbar';
import { LocationBar } from './components/LocationBar';
import {
  COLLAPSED_SIDEBAR_WIDTH,
  DEFAULT_SIDEBAR_WIDTH,
  Sidebar,
} from './components/Sidebar';
import { WindowTitleBar } from './components/WindowTitleBar';
import { useWindowShortcuts } from './hooks/useWindowShortcuts';
import { HistoryPage } from './pages/HistoryPage';
import { MiniDeskPage } from './pages/MiniDeskPage';
import { NewTaskPage } from './pages/NewTaskPage';
import { SettingsPage } from './pages/SettingsPage';
import { TracePage } from './pages/TracePage';
import type {
  AppSettings,
  AppToolName,
  HistoryItem,
  PageId,
  ProviderCatalogEntry,
  ProviderKeyStatus,
  TaskStatus,
  TraceItem,
  TraceStep,
} from './types';

interface BackendTraceEvent {
  task_id?: string;
  step?: number;
  timestamp_utc?: string;
  action?: {
    app?: string;
    operation?: string;
    reason?: string;
  };
  policy_decision?: {
    decision?: string;
  };
  verification?: {
    verified?: boolean;
    details?: string;
  } | null;
}

interface BackendTaskSnapshot {
  task_id: string;
  status: string;
  instruction: string;
  created_at: string;
  current_step?: string | null;
  trace_events?: BackendTraceEvent[];
  error?: string | null;
}

function mapAppName(rawApp?: string): AppToolName {
  const lower = (rawApp || '').toLowerCase();
  if (lower.includes('excel')) return 'Excel';
  if (lower.includes('powerpoint')) return 'PowerPoint';
  if (lower.includes('outlook')) return 'Outlook';
  if (lower.includes('word')) return 'Word';
  if (lower.includes('edge')) return 'Edge';
  if (lower.includes('chrome')) return 'Chrome';
  if (lower.includes('telegram')) return 'Telegram';
  return 'Files';
}

function mapTaskStatus(status: string): TaskStatus {
  if (status === 'completed') return 'completed';
  if (status === 'failed' || status === 'stopped' || status === 'rejected') {
    return 'failed';
  }
  return 'pending';
}

function formatLocalTime(iso?: string): string {
  if (!iso) return '--:--';
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return '--:--';
  return parsed.toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
}

function toHistoryItem(task: BackendTaskSnapshot): HistoryItem {
  const events = task.trace_events ?? [];
  const firstApp = events.find((e) => e.action?.app)?.action?.app;
  return {
    id: task.task_id,
    summary: task.instruction,
    tool: mapAppName(firstApp),
    status: mapTaskStatus(task.status),
    timestamp: formatLocalTime(task.created_at),
  };
}

function toTraceItem(task: BackendTaskSnapshot): TraceItem {
  const events = task.trace_events ?? [];
  const firstApp = events.find((e) => e.action?.app)?.action?.app;
  const app = mapAppName(firstApp);
  const verifiedCount = events.filter((e) => e.verification?.verified).length;
  const steps: TraceStep[] = events.map((ev) => {
    const stepApp = mapAppName(ev.action?.app);
    const op = ev.action?.operation || 'step';
    const baseTitle =
      ev.action?.reason ||
      ev.verification?.details ||
      `${ev.action?.app || 'agent'}.${op}`;
    const verifyNote =
      ev.verification && ev.verification.verified === false && ev.verification.details
        ? ` — ${ev.verification.details}`
        : '';
    const title = `${baseTitle}${verifyNote}`;
    const decision = ev.policy_decision?.decision;
    return {
      time: formatLocalTime(ev.timestamp_utc),
      title,
      toolCall: decision ? `${ev.action?.app || 'agent'}.${op} (${decision})` : `${ev.action?.app || 'agent'}.${op}`,
      app: stepApp,
    };
  });

  const subtitle =
    events.length > 0
      ? `${app} · ${verifiedCount} verified step(s)`
      : `${app} · ${task.current_step || task.status}`;

  return {
    id: task.task_id,
    title: task.instruction.length > 48 ? `${task.instruction.slice(0, 48)}...` : task.instruction,
    subtitle,
    app,
    status: mapTaskStatus(task.status),
    verified: task.status === 'completed' && events.length > 0 && events.every((e) => Boolean(e.verification?.verified)),
    steps,
  };
}

const SETTINGS_STORAGE_KEY = 'arsidesk:settings';
const WORKSPACE_STORAGE_KEY = 'arsidesk:workspace';

const DEFAULT_SETTINGS: AppSettings = {
  theme: 'dark',
  language: 'English',
  provider: 'gemini',
  model: '',
  installedProviders: ['gemini'],
  customModels: {},
  allowReplaceDelete: false,
  approvalMode: 'ask',
};

function loadSettings(): AppSettings {
  try {
    const raw = localStorage.getItem(SETTINGS_STORAGE_KEY);
    if (!raw) return DEFAULT_SETTINGS;
    return { ...DEFAULT_SETTINGS, ...JSON.parse(raw) };
  } catch {
    return DEFAULT_SETTINGS;
  }
}

function loadWorkspacePath(): string | null {
  try {
    return localStorage.getItem(WORKSPACE_STORAGE_KEY);
  } catch {
    return null;
  }
}

interface NavEntry {
  page: PageId;
  traceId: string | null;
}

function MainApp() {
  const [navHistory, setNavHistory] = useState<NavEntry[]>([
    { page: 'new-task', traceId: null },
  ]);
  const [navIndex, setNavIndex] = useState(0);
  const [sidebarWidth, setSidebarWidth] = useState(DEFAULT_SIDEBAR_WIDTH);
  const [prompt, setPrompt] = useState('');
  const [contexts, setContexts] = useState<string[]>([]);
  const [historyItems, setHistoryItems] = useState<HistoryItem[]>([]);
  const [traces, setTraces] = useState<TraceItem[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [settings, setSettings] = useState<AppSettings>(loadSettings);
  const [workspacePath, setWorkspacePath] = useState<string | null>(loadWorkspacePath);
  const [providerCatalog, setProviderCatalog] = useState<ProviderCatalogEntry[]>([]);
  const [providerKeyStatus, setProviderKeyStatus] = useState<Record<string, ProviderKeyStatus>>({});
  const [providerModelErrors, setProviderModelErrors] = useState<Record<string, string | null>>({});

  const currentNav = navHistory[navIndex] ?? { page: 'new-task', traceId: null };
  const activePage = currentNav.page;
  const selectedTraceId = currentNav.traceId;
  const isSidebarCollapsed = sidebarWidth < 90;
  const canGoBack = navIndex > 0;
  const canGoForward = navIndex < navHistory.length - 1;

  const searchInputRef = useRef<HTMLInputElement>(null);
  const skipNextSettingsPersistRef = useRef(false);
  const syncTasksInFlightRef = useRef(false);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', settings.theme);
    if (skipNextSettingsPersistRef.current) {
      skipNextSettingsPersistRef.current = false;
      return;
    }
    try {
      localStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(settings));
    } catch {
      // Ignore storage errors
    }
  }, [settings]);

  useEffect(() => {
    const handleStorage = (e: StorageEvent) => {
      if (e.key === SETTINGS_STORAGE_KEY && e.newValue) {
        try {
          skipNextSettingsPersistRef.current = true;
          setSettings({ ...DEFAULT_SETTINGS, ...JSON.parse(e.newValue) });
        } catch {
          skipNextSettingsPersistRef.current = false;
          // Ignore malformed storage value
        }
      }
    };
    window.addEventListener('storage', handleStorage);
    return () => window.removeEventListener('storage', handleStorage);
  }, []);

  useEffect(() => {
    if (!window.arsideskAgent) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;

    const loadProviders = async (attempts = 0) => {
      try {
        const conn = await window.arsideskAgent?.getConnection();
        if (!conn) {
          if (!cancelled && attempts < 20) {
            timer = setTimeout(() => void loadProviders(attempts + 1), 500);
          }
          return;
        }
        const resp = await fetch(`${conn.baseUrl}/providers`, {
          headers: { Authorization: `Bearer ${conn.token}` },
        });
        if (!resp.ok || cancelled) return;
        const data = (await resp.json()) as { providers?: ProviderCatalogEntry[] };
        const catalog = data.providers ?? [];
        if (cancelled || catalog.length === 0) return;
        setProviderCatalog(catalog);

        let configuredFromStore: string[] = [];
        try {
          const statusMap = await window.arsideskAgent?.getProviderKeyStatus?.();
          if (!cancelled && statusMap) {
            setProviderKeyStatus(statusMap);
            configuredFromStore = Object.entries(statusMap)
              .filter(([, st]) => st.configured)
              .map(([id]) => id.toLowerCase());
          }
        } catch {
          // Ignore key status lookup errors
        }

        setSettings((prev) => {
          const baseInstalled =
            prev.installedProviders && prev.installedProviders.length > 0
              ? prev.installedProviders
              : catalog.filter((p) => p.installedByDefault).map((p) => p.id);
          const installed = Array.from(
            new Set([
              ...baseInstalled.map((id) => id.toLowerCase()),
              ...configuredFromStore,
            ])
          );
          const hasProvider = installed.some(
            (id) => id.toLowerCase() === prev.provider.toLowerCase()
          );
          if (hasProvider && prev.model) {
            return prev.installedProviders ? prev : { ...prev, installedProviders: installed };
          }
          const preferred =
            catalog.find((p) => installed.includes(p.id) && p.models.length > 0) ??
            catalog.find((p) => installed.includes(p.id)) ??
            catalog[0];
          const preferredConfigured =
            preferred.configured || preferred.id === 'openrouter' || preferred.models.length > 0;
          return {
            ...prev,
            installedProviders: installed,
            provider: preferred.id,
            model: preferredConfigured ? (prev.model || preferred.models[0] || '') : '',
          };
        });

        // Fetch live model lists for configured providers (and public openrouter)
        for (const entry of catalog) {
          if (entry.configured || entry.id === 'openrouter') {
            void fetch(`${conn.baseUrl}/providers/${encodeURIComponent(entry.id)}/models`, {
              headers: { Authorization: `Bearer ${conn.token}` },
            })
              .then((r) => (r.ok ? r.json() : null))
              .then((payload: { models?: string[]; error?: string | null } | null) => {
                if (cancelled || !payload) return;
                const fetchedModels = payload.models ?? [];
                setProviderModelErrors((prevErr) => ({
                  ...prevErr,
                  [entry.id]: payload.error ?? null,
                }));
                setProviderCatalog((prevCat) =>
                  prevCat.map((item) =>
                    item.id === entry.id ? { ...item, models: fetchedModels } : item
                  )
                );
                if (fetchedModels.length > 0) {
                  setSettings((prev) => {
                    if (prev.provider.toLowerCase() !== entry.id.toLowerCase()) return prev;
                    if (prev.model && fetchedModels.includes(prev.model)) return prev;
                    return { ...prev, model: fetchedModels[0] };
                  });
                }
              })
              .catch(() => {});
          }
        }
      } catch {
        if (!cancelled && attempts < 20) {
          timer = setTimeout(() => void loadProviders(attempts + 1), 500);
        }
      }
    };

    void loadProviders();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, []);

  const navigateTo = (page: PageId, traceId: string | null = null) => {
    const nextTraceId = page === 'traces' ? traceId : null;
    if (currentNav.page === page && currentNav.traceId === nextTraceId) {
      return;
    }
    setNavHistory((prev) => [
      ...prev.slice(0, navIndex + 1),
      { page, traceId: nextTraceId },
    ]);
    setNavIndex((prev) => prev + 1);
  };

  const handleGoBack = () => {
    if (!canGoBack) return;
    setNavIndex((prev) => prev - 1);
  };

  const handleGoForward = () => {
    if (!canGoForward) return;
    setNavIndex((prev) => prev + 1);
  };

  const handleToggleSidebar = () => {
    setSidebarWidth((prev) =>
      prev <= COLLAPSED_SIDEBAR_WIDTH ? DEFAULT_SIDEBAR_WIDTH : COLLAPSED_SIDEBAR_WIDTH
    );
  };

  const handleFocusSearch = () => {
    if (activePage !== 'history' && activePage !== 'traces') {
      navigateTo('history');
    }
    setTimeout(() => searchInputRef.current?.focus(), 0);
  };

  useWindowShortcuts({
    onFocusSearch: handleFocusSearch,
    onNewTask: () => navigateTo('new-task'),
  });

  const handleNavigate = (page: PageId) => {
    navigateTo(page);
  };

  const handleSelectTrace = (traceId: string | null) => {
    navigateTo('traces', traceId);
  };

  const handleAddContext = (label: string) => {
    setContexts((prev) => (prev.includes(label) ? prev : [...prev, label]));
  };

  const handleRemoveContext = (label: string) => {
    setContexts((prev) => prev.filter((item) => item !== label));
  };

  const syncTasksFromAgent = async (isCancelled?: () => boolean) => {
    if (!window.arsideskAgent || syncTasksInFlightRef.current) return;
    syncTasksInFlightRef.current = true;
    try {
      const conn = await window.arsideskAgent.getConnection();
      if (!conn || isCancelled?.()) return;
      const resp = await fetch(`${conn.baseUrl}/tasks`, {
        headers: { Authorization: `Bearer ${conn.token}` },
      });
      if (!resp.ok || isCancelled?.()) return;
      const list = (await resp.json()) as BackendTaskSnapshot[];
      if (isCancelled?.()) return;
      setHistoryItems(list.map(toHistoryItem));
      setTraces(list.map(toTraceItem));
    } catch {
      // Keep current state if backend is unreachable
    } finally {
      syncTasksInFlightRef.current = false;
    }
  };

  useEffect(() => {
    let cancelled = false;
    const checkCancelled = () => cancelled;
    void syncTasksFromAgent(checkCancelled);
    const interval = setInterval(() => {
      void syncTasksFromAgent(checkCancelled);
    }, 1000);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, []);

  const submitTaskToAgent = (text: string) => {
    if (!window.arsideskAgent) return;
    const instructionWithContext =
      contexts.length > 0
        ? `${text}\n\nContext: ${contexts.join(', ')}`.slice(0, 4000)
        : text;
    void window.arsideskAgent
      .getConnection()
      .then(async (conn) => {
        if (!conn) return;
        const resp = await fetch(`${conn.baseUrl}/tasks`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${conn.token}`,
          },
          body: JSON.stringify({
            instruction: instructionWithContext,
            provider: settings.provider ? settings.provider.toLowerCase() : undefined,
            model: settings.model || undefined,
            authorized_scope: workspacePath ? [workspacePath] : [],
            allow_replace_delete: settings.allowReplaceDelete,
          }),
        });
        if (!resp.ok) return;
        const data = (await resp.json()) as { task_id?: string };
        if (data.task_id) {
          window.arsideskWindow?.setActiveTask({
            taskId: data.task_id,
            instruction: text,
          });
        }
        await syncTasksFromAgent();
      })
      .catch(() => {
        // Keep UI responsive if the local agent server is unavailable
      });
  };

  useEffect(() => {
    const api = window.arsideskWindow;
    if (!api) return;
    return api.onMiniTaskSubmitted(() => {
      void syncTasksFromAgent();
    });
  }, []);

  const handleSubmitTask = () => {
    const trimmed = prompt.replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/g, '').trim().slice(0, 4000);
    if (!trimmed) return;

    submitTaskToAgent(trimmed);
    setPrompt('');
    setContexts([]);
    window.arsideskWindow?.enterMiniDesk();
  };

  const handleUpdateSettings = (patch: Partial<AppSettings>) => {
    setSettings((prev) => ({ ...prev, ...patch }));
  };

  const handleSelectWorkspace = async () => {
    const selected = await window.arsideskWindow?.selectWorkspaceFolder();
    if (!selected) return;
    setWorkspacePath(selected);
    try {
      localStorage.setItem(WORKSPACE_STORAGE_KEY, selected);
    } catch {
      // Ignore storage errors
    }
  };

  const selectedTrace =
    activePage === 'traces' && selectedTraceId
      ? traces.find((t) => t.id === selectedTraceId)
      : undefined;

  const TAB_TITLES: Record<PageId, string> = {
    'new-task': 'New task',
    history: 'History',
    traces: 'Traces',
    settings: 'Settings',
  };

  return (
    <div className="window-frame">
      <WindowTitleBar
        title={selectedTrace ? 'Trace details' : TAB_TITLES[activePage]}
        sidebarCollapsed={isSidebarCollapsed}
        onToggleSidebar={handleToggleSidebar}
        canGoBack={canGoBack}
        canGoForward={canGoForward}
        onGoBack={handleGoBack}
        onGoForward={handleGoForward}
      />
      <div className="app-shell">
        <Sidebar
          activePage={activePage}
          onNavigate={handleNavigate}
          onFocusSearch={handleFocusSearch}
          sidebarWidth={sidebarWidth}
          onSidebarWidthChange={setSidebarWidth}
        />

        <div className="workspace-column">
          <main className="main-panel">
            <LocationBar
              activePage={activePage}
              workspacePath={workspacePath}
              onSelectWorkspace={handleSelectWorkspace}
              detailLabel={selectedTrace?.title}
              searchQuery={searchQuery}
              onSearchChange={setSearchQuery}
              searchInputRef={searchInputRef}
            />

            {activePage === 'new-task' && (
              <NewTaskPage
                prompt={prompt}
                onPromptChange={setPrompt}
                contexts={contexts}
                onAddContext={handleAddContext}
                onRemoveContext={handleRemoveContext}
                onSubmitTask={handleSubmitTask}
                settings={settings}
                onUpdateSettings={handleUpdateSettings}
                providerCatalog={providerCatalog}
              />
            )}

            {activePage === 'history' && (
              <HistoryPage items={historyItems} searchQuery={searchQuery} />
            )}

            {activePage === 'traces' && (
              <TracePage
                traces={traces}
                selectedTraceId={selectedTraceId}
                onSelectTrace={handleSelectTrace}
                searchQuery={searchQuery}
              />
            )}

            {activePage === 'settings' && (
              <SettingsPage
                settings={settings}
                onUpdateSettings={handleUpdateSettings}
                providerCatalog={providerCatalog}
                providerKeyStatus={providerKeyStatus}
                providerModelErrors={providerModelErrors}
                onSetProviderKey={async (providerId, apiKey) => {
                  if (!window.arsideskAgent?.setProviderKey) return;
                  const nextStatus = await window.arsideskAgent.setProviderKey(providerId, apiKey);
                  setProviderKeyStatus((prev) => ({ ...prev, [providerId]: nextStatus }));
                  setProviderCatalog((prev) =>
                    prev.map((item) =>
                      item.id === providerId ? { ...item, configured: nextStatus.configured } : item
                    )
                  );
                  if (nextStatus.configured || providerId === 'openrouter') {
                    const conn = await window.arsideskAgent.getConnection();
                    if (conn) {
                      const resp = await fetch(
                        `${conn.baseUrl}/providers/${encodeURIComponent(providerId)}/models`,
                        { headers: { Authorization: `Bearer ${conn.token}` } }
                      );
                      if (resp.ok) {
                        const data = (await resp.json()) as {
                          models?: string[];
                          error?: string | null;
                        };
                        const fetchedModels = data.models ?? [];
                        setProviderModelErrors((prev) => ({
                          ...prev,
                          [providerId]: data.error ?? null,
                        }));
                        setProviderCatalog((prev) =>
                          prev.map((item) =>
                            item.id === providerId ? { ...item, models: fetchedModels } : item
                          )
                        );
                        if (fetchedModels.length > 0) {
                          const topModel = fetchedModels[0];
                          setSettings((prev) => {
                            const prevInstalled = prev.installedProviders ?? [];
                            const hasInstalled = prevInstalled.some(
                              (id) => id.toLowerCase() === providerId.toLowerCase()
                            );
                            const nextInstalled = hasInstalled
                              ? prevInstalled
                              : [...prevInstalled, providerId.toLowerCase()];
                            return {
                              ...prev,
                              installedProviders: nextInstalled,
                              provider: providerId,
                              model: topModel,
                            };
                          });
                        }
                      }
                    }
                  } else {
                    setProviderModelErrors((prev) => ({ ...prev, [providerId]: null }));
                    setProviderCatalog((prev) =>
                      prev.map((item) =>
                        item.id === providerId ? { ...item, models: [] } : item
                      )
                    );
                  }
                }}
                onTestProviderKey={async (providerId, draftKey) => {
                  const conn = await window.arsideskAgent?.getConnection();
                  if (!conn) {
                    return { valid: false, message: 'Agent server is not connected' };
                  }
                  const resp = await fetch(
                    `${conn.baseUrl}/providers/${encodeURIComponent(providerId)}/check`,
                    {
                      method: 'POST',
                      headers: {
                        'Content-Type': 'application/json',
                        Authorization: `Bearer ${conn.token}`,
                      },
                      body: JSON.stringify({
                        api_key: draftKey?.trim() ? draftKey.trim() : undefined,
                        model:
                          settings.provider.toLowerCase() === providerId.toLowerCase() &&
                          settings.model
                            ? settings.model
                            : undefined,
                      }),
                    }
                  );
                  if (!resp.ok) {
                    return { valid: false, message: `HTTP ${resp.status}` };
                  }
                  const data = (await resp.json()) as {
                    valid: boolean;
                    message: string;
                    models?: string[];
                  };
                  if (data.valid && Array.isArray(data.models)) {
                    const validModels = data.models;
                    setProviderModelErrors((prev) => ({ ...prev, [providerId]: null }));
                    setProviderCatalog((prev) =>
                      prev.map((item) =>
                        item.id === providerId ? { ...item, models: validModels } : item
                      )
                    );
                    if (validModels.length > 0) {
                      setSettings((prev) =>
                        prev.provider.toLowerCase() === providerId.toLowerCase() &&
                        (!prev.model || !validModels.includes(prev.model))
                          ? { ...prev, model: validModels[0] }
                          : prev
                      );
                    }
                  }
                  return data;
                }}
                onResetSettings={() => {
                  try {
                    localStorage.removeItem(SETTINGS_STORAGE_KEY);
                  } catch {
                    // Ignore storage errors
                  }
                  const configuredIds = Object.entries(providerKeyStatus)
                    .filter(([, st]) => st.configured)
                    .map(([id]) => id.toLowerCase());
                  const defaultInstalled = providerCatalog
                    .filter((p) => p.installedByDefault)
                    .map((p) => p.id.toLowerCase());
                  const installed = Array.from(
                    new Set([
                      ...(defaultInstalled.length > 0 ? defaultInstalled : ['gemini']),
                      ...configuredIds,
                    ])
                  );
                  const preferred =
                    providerCatalog.find(
                      (p) => installed.includes(p.id.toLowerCase()) && p.models.length > 0
                    ) ??
                    providerCatalog.find((p) => installed.includes(p.id.toLowerCase())) ??
                    providerCatalog[0];
                  const nextProvider = preferred?.id ?? DEFAULT_SETTINGS.provider;
                  const nextModel = preferred?.models[0] ?? '';
                  setSettings({
                    ...DEFAULT_SETTINGS,
                    installedProviders: installed,
                    provider: nextProvider,
                    model: nextModel,
                  });
                }}
              />
            )}
          </main>

          <AgentToolbar />
        </div>
      </div>
    </div>
  );
}

interface ErrorBoundaryState {
  hasError: boolean;
  message: string;
}

class AppErrorBoundary extends Component<{ children: ReactNode }, ErrorBoundaryState> {
  state: ErrorBoundaryState = { hasError: false, message: '' };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return {
      hasError: true,
      message: error?.message || 'Unexpected renderer error.',
    };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error('ArsiDesk renderer error boundary caught error:', error, info);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div
          style={{
            height: '100vh',
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 12,
            padding: 24,
            background: 'var(--bg-canvas)',
            color: 'var(--text-primary)',
            textAlign: 'center',
          }}
        >
          <div style={{ fontSize: 15, fontWeight: 600 }}>ArsiDesk hit an unexpected error</div>
          <div style={{ fontSize: 12, color: 'var(--text-muted)', maxWidth: 360 }}>
            {this.state.message}
          </div>
          <button
            type="button"
            onClick={() => this.setState({ hasError: false, message: '' })}
            style={{
              padding: '6px 14px',
              borderRadius: 6,
              background: 'var(--accent-primary)',
              color: '#ffffff',
              fontSize: 12,
              fontWeight: 500,
            }}
          >
            Try again
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}

export function App() {
  if (window.location.hash === '#screen-border') {
    return null;
  }

  return (
    <AppErrorBoundary>
      {window.location.hash === '#mini' ? <MiniDeskPage /> : <MainApp />}
    </AppErrorBoundary>
  );
}

export default App;
