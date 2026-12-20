import { app, ipcMain, safeStorage } from 'electron';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';

export interface ProviderKeyStatus {
  configured: boolean;
  masked: string;
}

const PROVIDER_ENV_KEYS: Record<string, string> = {
  gemini: 'GEMINI_API_KEY',
  anthropic: 'ANTHROPIC_API_KEY',
  openai: 'OPENAI_API_KEY',
  groq: 'GROQ_API_KEY',
  openrouter: 'OPENROUTER_API_KEY',
  nvidia: 'NVIDIA_API_KEY',
};

interface StoredKeyRecord {
  encrypted: boolean;
  value: string;
}

function getStorePath(): string {
  return path.join(app.getPath('userData'), 'provider-keys.json');
}

function readRawStore(): Record<string, StoredKeyRecord> {
  const storePath = getStorePath();
  if (!fs.existsSync(storePath)) {
    return {};
  }
  try {
    const raw = fs.readFileSync(storePath, 'utf8');
    const parsed = JSON.parse(raw) as unknown;
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
      return parsed as Record<string, StoredKeyRecord>;
    }
  } catch {
    // Ignore malformed store
  }
  return {};
}

function writeRawStore(data: Record<string, StoredKeyRecord>): void {
  const storePath = getStorePath();
  fs.mkdirSync(path.dirname(storePath), { recursive: true });
  fs.writeFileSync(storePath, JSON.stringify(data, null, 2), 'utf8');
}

async function decryptRecord(record: StoredKeyRecord | undefined): Promise<string> {
  if (!record || typeof record.value !== 'string' || !record.value) {
    return '';
  }
  if (record.encrypted) {
    if (!(await safeStorage.isAsyncEncryptionAvailable())) {
      return '';
    }
    try {
      const decrypted = await safeStorage.decryptStringAsync(Buffer.from(record.value, 'base64'));
      if (typeof decrypted === 'string') return decrypted;
      const obj = decrypted as { result?: string; plainText?: string };
      return String(obj?.result ?? obj?.plainText ?? '');
    } catch {
      return '';
    }
  }
  return record.value;
}

async function encryptValue(plain: string): Promise<StoredKeyRecord> {
  if (await safeStorage.isAsyncEncryptionAvailable()) {
    const buf = await safeStorage.encryptStringAsync(plain);
    return { encrypted: true, value: buf.toString('base64') };
  }
  return { encrypted: false, value: plain };
}

function maskKey(plain: string): string {
  const trimmed = plain.trim();
  if (!trimmed) return '';
  if (trimmed.length <= 8) return '••••••••';
  return `${trimmed.slice(0, 4)}••••${trimmed.slice(-4)}`;
}

export async function getAllProviderKeys(): Promise<Record<string, string>> {
  const raw = readRawStore();
  const result: Record<string, string> = {};
  for (const providerId of Object.keys(PROVIDER_ENV_KEYS)) {
    const decrypted = (await decryptRecord(raw[providerId])).trim();
    if (decrypted) {
      result[providerId] = decrypted;
    }
  }
  return result;
}

export async function getProviderEnvOverrides(): Promise<Record<string, string>> {
  const keys = await getAllProviderKeys();
  const envOverrides: Record<string, string> = {};
  for (const [providerId, envName] of Object.entries(PROVIDER_ENV_KEYS)) {
    if (keys[providerId]) {
      envOverrides[envName] = keys[providerId];
    }
  }
  return envOverrides;
}

export async function getProviderKeyStatusMap(): Promise<Record<string, ProviderKeyStatus>> {
  const keys = await getAllProviderKeys();
  const statusMap: Record<string, ProviderKeyStatus> = {};
  for (const providerId of Object.keys(PROVIDER_ENV_KEYS)) {
    const val = keys[providerId] ?? '';
    statusMap[providerId] = {
      configured: Boolean(val),
      masked: maskKey(val),
    };
  }
  return statusMap;
}

function pushKeysToAgent(
  connection: { baseUrl: string; token: string } | null,
  keys: Record<string, string>
): Promise<void> {
  if (!connection) return Promise.resolve();
  return new Promise((resolve) => {
    const url = new URL(`${connection.baseUrl}/providers/keys`);
    const body = JSON.stringify({ keys });
    const req = http.request(
      {
        hostname: url.hostname,
        port: url.port,
        path: url.pathname,
        method: 'POST',
        headers: {
          Authorization: `Bearer ${connection.token}`,
          'Content-Type': 'application/json',
          'Content-Length': Buffer.byteLength(body),
        },
      },
      (res) => {
        res.resume();
        resolve();
      }
    );
    req.on('error', () => resolve());
    req.setTimeout(3_000, () => {
      req.destroy();
      resolve();
    });
    req.write(body);
    req.end();
  });
}

function isTrustedSender(senderUrl: string): boolean {
  if (!senderUrl) return false;
  return (
    senderUrl.startsWith('file://') ||
    senderUrl.startsWith('http://localhost:') ||
    senderUrl.startsWith('http://127.0.0.1:')
  );
}

export function registerProviderStoreIpc(
  getConnection: () => { baseUrl: string; token: string } | null
): void {
  ipcMain.removeHandler('providers:get-key-status');
  ipcMain.handle('providers:get-key-status', async (event) => {
    const senderUrl = event.senderFrame?.url ?? '';
    if (!isTrustedSender(senderUrl)) {
      throw new Error('Untrusted renderer origin.');
    }
    return await getProviderKeyStatusMap();
  });

  ipcMain.removeHandler('providers:set-key');
  ipcMain.handle(
    'providers:set-key',
    async (event, providerId: string, apiKey: string): Promise<ProviderKeyStatus> => {
      const senderUrl = event.senderFrame?.url ?? '';
      if (!isTrustedSender(senderUrl)) {
        throw new Error('Untrusted renderer origin.');
      }
      const key = String(providerId || '').trim().toLowerCase();
      if (!(key in PROVIDER_ENV_KEYS)) {
        throw new Error(`Unknown provider: ${providerId}`);
      }
      const cleaned = String(apiKey || '').trim();
      const raw = readRawStore();
      if (cleaned) {
        raw[key] = await encryptValue(cleaned);
      } else {
        delete raw[key];
      }
      writeRawStore(raw);
      await pushKeysToAgent(getConnection(), { [key]: cleaned });
      return {
        configured: Boolean(cleaned),
        masked: maskKey(cleaned),
      };
    }
  );
}
