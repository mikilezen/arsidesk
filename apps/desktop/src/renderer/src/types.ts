export type PageId = 'new-task' | 'history' | 'traces' | 'settings';

export type ThemeMode = 'dark' | 'light';

export type SupportedLanguage = 'English' | 'Amharic' | 'Afaan Oromoo' | 'Tigrinya';

export type TaskStatus = 'pending' | 'completed' | 'failed';

export type AppToolName =
  | 'Word'
  | 'Excel'
  | 'PowerPoint'
  | 'Outlook'
  | 'Files'
  | 'Edge'
  | 'Chrome'
  | 'Telegram';

export interface HistoryItem {
  id: string;
  summary: string;
  tool: AppToolName;
  status: TaskStatus;
  timestamp: string;
  outputPath?: string;
}

export interface TraceStep {
  time: string;
  title: string;
  toolCall: string;
  app: AppToolName;
}

export interface TraceItem {
  id: string;
  title: string;
  subtitle: string;
  app: AppToolName;
  status: TaskStatus;
  verified: boolean;
  steps: TraceStep[];
}

export interface ExamplePrompt {
  id: string;
  title: string;
  description: string;
  prompt: string;
  app: AppToolName;
}

export type ApprovalMode = 'ask' | 'approve-for-me' | 'full-access';

export type ProviderKind =
  | 'openai'
  | 'gemini'
  | 'anthropic'
  | 'groq'
  | 'openrouter'
  | 'openai-compatible';

export interface ProviderCatalogEntry {
  id: string;
  label?: string;
  kind?: ProviderKind;
  installed?: boolean;
  baseUrl?: string;
  models: string[];
  configured: boolean;
  apiKeyPreview?: string;
}

export interface AppSettings {
  theme: ThemeMode;
  language: SupportedLanguage;
  provider: string;
  model?: string;
  allowReplaceDelete: boolean;
  approvalMode?: ApprovalMode;
}
