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
}

export type ProviderKind =
  | 'openai'
  | 'gemini'
  | 'anthropic'
  | 'groq'
  | 'openrouter'
  | 'openai-compatible';

export interface ElectronProviderConfig {
  id: string;
  label: string;
  kind: ProviderKind;
  installed: boolean;
  baseUrl?: string;
  models: string[];
  hasApiKey: boolean;
  apiKeyPreview?: string;
}

export interface UpsertProviderInput {
  id: string;
  label?: string;
  kind?: ProviderKind;
  installed?: boolean;
  baseUrl?: string;
  models?: string[];
  apiKey?: string;
  clearApiKey?: boolean;
}

interface ArsiDeskProvidersApi {
  list: () => Promise<ElectronProviderConfig[]>;
  install: (id: string) => Promise<ElectronProviderConfig[]>;
  upsert: (input: UpsertProviderInput) => Promise<ElectronProviderConfig[]>;
  remove: (id: string) => Promise<ElectronProviderConfig[]>;
  test: (input: {
    id: string;
    apiKey?: string;
    baseUrl?: string;
  }) => Promise<{ ok: boolean; message: string }>;
}

declare global {
  interface Window {
    arsideskWindow?: ArsiDeskWindowApi;
    arsideskAgent?: ArsiDeskAgentApi;
    arsideskProviders?: ArsiDeskProvidersApi;
  }
}

export {};
