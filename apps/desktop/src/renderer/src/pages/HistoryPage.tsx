import type { HistoryItem } from '../types';
import { AppToolBadge, IconHistory } from '../components/Icons';

interface HistoryPageProps {
  items: HistoryItem[];
  searchQuery: string;
}

export function HistoryPage({ items, searchQuery }: HistoryPageProps) {
  const query = searchQuery.trim().toLowerCase();
  const filtered = query
    ? items.filter(
        (item) =>
          item.summary.toLowerCase().includes(query) ||
          item.tool.toLowerCase().includes(query) ||
          item.status.toLowerCase().includes(query)
      )
    : items;

  return (
    <div className="panel-body">
      <div className="panel-scroll">
        <div className="content-column">
          <h1 className="page-title">History</h1>
          <p className="page-subtitle">
            Recent computer-use tasks, tool targets, and execution status.
          </p>

          {filtered.length === 0 ? (
            <div className="empty-state">
              <IconHistory size={24} />
              <h2 className="empty-state-title">No matching history</h2>
              <p className="empty-state-desc">
                Try another search term or start a new task from the sidebar.
              </p>
            </div>
          ) : (
            <div className="list-container">
              {filtered.map((item, idx) => (
                <div
                  key={item.id}
                  className={`history-row ${idx === 0 ? 'featured' : ''}`}
                >
                  <div className="history-row-top">
                    <span className="history-title">{item.summary}</span>
                    <span className={`status-pill ${item.status}`}>{item.status}</span>
                  </div>

                  <div className="history-meta">
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                      <span>Tools</span>
                      <AppToolBadge app={item.tool} />
                      <span>{item.tool}</span>
                    </span>
                    <span>{item.timestamp}</span>
                    {item.outputPath && (
                      <span className="inline-link" title={item.outputPath}>
                        Output File directory
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
