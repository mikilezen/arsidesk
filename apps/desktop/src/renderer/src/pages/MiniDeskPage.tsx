import { useLayoutEffect, useRef, useState } from 'react';
import { IconArrowUp, IconMic, IconNewTask } from '../components/Icons';
import { useDictation } from '../hooks/useDictation';

const MINI_MIN_HEIGHT = 112;
const MINI_MAX_HEIGHT = 240;
const TEXTAREA_MIN_HEIGHT = 22;
const TEXTAREA_MAX_HEIGHT = 136;

export function MiniDeskPage() {
  const [text, setText] = useState('');
  const [contexts, setContexts] = useState<string[]>([]);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const contextsRef = useRef<HTMLDivElement>(null);
  const footerRef = useRef<HTMLDivElement>(null);
  const lastHeightRef = useRef<number>(MINI_MIN_HEIGHT);
  const { isListening, isSupported, toggleListening } = useDictation({
    onTranscript: (spoken) =>
      setText((prev) => (prev ? `${prev.trimEnd()} ${spoken}` : spoken)),
  });

  useLayoutEffect(() => {
    const textarea = textareaRef.current;
    if (!textarea) return;

    const prevScrollTop = textarea.scrollTop;
    textarea.style.height = '0px';
    const contentHeight = Math.max(TEXTAREA_MIN_HEIGHT, textarea.scrollHeight);
    const clampedTextareaHeight = Math.min(contentHeight, TEXTAREA_MAX_HEIGHT);
    textarea.style.height = `${clampedTextareaHeight}px`;
    textarea.scrollTop = prevScrollTop;

    const contextsHeight = contextsRef.current ? contextsRef.current.offsetHeight + 6 : 0;
    const footerHeight = footerRef.current ? footerRef.current.offsetHeight : 36;
    // 24px shell padding + 24px card padding + 2px card border
    const chromeHeight = 50 + contextsHeight + footerHeight;
    const desiredHeight = Math.max(
      MINI_MIN_HEIGHT,
      Math.min(MINI_MAX_HEIGHT, chromeHeight + clampedTextareaHeight)
    );
    if (desiredHeight !== lastHeightRef.current) {
      lastHeightRef.current = desiredHeight;
      window.arsideskWindow?.resizeMiniDesk(desiredHeight);
    }
  }, [text, contexts]);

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
              disabled={!text.trim()}
              onClick={handleSend}
            >
              {/* <span>send</span> */}
              <IconArrowUp size={12} />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
