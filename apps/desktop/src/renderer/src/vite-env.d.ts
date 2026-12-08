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
}

declare global {
  interface Window {
    arsideskWindow?: ArsiDeskWindowApi;
  }
}

export {};
