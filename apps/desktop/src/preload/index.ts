import { contextBridge, ipcRenderer } from 'electron';

export interface WindowControlsApi {
  minimize: () => void;
  toggleMaximize: () => void;
  close: () => void;
  isMaximized: () => Promise<boolean>;
  onMaximizedChange: (callback: (isMaximized: boolean) => void) => () => void;
  enterMiniDesk: () => void;
  restoreMain: () => void;
  sendFromMini: (text: string) => void;
  onMiniTaskSubmitted: (callback: (text: string) => void) => () => void;
  selectWorkspaceFolder: () => Promise<string | null>;
  resizeMiniDesk: (height: number) => void;
}

const windowControlsApi: WindowControlsApi = {
  minimize: () => ipcRenderer.send('window:minimize'),
  toggleMaximize: () => ipcRenderer.send('window:toggle-maximize'),
  close: () => ipcRenderer.send('window:close'),
  isMaximized: () => ipcRenderer.invoke('window:is-maximized'),
  onMaximizedChange: (callback) => {
    const listener = (_event: Electron.IpcRendererEvent, value: boolean) => {
      callback(value);
    };
    ipcRenderer.on('window:maximized-changed', listener);
    return () => {
      ipcRenderer.removeListener('window:maximized-changed', listener);
    };
  },
  enterMiniDesk: () => ipcRenderer.send('window:enter-mini-desk'),
  restoreMain: () => ipcRenderer.send('window:restore-main'),
  sendFromMini: (text: string) => ipcRenderer.send('window:mini-send', text),
  onMiniTaskSubmitted: (callback) => {
    const listener = (_event: Electron.IpcRendererEvent, text: string) => {
      callback(text);
    };
    ipcRenderer.on('window:main-task-submitted', listener);
    return () => {
      ipcRenderer.removeListener('window:main-task-submitted', listener);
    };
  },
  selectWorkspaceFolder: () => ipcRenderer.invoke('window:select-workspace-folder'),
  resizeMiniDesk: (height: number) => ipcRenderer.send('window:resize-mini-desk', height),
};

contextBridge.exposeInMainWorld('arsideskWindow', windowControlsApi);
