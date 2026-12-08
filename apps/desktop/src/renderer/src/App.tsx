import { useEffect, useRef, useState } from 'react';
import { AgentToolbar } from './components/AgentToolbar';
import { LocationBar } from './components/LocationBar';
import { Sidebar } from './components/Sidebar';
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

const DEFAULT_SETTINGS: AppSettings = {
  theme: 'dark',
  language: 'English',
  provider: 'OpenAI',
  allowReplaceDelete: false,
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

export function App() {
  const [activePage, setActivePage] = useState<PageId>('new-task');
  const [prompt, setPrompt] = useState('');
  const [contexts, setContexts] = useState<string[]>([]);
  const [historyItems, setHistoryItems] = useState<HistoryItem[]>([]);
  const [traces, setTraces] = useState<TraceItem[]>([]);
  const [selectedTraceId, setSelectedTraceId] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [settings, setSettings] = useState<AppSettings>(loadSettings);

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

  const handleFocusSearch = () => {
    if (activePage !== 'history' && activePage !== 'traces') {
      setActivePage('history');
    }
    setTimeout(() => searchInputRef.current?.focus(), 0);
  };

  useWindowShortcuts({
    activePage,
    onFocusSearch: handleFocusSearch,
    onNewTask: () => {
      setSelectedTraceId(null);
      setActivePage('new-task');
    },
  });

  const handleNavigate = (page: PageId) => {
    setActivePage(page);
    if (page !== 'traces') {
      setSelectedTraceId(null);
    }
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
      <WindowTitleBar title={selectedTrace ? 'Trace details' : TAB_TITLES[activePage]} />
      <div className="app-shell">
        <Sidebar
          activePage={activePage}
          onNavigate={handleNavigate}
          onFocusSearch={handleFocusSearch}
        />

        <div className="workspace-column">
          <main className="main-panel">
            <LocationBar
              activePage={activePage}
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
              />
            )}

            {activePage === 'history' && (
              <HistoryPage items={historyItems} searchQuery={searchQuery} />
            )}

            {activePage === 'traces' && (
              <TracePage
                traces={traces}
                selectedTraceId={selectedTraceId}
                onSelectTrace={setSelectedTraceId}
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
