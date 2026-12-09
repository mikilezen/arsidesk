import { useEffect, useRef, useState } from 'react';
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
  TraceItem,
} from './types';

function inferTool(text: string): AppToolName {
  const lower = text.toLowerCase();
  if (lower.includes('excel') || lower.includes('budget') || lower.includes('xlsx')) {
    return 'Excel';
  }
  if (lower.includes('powerpoint') || lower.includes('slide') || lower.includes('deck')) {
    return 'PowerPoint';
  }
  if (lower.includes('outlook') || lower.includes('email')) {
    return 'Outlook';
  }
  if (lower.includes('word') || lower.includes('report') || lower.includes('doc')) {
    return 'Word';
  }
  return 'Files';
}

const SETTINGS_STORAGE_KEY = 'arsidesk:settings';
const WORKSPACE_STORAGE_KEY = 'arsidesk:workspace';

const DEFAULT_SETTINGS: AppSettings = {
  theme: 'dark',
  language: 'English',
  provider: 'OpenAI',
  model: 'GPT-6.2 Astra',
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

export function App() {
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

  const currentNav = navHistory[navIndex] ?? { page: 'new-task', traceId: null };
  const activePage = currentNav.page;
  const selectedTraceId = currentNav.traceId;
  const isSidebarCollapsed = sidebarWidth < 90;
  const canGoBack = navIndex > 0;
  const canGoForward = navIndex < navHistory.length - 1;

  const searchInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', settings.theme);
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
          setSettings({ ...DEFAULT_SETTINGS, ...JSON.parse(e.newValue) });
        } catch {
          // Ignore malformed storage value
        }
      }
    };
    window.addEventListener('storage', handleStorage);
    return () => window.removeEventListener('storage', handleStorage);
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
    activePage,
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

  const recordSubmittedTask = (text: string) => {
    const tool = inferTool(text);
    const nowLabel = new Date().toLocaleTimeString([], {
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    });
    const idSuffix = Date.now().toString();

    const newHistory: HistoryItem = {
      id: `hist-${idSuffix}`,
      summary: text,
      tool,
      status: 'pending',
      timestamp: 'Just now',
    };

    const newTrace: TraceItem = {
      id: `trace-${idSuffix}`,
      title: text.length > 48 ? `${text.slice(0, 48)}...` : text,
      subtitle: `${tool} · Queued for policy check`,
      app: tool,
      status: 'pending',
      verified: false,
      steps: [
        {
          time: nowLabel,
          title: `Task submitted (${settings.language})`,
          toolCall: 'agent.plan_task',
          app: tool,
        },
        {
          time: nowLabel,
          title: 'Awaiting risk classification and policy engine check',
          toolCall: 'policy.evaluate',
          app: tool,
        },
      ],
    };

    setHistoryItems((prev) => [newHistory, ...prev]);
    setTraces((prev) => [newTrace, ...prev]);
  };

  useEffect(() => {
    const api = window.arsideskWindow;
    if (!api) return;
    return api.onMiniTaskSubmitted((text) => {
      recordSubmittedTask(text);
    });
  }, [settings.language]);

  const handleSubmitTask = () => {
    const trimmed = prompt.trim();
    if (!trimmed) return;

    recordSubmittedTask(trimmed);
    setPrompt('');
    setContexts([]);
    window.arsideskWindow?.enterMiniDesk();
  };

  if (window.location.hash === '#mini') {
    return <MiniDeskPage />;
  }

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
              />
            )}
          </main>

          <AgentToolbar />
        </div>
      </div>
    </div>
  );
}

export default App;
