/// <reference types="vite/client" />

interface ArsiDeskWindowApi {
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

interface ArsiDeskAgentApi {
  getConnection: () => Promise<{ baseUrl: string; token: string } | null>;
  getProviderKeyStatus: () => Promise<
    Record<string, { configured: boolean; masked: string }>
  >;
  setProviderKey: (
    providerId: string,
    apiKey: string
  ) => Promise<{ configured: boolean; masked: string }>;
}

declare global {
  interface Window {
    arsideskWindow?: ArsiDeskWindowApi;
    arsideskAgent?: ArsiDeskAgentApi;
  }
}

export {};
