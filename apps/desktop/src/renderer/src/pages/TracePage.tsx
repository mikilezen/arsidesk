import { useState } from 'react';
import type { TraceItem } from '../types';
import {
  AppToolBadge,
  IconArrowLeft,
  IconArrowRight,
  IconCheck,
  IconCopy,
  IconDownload,
  IconTraces,
} from '../components/Icons';

interface TracePageProps {
  traces: TraceItem[];
  selectedTraceId: string | null;
  onSelectTrace: (id: string | null) => void;
  searchQuery: string;
}

export function TracePage({
  traces,
  selectedTraceId,
  onSelectTrace,
  searchQuery,
}: TracePageProps) {
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const selectedTrace = traces.find((t) => t.id === selectedTraceId) ?? null;

  if (selectedTrace) {
    const handleCopy = async () => {
      const text = selectedTrace.steps
        .map((s) => `[${s.time}] ${s.title} (${s.toolCall})`)
        .join('\n');
      try {
        await navigator.clipboard.writeText(text);
      } catch {
        // Clipboard may be unavailable in restricted contexts
      }
      setCopiedId(selectedTrace.id);
      setTimeout(() => setCopiedId(null), 1500);
    };

    const handleExport = () => {
      const blob = new Blob([JSON.stringify(selectedTrace, null, 2)], {
        type: 'application/json',
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `${selectedTrace.id}.json`;
      link.click();
      URL.revokeObjectURL(url);
    };

    return (
      <div className="panel-body">
        <div className="panel-scroll">
          <div className="content-column">
            <button
              type="button"
              className="btn-secondary"
              style={{ marginBottom: 16 }}
              onClick={() => onSelectTrace(null)}
            >
              <IconArrowLeft size={13} />
              <span>All traces</span>
            </button>

            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
              <h1 className="page-title" style={{ marginBottom: 4 }}>
                Trace details
              </h1>
              <span className={`status-pill ${selectedTrace.status}`}>
                {selectedTrace.status}
              </span>
            </div>
            <p className="page-subtitle">
              {selectedTrace.title} · {selectedTrace.subtitle}
            </p>

            <div className="trace-timeline">
              {selectedTrace.steps.map((step, index) => (
                <div key={`${step.time}-${index}`} className="timeline-step">
                  <div className="timeline-time">{step.time}</div>
                  <div className="timeline-rail">
                    <span className="timeline-dot" />
                    {index < selectedTrace.steps.length - 1 && (
                      <span className="timeline-line" />
                    )}
                  </div>
                  <div className="timeline-content">
                    <div className="timeline-step-title">{step.title}</div>
                    <span className="tool-call-chip">
                      <AppToolBadge app={step.app} />
                      <span>tool_call {step.toolCall}</span>
                    </span>
                  </div>
                </div>
              ))}
            </div>

            <div className="trace-actions-bar">
              <button type="button" className="btn-primary in-0" onClick={handleCopy}>
                {copiedId === selectedTrace.id ? (
                  <>
                    <IconCheck size={13} />
                    <span>Copied</span>
                  </>
                ) : (
                  <>
                    <IconCopy size={13} />
                    <span>Copy</span>
                  </>
                )}
              </button>

              <button type="button" className="btn-secondary" onClick={handleExport}>
                <IconDownload size={13} />
                <span>Export data</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    );
  }

  const query = searchQuery.trim().toLowerCase();
  const filtered = query
    ? traces.filter(
        (t) =>
          t.title.toLowerCase().includes(query) ||
          t.subtitle.toLowerCase().includes(query) ||
          t.app.toLowerCase().includes(query)
      )
    : traces;

  return (
    <div className="panel-body">
      <div className="panel-scroll">
        <div className="content-column">
          <h1 className="page-title">Traces</h1>
          <p className="page-subtitle">
            Recorded action timelines, verification outcomes, and reusable traces.
          </p>

          {filtered.length === 0 ? (
            <div className="empty-state">
              <IconTraces size={24} />
              <h2 className="empty-state-title">There is no Trace</h2>
              <p className="empty-state-desc">
                Run a task or adjust your search filter to inspect recorded traces.
              </p>
            </div>
          ) : (
            <div className="list-container">
              {filtered.map((trace) => (
                <div key={trace.id} className="trace-library-row">
                  <div className="trace-library-info">
                    <AppToolBadge app={trace.app} />
                    <div>
                      <div className="trace-title">{trace.title}</div>
                      <div className="trace-subtitle">{trace.subtitle}</div>
                    </div>
                  </div>
                  <button
                    type="button"
                    className="btn-secondary"
                    onClick={() => onSelectTrace(trace.id)}
                  >
                    <span>use</span>
                    <IconArrowRight size={13} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
