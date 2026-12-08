import { useMemo, useRef } from 'react';
import type { AppSettings, AppToolName } from '../types';
import {
  AppToolBadge,
  IconArrowUp,
  IconNewTask,
} from '../components/Icons';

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
}: NewTaskPageProps) {
  const fileInputRef = useRef<HTMLInputElement>(null);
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
          <h1 className="page-title">New task</h1>
          <p className="page-subtitle">{greetingLine}</p>

          <div className="composer-card">
            <textarea
              className="composer-textarea"
              placeholder="Type to talk"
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

            <div className="composer-footer">
              <input
                ref={fileInputRef}
                type="file"
                multiple
                hidden
                onChange={handleFileChange}
              />

              <div className="composer-submit-group">
                <button
                  type="button"
                  className="composer-plus-btn"
                  onClick={() => fileInputRef.current?.click()}
                  title="Add context"
                  aria-label="Add context"
                >
                  <IconNewTask size={14} />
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
