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
} as const;

interface WindowIpcCallbacks {
  onEnterMiniDesk: () => void;
  onRestoreMain: () => void;
  onMiniSend: (text: string) => void;
  onResizeMiniDesk: (height: number) => void;
}

export function registerWindowIpc(
  mainWindow: BrowserWindow,
  callbacks: WindowIpcCallbacks
): void {
  ipcMain.removeHandler(WINDOW_CHANNELS.isMaximized);
  ipcMain.removeHandler(WINDOW_CHANNELS.selectWorkspaceFolder);
  ipcMain.removeAllListeners(WINDOW_CHANNELS.minimize);
  ipcMain.removeAllListeners(WINDOW_CHANNELS.toggleMaximize);
  ipcMain.removeAllListeners(WINDOW_CHANNELS.close);
  ipcMain.removeAllListeners(WINDOW_CHANNELS.enterMiniDesk);
  ipcMain.removeAllListeners(WINDOW_CHANNELS.restoreMain);
  ipcMain.removeAllListeners(WINDOW_CHANNELS.miniSend);
  ipcMain.removeAllListeners(WINDOW_CHANNELS.resizeMiniDesk);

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
    callbacks.onMiniSend(text);
  });

  ipcMain.on(WINDOW_CHANNELS.resizeMiniDesk, (_event, height: number) => {
    callbacks.onResizeMiniDesk(height);
  });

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
