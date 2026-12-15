import { app, safeStorage } from 'electron';
import fs from 'node:fs';
import path from 'node:path';

export type ProviderKind =
  | 'openai'
  | 'gemini'
  | 'anthropic'
  | 'groq'
  | 'openrouter'
  | 'openai-compatible';

export interface ProviderConfigPublic {
  id: string;
  label: string;
  kind: ProviderKind;
  installed: boolean;
  baseUrl?: string;
  models: string[];
  hasApiKey: boolean;
  apiKeyPreview?: string;
}

export interface AgentProviderPayload {
  id: string;
  label: string;
  kind: ProviderKind;
  api_key?: string;
  base_url?: string;
  models: string[];
  enabled: boolean;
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

interface StoredProviderEntry {
  id: string;
  label: string;
  kind: ProviderKind;
  installed: boolean;
  baseUrl?: string;
  models: string[];
  encryptedApiKey?: string;
  plainApiKey?: string;
  apiKeyPreview?: string;
}

interface StoredProviderFile {
  version: 1;
  providers: StoredProviderEntry[];
}

const BUILTIN_PROVIDERS: Omit<StoredProviderEntry, 'encryptedApiKey' | 'plainApiKey' | 'apiKeyPreview'>[] = [
  {
    id: 'gemini',
    label: 'Gemini',
    kind: 'gemini',
    installed: true,
    models: ['gemini-3.5-flash'],
  },
  {
    id: 'openai',
    label: 'OpenAI',
    kind: 'openai',
    installed: true,
    models: [],
  },
];

const BUILTIN_IDS = new Set(BUILTIN_PROVIDERS.map((p) => p.id));

const ENV_KEY_BY_PROVIDER: Record<string, string> = {
  openai: 'OPENAI_API_KEY',
  gemini: 'GEMINI_API_KEY',
  anthropic: 'ANTHROPIC_API_KEY',
  groq: 'GROQ_API_KEY',
  openrouter: 'OPENROUTER_API_KEY',
};

function getConfigFilePath(): string {
  return path.join(app.getPath('userData'), 'provider-config.json');
}

function sanitizeProviderId(raw: string): string {
  return raw
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9_-]/g, '-')
    .replace(/-+/g, '-')
    .replace(/^-|-$/g, '')
    .slice(0, 32);
}

function makeKeyPreview(apiKey: string): string {
  const trimmed = apiKey.trim();
  if (!trimmed) return '';
  if (trimmed.length <= 4) return '••••';
  return `••••${trimmed.slice(-4)}`;
}

function encryptApiKey(apiKey: string): {
  encryptedApiKey?: string;
  plainApiKey?: string;
  apiKeyPreview: string;
} {
  const cleaned = apiKey.trim();
  const preview = makeKeyPreview(cleaned);
  if (!cleaned) {
    return { apiKeyPreview: '' };
  }
  if (safeStorage.isEncryptionAvailable()) {
    const encrypted = safeStorage.encryptString(cleaned).toString('base64');
    return { encryptedApiKey: encrypted, apiKeyPreview: preview };
  }
  return { plainApiKey: cleaned, apiKeyPreview: preview };
}

function decryptApiKey(entry: StoredProviderEntry): string {
  if (entry.encryptedApiKey) {
    try {
      if (safeStorage.isEncryptionAvailable()) {
        return safeStorage.decryptString(Buffer.from(entry.encryptedApiKey, 'base64'));
      }
    } catch {
      return '';
    }
  }
  return entry.plainApiKey ?? '';
}

function defaultEntries(): StoredProviderEntry[] {
  return BUILTIN_PROVIDERS.map((p) => ({
    ...p,
    models: [...p.models],
  }));
}

function readStoredFile(): StoredProviderEntry[] {
  const filePath = getConfigFilePath();
  if (!fs.existsSync(filePath)) {
    return defaultEntries();
  }
  try {
    const raw = fs.readFileSync(filePath, 'utf-8');
    const parsed = JSON.parse(raw) as Partial<StoredProviderFile>;
    const savedList = Array.isArray(parsed.providers) ? parsed.providers : [];
    const byId = new Map<string, StoredProviderEntry>();
    for (const builtin of defaultEntries()) {
      byId.set(builtin.id, builtin);
    }
    for (const item of savedList) {
      if (!item || typeof item.id !== 'string') continue;
      const id = sanitizeProviderId(item.id);
      if (!id) continue;
      const existing = byId.get(id);
      const models = Array.isArray(item.models)
        ? item.models.filter((m): m is string => typeof m === 'string' && m.trim().length > 0)
        : existing?.models ?? [];
      byId.set(id, {
        id,
        label: typeof item.label === 'string' && item.label.trim() ? item.label.trim() : existing?.label ?? id,
        kind: item.kind ?? existing?.kind ?? 'openai-compatible',
        installed: typeof item.installed === 'boolean' ? item.installed : existing?.installed ?? true,
        baseUrl: typeof item.baseUrl === 'string' && item.baseUrl.trim() ? item.baseUrl.trim() : undefined,
        models: models.length > 0 ? models : existing?.models ?? [],
        encryptedApiKey: typeof item.encryptedApiKey === 'string' ? item.encryptedApiKey : undefined,
        plainApiKey: typeof item.plainApiKey === 'string' ? item.plainApiKey : undefined,
        apiKeyPreview: typeof item.apiKeyPreview === 'string' ? item.apiKeyPreview : undefined,
      });
    }
    return Array.from(byId.values());
  } catch {
    return defaultEntries();
  }
}

function writeStoredFile(entries: StoredProviderEntry[]): void {
  const filePath = getConfigFilePath();
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  const payload: StoredProviderFile = {
    version: 1,
    providers: entries,
  };
  fs.writeFileSync(filePath, JSON.stringify(payload, null, 2), 'utf-8');
}

function toPublicConfig(entry: StoredProviderEntry): ProviderConfigPublic {
  const hasKey = Boolean(entry.encryptedApiKey || entry.plainApiKey);
  return {
    id: entry.id,
    label: entry.label,
    kind: entry.kind,
    installed: entry.installed,
    baseUrl: entry.baseUrl,
    models: [...entry.models],
    hasApiKey: hasKey,
    apiKeyPreview: hasKey ? entry.apiKeyPreview || '••••' : undefined,
  };
}

export function listProviders(): ProviderConfigPublic[] {
  return readStoredFile().map(toPublicConfig);
}

export function installProvider(rawId: string): ProviderConfigPublic[] {
  const id = sanitizeProviderId(rawId);
  const entries = readStoredFile();
  const target = entries.find((e) => e.id === id);
  if (!target) {
    throw new Error(`Unknown provider: ${rawId}`);
  }
  target.installed = true;
  writeStoredFile(entries);
  return entries.map(toPublicConfig);
}

export function upsertProvider(input: UpsertProviderInput): ProviderConfigPublic[] {
  const id = sanitizeProviderId(input.id);
  if (!id) {
    throw new Error('Provider ID is required.');
  }
  const entries = readStoredFile();
  const idx = entries.findIndex((e) => e.id === id);
  const existing = idx >= 0 ? entries[idx] : undefined;

  const models =
    input.models !== undefined
      ? input.models.map((m) => m.trim()).filter(Boolean)
      : existing?.models ?? [];

  let encryptedApiKey = existing?.encryptedApiKey;
  let plainApiKey = existing?.plainApiKey;
  let apiKeyPreview = existing?.apiKeyPreview;

  if (input.clearApiKey) {
    encryptedApiKey = undefined;
    plainApiKey = undefined;
    apiKeyPreview = undefined;
  } else if (typeof input.apiKey === 'string' && input.apiKey.trim()) {
    const encrypted = encryptApiKey(input.apiKey);
    encryptedApiKey = encrypted.encryptedApiKey;
    plainApiKey = encrypted.plainApiKey;
    apiKeyPreview = encrypted.apiKeyPreview;
  }

  const updated: StoredProviderEntry = {
    id,
    label: input.label?.trim() || existing?.label || id,
    kind: input.kind ?? existing?.kind ?? 'openai-compatible',
    installed: input.installed ?? existing?.installed ?? true,
    baseUrl:
      input.baseUrl !== undefined
        ? input.baseUrl.trim() || undefined
        : existing?.baseUrl,
    models,
    encryptedApiKey,
    plainApiKey,
    apiKeyPreview,
  };

  if (idx >= 0) {
    entries[idx] = updated;
  } else {
    entries.push(updated);
  }
  writeStoredFile(entries);
  return entries.map(toPublicConfig);
}

export function removeProvider(rawId: string): ProviderConfigPublic[] {
  const id = sanitizeProviderId(rawId);
  let entries = readStoredFile();
  if (BUILTIN_IDS.has(id)) {
    const builtin = BUILTIN_PROVIDERS.find((p) => p.id === id)!;
    entries = entries.map((e) =>
      e.id === id
        ? {
            ...builtin,
            models: [...builtin.models],
            installed: false,
          }
        : e
    );
  } else {
    entries = entries.filter((e) => e.id !== id);
  }
  writeStoredFile(entries);
  return entries.map(toPublicConfig);
}

export function getAgentProvidersPayload(): AgentProviderPayload[] {
  const entries = readStoredFile();
  return entries.map((entry) => {
    const apiKey = decryptApiKey(entry);
    return {
      id: entry.id,
      label: entry.label,
      kind: entry.kind,
      api_key: apiKey || undefined,
      base_url: entry.baseUrl,
      models: [...entry.models],
      enabled: entry.installed,
    };
  });
}

export interface ProviderTestInput {
  id: string;
  apiKey?: string;
  baseUrl?: string;
}

export interface ProviderTestResult {
  ok: boolean;
  message: string;
}

export async function testProviderConnection(
  input: ProviderTestInput
): Promise<ProviderTestResult> {
  const id = sanitizeProviderId(input.id);
  const entry = readStoredFile().find((e) => e.id === id);
  if (!entry) {
    return { ok: false, message: `Provider "${input.id}" not found.` };
  }

  const apiKey = input.apiKey?.trim() || decryptApiKey(entry);
  const baseUrl = (input.baseUrl !== undefined ? input.baseUrl : entry.baseUrl)?.trim() || '';

  if (entry.kind !== 'openai-compatible' && !apiKey) {
    return { ok: false, message: `Enter or save an API key for ${entry.label} first.` };
  }

  let url = '';
  const headers: Record<string, string> = {};

  if (entry.kind === 'gemini') {
    url = `https://generativelanguage.googleapis.com/v1beta/models?pageSize=1&key=${encodeURIComponent(apiKey)}`;
  } else if (entry.kind === 'openai') {
    url = `${(baseUrl || 'https://api.openai.com/v1').replace(/\/+$/, '')}/models`;
    headers.Authorization = `Bearer ${apiKey}`;
  } else if (entry.kind === 'anthropic') {
    url = `${(baseUrl || 'https://api.anthropic.com/v1').replace(/\/+$/, '')}/models`;
    headers['x-api-key'] = apiKey;
    headers['anthropic-version'] = '2023-06-01';
  } else if (entry.kind === 'groq') {
    url = `${(baseUrl || 'https://api.groq.com/openai/v1').replace(/\/+$/, '')}/models`;
    headers.Authorization = `Bearer ${apiKey}`;
  } else if (entry.kind === 'openrouter') {
    url = `${(baseUrl || 'https://openrouter.ai/api/v1').replace(/\/+$/, '')}/models`;
    headers.Authorization = `Bearer ${apiKey}`;
  } else {
    if (!baseUrl) {
      return { ok: false, message: `Enter a Base URL for ${entry.label} first.` };
    }
    url = `${baseUrl.replace(/\/+$/, '')}/models`;
    if (apiKey) {
      headers.Authorization = `Bearer ${apiKey}`;
    }
  }

  try {
    const resp = await fetch(url, {
      method: 'GET',
      headers,
      signal: AbortSignal.timeout(10_000),
    });
    if (resp.ok) {
      return {
        ok: true,
        message: `${entry.label} connection verified (0 tokens used).`,
      };
    }
    return {
      ok: false,
      message: `${entry.label} returned HTTP ${resp.status}. Check your API key or endpoint.`,
    };
  } catch (err) {
    const reason = err instanceof Error ? err.message : 'Network error';
    return { ok: false, message: `${entry.label} test failed: ${reason}` };
  }
}

export function getAgentProviderEnv(): Record<string, string> {
  const payload = getAgentProvidersPayload();
  const env: Record<string, string> = {
    ARSIDESK_PROVIDERS_CONFIG_JSON: JSON.stringify(payload),
  };
  for (const item of payload) {
    const envVar = ENV_KEY_BY_PROVIDER[item.id];
    if (envVar && item.enabled && item.api_key) {
      env[envVar] = item.api_key;
    }
  }
  return env;
}
