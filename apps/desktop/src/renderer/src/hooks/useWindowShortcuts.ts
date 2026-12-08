import { useEffect } from 'react';
import type { PageId } from '../types';

interface UseWindowShortcutsOptions {
  activePage: PageId;
  onFocusSearch: () => void;
  onNewTask: () => void;
}

export function useWindowShortcuts({
  activePage,
  onFocusSearch,
  onNewTask,
}: UseWindowShortcutsOptions): void {
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const isTyping =
        target?.tagName === 'INPUT' ||
        target?.tagName === 'TEXTAREA' ||
        target?.tagName === 'SELECT';

      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        onFocusSearch();
        return;
      }

      if (!isTyping && !e.metaKey && !e.ctrlKey && e.key.toLowerCase() === 'n') {
        e.preventDefault();
        onNewTask();
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [activePage, onFocusSearch, onNewTask]);
}
