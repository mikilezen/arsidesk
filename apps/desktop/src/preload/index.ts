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
  setActiveTask: (task: { taskId: string; instruction: string } | null) => void;
  getActiveTask: () => Promise<{ taskId: string; instruction: string } | null>;
  onActiveTaskChanged: (
    callback: (task: { taskId: string; instruction: string } | null) => void
  ) => () => void;
  setScreenBorderActive: (active: boolean) => void;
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
  setActiveTask: (task) => ipcRenderer.send('window:set-active-task', task),
  getActiveTask: () => ipcRenderer.invoke('window:get-active-task'),
  onActiveTaskChanged: (callback) => {
    const listener = (
      _event: Electron.IpcRendererEvent,
      task: { taskId: string; instruction: string } | null
    ) => {
      callback(task);
    };
    ipcRenderer.on('window:active-task-changed', listener);
    return () => {
      ipcRenderer.removeListener('window:active-task-changed', listener);
    };
  },
  setScreenBorderActive: (active: boolean) => ipcRenderer.send('window:set-screen-border', active),
};

contextBridge.exposeInMainWorld('arsideskWindow', windowControlsApi);

export interface AgentConnectionInfo {
  baseUrl: string;
  token: string;
}

export interface ProviderKeyStatus {
  configured: boolean;
  masked: string;
}

contextBridge.exposeInMainWorld('arsideskAgent', {
  getConnection: (): Promise<AgentConnectionInfo | null> =>
    ipcRenderer.invoke('agent:get-connection'),
  getProviderKeyStatus: (): Promise<Record<string, ProviderKeyStatus>> =>
    ipcRenderer.invoke('providers:get-key-status'),
  setProviderKey: (providerId: string, apiKey: string): Promise<ProviderKeyStatus> =>
    ipcRenderer.invoke('providers:set-key', providerId, apiKey),
});
