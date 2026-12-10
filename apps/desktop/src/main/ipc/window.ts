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

  ipcMain.on(WINDOW_CHANNELS.minimize, () => {
    mainWindow.minimize();
  });

  ipcMain.on(WINDOW_CHANNELS.toggleMaximize, () => {
    if (mainWindow.isMaximized()) {
      mainWindow.unmaximize();
    } else {
      mainWindow.maximize();
    }
  });

  ipcMain.on(WINDOW_CHANNELS.close, () => {
    mainWindow.close();
  });

  ipcMain.on(WINDOW_CHANNELS.enterMiniDesk, () => {
    callbacks.onEnterMiniDesk();
  });

  ipcMain.on(WINDOW_CHANNELS.restoreMain, () => {
    callbacks.onRestoreMain();
  });

  ipcMain.on(WINDOW_CHANNELS.miniSend, (_event, text: string) => {
    const clean = sanitizeText(text);
    if (!clean) return;
    callbacks.onMiniSend(clean);
  });

  ipcMain.on(WINDOW_CHANNELS.resizeMiniDesk, (_event, height: number) => {
    if (typeof height !== 'number' || !Number.isFinite(height)) return;
    callbacks.onResizeMiniDesk(height);
  });

  ipcMain.on(WINDOW_CHANNELS.setActiveTask, (_event, task: ActiveTaskInfo | null) => {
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

  ipcMain.on(WINDOW_CHANNELS.setScreenBorder, (_event, active: boolean) => {
    callbacks.onSetScreenBorder(Boolean(active));
  });

  ipcMain.handle(WINDOW_CHANNELS.getActiveTask, () => callbacks.getActiveTask());

  ipcMain.handle(WINDOW_CHANNELS.isMaximized, () => mainWindow.isMaximized());

  ipcMain.handle(WINDOW_CHANNELS.selectWorkspaceFolder, async () => {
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

  mainWindow.on('maximize', notifyMaximized);
  mainWindow.on('unmaximize', notifyMaximized);
}
