import { BrowserWindow, dialog, ipcMain } from 'electron';

const WINDOW_CHANNELS = {
  minimize: 'window:minimize',
  toggleMaximize: 'window:toggle-maximize',
  close: 'window:close',
  isMaximized: 'window:is-maximized',
  maximizedChanged: 'window:maximized-changed',
  enterMiniDesk: 'window:enter-mini-desk',
  restoreMain: 'window:restore-main',
  miniSend: 'window:mini-send',
  mainTaskSubmitted: 'window:main-task-submitted',
  selectWorkspaceFolder: 'window:select-workspace-folder',
  resizeMiniDesk: 'window:resize-mini-desk',
  setActiveTask: 'window:set-active-task',
  getActiveTask: 'window:get-active-task',
  activeTaskChanged: 'window:active-task-changed',
  setScreenBorder: 'window:set-screen-border',
} as const;

export interface ActiveTaskInfo {
  taskId: string;
  instruction: string;
}

interface WindowIpcCallbacks {
  onEnterMiniDesk: () => void;
  onRestoreMain: () => void;
  onMiniSend: (text: string) => void;
  onResizeMiniDesk: (height: number) => void;
  onSetActiveTask: (task: ActiveTaskInfo | null) => void;
  getActiveTask: () => ActiveTaskInfo | null;
  onSetScreenBorder: (active: boolean) => void;
}

const MAX_INSTRUCTION_LENGTH = 4000;
const CONTROL_CHARS_RE = /[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/g;
const TASK_ID_RE = /^[a-zA-Z0-9_-]{1,64}$/;

function sanitizeText(value: unknown, maxLength = MAX_INSTRUCTION_LENGTH): string {
  if (typeof value !== 'string') return '';
  return value.replace(CONTROL_CHARS_RE, '').trim().slice(0, maxLength);
}

function isTrustedSender(senderUrl: string): boolean {
  if (!senderUrl) return false;
  return (
    senderUrl.startsWith('file://') ||
    senderUrl.startsWith('http://localhost:') ||
    senderUrl.startsWith('http://127.0.0.1:')
  );
}

function getSenderUrl(event: Electron.IpcMainEvent | Electron.IpcMainInvokeEvent): string {
  return event.senderFrame?.url || event.sender.getURL() || '';
}

let activeMaximizedListener: (() => void) | null = null;

export function registerWindowIpc(
  mainWindow: BrowserWindow,
  callbacks: WindowIpcCallbacks
): void {
  ipcMain.removeHandler(WINDOW_CHANNELS.isMaximized);
  ipcMain.removeHandler(WINDOW_CHANNELS.selectWorkspaceFolder);
  ipcMain.removeHandler(WINDOW_CHANNELS.getActiveTask);
  ipcMain.removeAllListeners(WINDOW_CHANNELS.minimize);
  ipcMain.removeAllListeners(WINDOW_CHANNELS.toggleMaximize);
  ipcMain.removeAllListeners(WINDOW_CHANNELS.close);
  ipcMain.removeAllListeners(WINDOW_CHANNELS.enterMiniDesk);
  ipcMain.removeAllListeners(WINDOW_CHANNELS.restoreMain);
  ipcMain.removeAllListeners(WINDOW_CHANNELS.miniSend);
  ipcMain.removeAllListeners(WINDOW_CHANNELS.resizeMiniDesk);
  ipcMain.removeAllListeners(WINDOW_CHANNELS.setActiveTask);
  ipcMain.removeAllListeners(WINDOW_CHANNELS.setScreenBorder);

  if (activeMaximizedListener) {
    mainWindow.removeListener('maximize', activeMaximizedListener);
    mainWindow.removeListener('unmaximize', activeMaximizedListener);
    activeMaximizedListener = null;
  }

  ipcMain.on(WINDOW_CHANNELS.minimize, (event) => {
    if (!isTrustedSender(getSenderUrl(event))) return;
    if (!mainWindow.isDestroyed()) {
      mainWindow.minimize();
    }
  });

  ipcMain.on(WINDOW_CHANNELS.toggleMaximize, (event) => {
    if (!isTrustedSender(getSenderUrl(event))) return;
    if (mainWindow.isDestroyed()) return;
    if (mainWindow.isMaximized()) {
      mainWindow.unmaximize();
    } else {
      mainWindow.maximize();
    }
  });

  ipcMain.on(WINDOW_CHANNELS.close, (event) => {
    if (!isTrustedSender(getSenderUrl(event))) return;
    if (!mainWindow.isDestroyed()) {
      mainWindow.close();
    }
  });

  ipcMain.on(WINDOW_CHANNELS.enterMiniDesk, (event) => {
    if (!isTrustedSender(getSenderUrl(event))) return;
    callbacks.onEnterMiniDesk();
  });

  ipcMain.on(WINDOW_CHANNELS.restoreMain, (event) => {
    if (!isTrustedSender(getSenderUrl(event))) return;
    callbacks.onRestoreMain();
  });

  ipcMain.on(WINDOW_CHANNELS.miniSend, (event, text: string) => {
    if (!isTrustedSender(getSenderUrl(event))) return;
    const clean = sanitizeText(text);
    if (!clean) return;
    callbacks.onMiniSend(clean);
  });

  ipcMain.on(WINDOW_CHANNELS.resizeMiniDesk, (event, height: number) => {
    if (!isTrustedSender(getSenderUrl(event))) return;
    if (typeof height !== 'number' || !Number.isFinite(height)) return;
    callbacks.onResizeMiniDesk(height);
  });

  ipcMain.on(WINDOW_CHANNELS.setActiveTask, (event, task: ActiveTaskInfo | null) => {
    if (!isTrustedSender(getSenderUrl(event))) return;
    if (task === null) {
      callbacks.onSetActiveTask(null);
      return;
    }
    if (
      !task ||
      typeof task !== 'object' ||
      typeof task.taskId !== 'string' ||
      !TASK_ID_RE.test(task.taskId)
    ) {
      return;
    }
    callbacks.onSetActiveTask({
      taskId: task.taskId,
      instruction: sanitizeText(task.instruction),
    });
  });

  ipcMain.on(WINDOW_CHANNELS.setScreenBorder, (event, active: boolean) => {
    if (!isTrustedSender(getSenderUrl(event))) return;
    callbacks.onSetScreenBorder(Boolean(active));
  });

  ipcMain.handle(WINDOW_CHANNELS.getActiveTask, (event) => {
    if (!isTrustedSender(getSenderUrl(event))) {
      throw new Error('Untrusted renderer origin.');
    }
    return callbacks.getActiveTask();
  });

  ipcMain.handle(WINDOW_CHANNELS.isMaximized, (event) => {
    if (!isTrustedSender(getSenderUrl(event))) {
      throw new Error('Untrusted renderer origin.');
    }
    return mainWindow.isDestroyed() ? false : mainWindow.isMaximized();
  });

  ipcMain.handle(WINDOW_CHANNELS.selectWorkspaceFolder, async (event) => {
    if (!isTrustedSender(getSenderUrl(event))) {
      throw new Error('Untrusted renderer origin.');
    }
    if (mainWindow.isDestroyed()) return null;
    const result = await dialog.showOpenDialog(mainWindow, {
      title: 'Choose workspace folder',
      properties: ['openDirectory'],
    });
    if (result.canceled || result.filePaths.length === 0) {
      return null;
    }
    return result.filePaths[0];
  });

  const notifyMaximized = () => {
    if (!mainWindow.isDestroyed()) {
      mainWindow.webContents.send(
        WINDOW_CHANNELS.maximizedChanged,
        mainWindow.isMaximized()
      );
    }
  };

  activeMaximizedListener = notifyMaximized;
  mainWindow.on('maximize', notifyMaximized);
  mainWindow.on('unmaximize', notifyMaximized);
}
