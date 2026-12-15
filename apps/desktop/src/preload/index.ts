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

contextBridge.exposeInMainWorld('arsideskAgent', {
  getConnection: (): Promise<AgentConnectionInfo | null> =>
    ipcRenderer.invoke('agent:get-connection'),
});

export interface ProviderConfigPublic {
  id: string;
  label: string;
  kind: 'openai' | 'gemini' | 'anthropic' | 'groq' | 'openrouter' | 'openai-compatible';
  installed: boolean;
  baseUrl?: string;
  models: string[];
  hasApiKey: boolean;
  apiKeyPreview?: string;
}

export interface UpsertProviderInput {
  id: string;
  label?: string;
  kind?: 'openai' | 'gemini' | 'anthropic' | 'groq' | 'openrouter' | 'openai-compatible';
  installed?: boolean;
  baseUrl?: string;
  models?: string[];
  apiKey?: string;
  clearApiKey?: boolean;
}

contextBridge.exposeInMainWorld('arsideskProviders', {
  list: (): Promise<ProviderConfigPublic[]> => ipcRenderer.invoke('providers:list'),
  install: (id: string): Promise<ProviderConfigPublic[]> =>
    ipcRenderer.invoke('providers:install', id),
  upsert: (input: UpsertProviderInput): Promise<ProviderConfigPublic[]> =>
    ipcRenderer.invoke('providers:upsert', input),
  remove: (id: string): Promise<ProviderConfigPublic[]> =>
    ipcRenderer.invoke('providers:remove', id),
  test: (input: {
    id: string;
    apiKey?: string;
    baseUrl?: string;
  }): Promise<{ ok: boolean; message: string }> => ipcRenderer.invoke('providers:test', input),
});
