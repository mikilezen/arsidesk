import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { IconArrowUp, IconMic, IconNewTask } from '../components/Icons';
import { ShiningText } from '../components/ShiningText';
import { useDictation } from '../hooks/useDictation';
import type { AppSettings } from '../types';

const MINI_MIN_HEIGHT = 112;
const MINI_MAX_HEIGHT = 240;
const TEXTAREA_MIN_HEIGHT = 22;
const TEXTAREA_MAX_HEIGHT = 136;

interface PendingApproval {
  app: string;
  operation: string;
  target?: unknown;
  reason?: string;
  approval_prompt?: string | null;
  file_path?: string | null;
  recipient?: string | null;
}

interface TaskStatusSnapshot {
  task_id: string;
  status: string;
  instruction: string;
  current_step?: string | null;
  pending_approval?: PendingApproval | null;
  error?: string | null;
}

const TERMINAL_STATUSES = new Set(['completed', 'failed', 'stopped', 'rejected']);

function readStoredSettings(): Partial<AppSettings> {
  try {
    const raw = localStorage.getItem('arsidesk:settings');
    return raw ? (JSON.parse(raw) as Partial<AppSettings>) : {};
  } catch {
    return {};
  }
}

function readStoredWorkspace(): string | null {
  try {
    return localStorage.getItem('arsidesk:workspace');
  } catch {
    return null;
  }
}

export function MiniDeskPage() {
  const [text, setText] = useState('');
  const [contexts, setContexts] = useState<string[]>([]);
  const [activeTaskId, setActiveTaskId] = useState<string | null>(null);
  const [taskState, setTaskState] = useState<TaskStatusSnapshot | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const progressRef = useRef<HTMLDivElement>(null);
  const contextsRef = useRef<HTMLDivElement>(null);
  const footerRef = useRef<HTMLDivElement>(null);
  const lastHeightRef = useRef<number>(MINI_MIN_HEIGHT);

  const { isListening, isSupported, toggleListening } = useDictation({
    onTranscript: (spoken) =>
      setText((prev) => (prev ? `${prev.trimEnd()} ${spoken}` : spoken)),
  });

  useEffect(() => {
    const api = window.arsideskWindow;
    if (!api) return;
    void api
      .getActiveTask()
      .then((task) => {
        if (task?.taskId) {
          setActiveTaskId(task.taskId);
        }
      })
      .catch(() => {
        // Ignore IPC lookup errors during window teardown
      });
    return api.onActiveTaskChanged((task) => {
      if (task?.taskId) {
        setActiveTaskId(task.taskId);
      }
    });
  }, []);

  useEffect(() => {
    if (!activeTaskId || !window.arsideskAgent) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;

    const poll = async () => {
      try {
        const conn = await window.arsideskAgent?.getConnection();
        if (!conn || cancelled) return;
        const resp = await fetch(`${conn.baseUrl}/tasks/${activeTaskId}`, {
          headers: { Authorization: `Bearer ${conn.token}` },
        });
        if (!resp.ok) {
          if (!cancelled && resp.status >= 500) {
            timer = setTimeout(poll, 1000);
          }
          return;
        }
        const data = (await resp.json()) as TaskStatusSnapshot;
        if (cancelled) return;
        setTaskState(data);
        if (!TERMINAL_STATUSES.has(data.status)) {
          timer = setTimeout(poll, 400);
        }
      } catch {
        if (!cancelled) {
          timer = setTimeout(poll, 800);
        }
      }
    };

    void poll();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [activeTaskId]);

  useLayoutEffect(() => {
    const textarea = textareaRef.current;
    if (!textarea) return;

    const prevScrollTop = textarea.scrollTop;
    textarea.style.height = '0px';
    const contentHeight = Math.max(TEXTAREA_MIN_HEIGHT, textarea.scrollHeight);
    const clampedTextareaHeight = Math.min(contentHeight, TEXTAREA_MAX_HEIGHT);
    textarea.style.height = `${clampedTextareaHeight}px`;
    textarea.scrollTop = prevScrollTop;

    const progressHeight = progressRef.current ? progressRef.current.offsetHeight + 6 : 0;
    const contextsHeight = contextsRef.current ? contextsRef.current.offsetHeight + 6 : 0;
    const footerHeight = footerRef.current ? footerRef.current.offsetHeight : 36;
    // 24px shell padding + 24px card padding + 2px card border
    const chromeHeight = 50 + progressHeight + contextsHeight + footerHeight;
    const desiredHeight = Math.max(
      MINI_MIN_HEIGHT,
      Math.min(MINI_MAX_HEIGHT, chromeHeight + clampedTextareaHeight)
    );
    if (desiredHeight !== lastHeightRef.current) {
      lastHeightRef.current = desiredHeight;
      window.arsideskWindow?.resizeMiniDesk(desiredHeight);
    }
  }, [text, contexts, taskState, isSubmitting]);

  const handleSend = async () => {
    const trimmed = text.replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/g, '').trim().slice(0, 4000);
    if (!trimmed || isSubmitting) return;

    const attachedContexts = [...contexts];
    const instructionWithContext =
      attachedContexts.length > 0
        ? `${trimmed}\n\nContext: ${attachedContexts.join(', ')}`.slice(0, 4000)
        : trimmed;

    setText('');
    setContexts([]);
    setIsSubmitting(true);
    setTaskState({
      task_id: '',
      status: 'queued',
      instruction: trimmed,
      current_step: 'ArsiDesk is thinking...',
    });

    try {
      const conn = await window.arsideskAgent?.getConnection();
      if (!conn) {
        setTaskState({
          task_id: '',
          status: 'failed',
          instruction: trimmed,
          error: 'Agent server is not connected.',
        });
        return;
      }

      const settings = readStoredSettings();
      const workspacePath = readStoredWorkspace();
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
          allow_replace_delete: Boolean(settings.allowReplaceDelete),
        }),
      });

      if (!resp.ok) {
        setTaskState({
          task_id: '',
          status: 'failed',
          instruction: trimmed,
          error: `Request failed (${resp.status})`,
        });
        return;
      }

      const data = (await resp.json()) as TaskStatusSnapshot;
      setTaskState(data);
      setActiveTaskId(data.task_id);
      window.arsideskWindow?.setActiveTask({
        taskId: data.task_id,
        instruction: trimmed,
      });
      window.arsideskWindow?.sendFromMini(trimmed);
    } catch (err) {
      setTaskState({
        task_id: '',
        status: 'failed',
        instruction: trimmed,
        error: err instanceof Error ? err.message : 'Failed to send task.',
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleApproval = async (approved: boolean) => {
    if (!activeTaskId || !window.arsideskAgent) return;
    try {
      const conn = await window.arsideskAgent.getConnection();
      if (!conn) return;
      const resp = await fetch(`${conn.baseUrl}/tasks/${activeTaskId}/approve`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${conn.token}`,
        },
        body: JSON.stringify({ approved }),
      });
      if (resp.ok) {
        const data = (await resp.json()) as TaskStatusSnapshot;
        setTaskState(data);
      }
    } catch {
      // Keep mini desk responsive if agent request fails
    }
  };

  const handlePauseResume = async () => {
    if (!activeTaskId || !taskState || !window.arsideskAgent) return;
    try {
      const conn = await window.arsideskAgent.getConnection();
      if (!conn) return;
      const endpoint = taskState.status === 'paused' ? 'resume' : 'pause';
      const resp = await fetch(`${conn.baseUrl}/tasks/${activeTaskId}/${endpoint}`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${conn.token}` },
      });
      if (resp.ok) {
        const data = (await resp.json()) as TaskStatusSnapshot;
        setTaskState(data);
      }
    } catch {
      // Keep mini desk responsive if agent request fails
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
      e.preventDefault();
      if (text.trim()) {
        void handleSend();
      }
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    const names = Array.from(files).map((f) => f.name);
    setContexts((prev) => Array.from(new Set([...prev, ...names])));
    e.target.value = '';
  };

  const isRunning =
    taskState !== null &&
    (taskState.status === 'queued' || taskState.status === 'running');
  const isPaused = taskState?.status === 'paused';
  const isActiveTask = isRunning || isPaused;
  const hasTypedInput = text.trim().length > 0;
  const showPausePlay = isActiveTask && !hasTypedInput;
  const activeSettings = readStoredSettings();
  const activeModelLabel = activeSettings.model || activeSettings.provider || '';
  const isAwaitingApproval =
    taskState?.status === 'awaiting_approval' && Boolean(taskState.pending_approval);
  const approvalLabel = taskState?.pending_approval
    ? taskState.pending_approval.approval_prompt ||
      `Approve ${taskState.pending_approval.app}.${taskState.pending_approval.operation}?`
    : '';

  return (
    <div className="mini-desk-shell">
      {taskState && (
        <div ref={progressRef} className="mini-desk-progress" aria-live="polite">
          {isRunning && (
            <div className="mini-desk-progress-row">
              <ShiningText text={taskState.current_step || 'ArsiDesk is thinking...'} />
              {activeModelLabel && (
                <span className="mini-desk-model-pill" title={activeModelLabel}>
                  {activeModelLabel}
                </span>
              )}
            </div>
          )}
          {isPaused && (
            <div className="mini-desk-progress-row">
              <span className="mini-desk-status-text">Paused</span>
              {activeModelLabel && (
                <span className="mini-desk-model-pill" title={activeModelLabel}>
                  {activeModelLabel}
                </span>
              )}
            </div>
          )}
          {isAwaitingApproval && (
            <div className="mini-desk-approval-row">
              <span className="mini-desk-status-text" title={approvalLabel}>
                {approvalLabel}
              </span>
              <div className="mini-desk-approval-actions">
                <button
                  type="button"
                  className="mini-desk-approve-btn"
                  onClick={() => void handleApproval(true)}
                >
                  Approve
                </button>
                <button
                  type="button"
                  className="mini-desk-reject-btn"
                  onClick={() => void handleApproval(false)}
                >
                  Reject
                </button>
              </div>
            </div>
          )}
          {!isRunning && !isPaused && !isAwaitingApproval && (
            <span
              className={`mini-desk-status-text ${
                taskState.status === 'failed' || taskState.status === 'stopped' ? 'error' : ''
              }`}
              title={taskState.error || taskState.current_step || taskState.status}
            >
              {taskState.status === 'completed'
                ? 'Completed'
                : taskState.error || taskState.current_step || taskState.status}
            </span>
          )}
        </div>
      )}

      <div className="mini-desk-card">
        {contexts.length > 0 && (
          <div ref={contextsRef} className="mini-desk-contexts">
            {contexts.map((ctx) => (
              <button
                key={ctx}
                type="button"
                className="context-chip"
                onClick={() => setContexts((prev) => prev.filter((c) => c !== ctx))}
              >
                <span>{ctx}</span>
                <span aria-hidden="true">×</span>
              </button>
            ))}
          </div>
        )}

        <div className="mini-desk-top">
          <textarea
            ref={textareaRef}
            className="mini-desk-textarea"
            placeholder="Ask ArsiDesk..."
            rows={1}
            maxLength={4000}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={handleKeyDown}
            aria-label="Mini desk task input"
          />
          <button
            type="button"
            className="mini-desk-restore-btn"
            onClick={() => window.arsideskWindow?.restoreMain()}
            title="Restore ArsiDesk window"
            aria-label="Restore ArsiDesk window"
          >
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true">
              <path
                d="M7.5 1.5H10.5V4.5M4.5 10.5H1.5V7.5M10.5 1.5L6.75 5.25M1.5 10.5L5.25 6.75"
                stroke="currentColor"
                strokeWidth="1.2"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </button>
        </div>

        <div ref={footerRef} className="mini-desk-footer">
          <input
            ref={fileInputRef}
            type="file"
            multiple
            hidden
            onChange={handleFileChange}
          />
          <button
            type="button"
            className="mini-desk-plus-btn"
            onClick={() => fileInputRef.current?.click()}
            title="Add context"
            aria-label="Add context"
          >
            <IconNewTask size={13} />
          </button>

          <div className="mini-desk-actions">
            <button
              type="button"
              className={`dictate-btn mini-desk-dictate-btn ${isListening ? 'listening' : ''}`}
              onClick={toggleListening}
              disabled={!isSupported}
              title={isListening ? 'Stop dictation' : 'Dictate'}
              aria-label={isListening ? 'Stop dictation' : 'Dictate'}
              aria-pressed={isListening}
            >
              <IconMic size={12} />
            </button>

            <button
              type="button"
              className="mini-desk-send-btn"
              disabled={showPausePlay ? !activeTaskId : !hasTypedInput || isSubmitting}
              onClick={() => void (showPausePlay ? handlePauseResume() : handleSend())}
              title={
                showPausePlay
                  ? isRunning
                    ? 'Pause task'
                    : 'Resume task'
                  : 'Send task'
              }
              aria-label={
                showPausePlay
                  ? isRunning
                    ? 'Pause task'
                    : 'Resume task'
                  : 'Send task'
              }
            >
              {showPausePlay && isRunning ? (
                <svg width="11" height="11" viewBox="0 0 12 12" fill="currentColor" aria-hidden="true">
                  <rect x="2.5" y="2" width="2.5" height="8" rx="0.8" />
                  <rect x="7" y="2" width="2.5" height="8" rx="0.8" />
                </svg>
              ) : showPausePlay && isPaused ? (
                <svg width="11" height="11" viewBox="0 0 12 12" fill="currentColor" aria-hidden="true">
                  <path d="M3 2.25L10 6L3 9.75V2.25Z" />
                </svg>
              ) : (
                <IconArrowUp size={12} />
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
