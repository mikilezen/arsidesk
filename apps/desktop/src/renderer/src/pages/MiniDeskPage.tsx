import { useRef, useState } from 'react';
import { IconArrowUp, IconNewTask } from '../components/Icons';

export function MiniDeskPage() {
  const [text, setText] = useState('');
  const [contexts, setContexts] = useState<string[]>([]);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleSend = () => {
    const trimmed = text.trim();
    if (!trimmed) return;
    window.arsideskWindow?.sendFromMini(trimmed);
    setText('');
    setContexts([]);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
      e.preventDefault();
      handleSend();
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    const names = Array.from(files).map((f) => f.name);
    setContexts((prev) => Array.from(new Set([...prev, ...names])));
    e.target.value = '';
  };

  return (
    <div className="mini-desk-shell">
      <div className="mini-desk-card">
        <div className="mini-desk-top">
          <textarea
            className="mini-desk-textarea"
            placeholder="Type to talk"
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

        {contexts.length > 0 && (
          <div className="mini-desk-contexts">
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

        <div className="mini-desk-footer">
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

          <button
            type="button"
            className="mini-desk-send-btn"
            disabled={!text.trim()}
            onClick={handleSend}
          >
            {/* <span>send</span> */}
            <IconArrowUp size={12} />
          </button>
        </div>
      </div>
    </div>
  );
}
