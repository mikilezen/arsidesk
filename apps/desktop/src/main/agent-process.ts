import { ipcMain } from 'electron';
import { ChildProcess, spawn } from 'node:child_process';
import crypto from 'node:crypto';
import fs from 'node:fs';
import http from 'node:http';
import net from 'node:net';
import path from 'node:path';
import {
  getAgentProviderEnv,
  getAgentProvidersPayload,
  installProvider,
  listProviders,
  removeProvider,
  testProviderConnection,
  upsertProvider,
  type ProviderConfigPublic,
  type ProviderTestInput,
  type ProviderTestResult,
  type UpsertProviderInput,
} from './provider-config';

export interface AgentConnectionInfo {
  baseUrl: string;
  token: string;
}

const AGENT_HOST = '127.0.0.1';
const HEALTH_TIMEOUT_MS = 15_000;
const HEALTH_POLL_INTERVAL_MS = 250;

let agentChild: ChildProcess | null = null;
let connectionInfo: AgentConnectionInfo | null = null;
let startPromise: Promise<AgentConnectionInfo> | null = null;

function findRepoRoot(): string {
  // Compiled output lives in apps/desktop/dist/main; repo root is 4 levels up.
  return path.resolve(__dirname, '../../../..');
}

function resolvePythonExecutable(repoRoot: string): string {
  const configured = process.env.ARSIDESK_PYTHON_PATH?.trim();
  if (configured) {
    return configured;
  }
  const candidates = [
    path.join(repoRoot, 'env', 'Scripts', 'python.exe'),
    path.join(repoRoot, '.venv', 'Scripts', 'python.exe'),
    path.join(repoRoot, 'env', 'bin', 'python'),
    path.join(repoRoot, '.venv', 'bin', 'python'),
  ];
  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) {
      return candidate;
    }
  }
  return 'python';
}

function getFreePort(): Promise<number> {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.unref();
    server.on('error', reject);
    server.listen(0, AGENT_HOST, () => {
      const address = server.address();
      if (!address || typeof address === 'string') {
        server.close(() => reject(new Error('Failed to allocate a free TCP port.')));
        return;
      }
      const { port } = address;
      server.close((err) => {
        if (err) reject(err);
        else resolve(port);
      });
    });
  });
}

function probeHealth(baseUrl: string): Promise<boolean> {
  return new Promise((resolve) => {
    const req = http.get(`${baseUrl}/health`, (res) => {
      res.resume();
      resolve(res.statusCode === 200);
    });
    req.on('error', () => resolve(false));
    req.setTimeout(1_000, () => {
      req.destroy();
      resolve(false);
    });
  });
}

async function waitForHealth(baseUrl: string, child: ChildProcess): Promise<void> {
  const deadline = Date.now() + HEALTH_TIMEOUT_MS;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) {
      throw new Error(`Agent FastAPI process exited early with code ${child.exitCode}.`);
    }
    if (await probeHealth(baseUrl)) {
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, HEALTH_POLL_INTERVAL_MS));
  }
  throw new Error('Timed out waiting for the ArsiDesk FastAPI server to become healthy.');
}

function isTrustedSender(senderUrl: string): boolean {
  if (!senderUrl) return false;
  return (
    senderUrl.startsWith('file://') ||
    senderUrl.startsWith('http://localhost:') ||
    senderUrl.startsWith('http://127.0.0.1:')
  );
}

async function syncProvidersToAgent(): Promise<void> {
  if (!connectionInfo) return;
  const body = JSON.stringify({ providers: getAgentProvidersPayload() });
  const targetUrl = new URL(`${connectionInfo.baseUrl}/providers/config`);
  await new Promise<void>((resolve) => {
    const req = http.request(
      targetUrl,
      {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Content-Length': Buffer.byteLength(body),
          Authorization: `Bearer ${connectionInfo?.token ?? ''}`,
        },
      },
      (res) => {
        res.resume();
        resolve();
      }
    );
    req.on('error', () => resolve());
    req.setTimeout(2_000, () => {
      req.destroy();
      resolve();
    });
    req.write(body);
    req.end();
  });
}

export function registerAgentIpc(): void {
  ipcMain.removeHandler('agent:get-connection');
  ipcMain.removeHandler('providers:list');
  ipcMain.removeHandler('providers:install');
  ipcMain.removeHandler('providers:upsert');
  ipcMain.removeHandler('providers:remove');
  ipcMain.removeHandler('providers:test');

  ipcMain.handle('agent:get-connection', async (event): Promise<AgentConnectionInfo | null> => {
    const senderUrl = event.senderFrame?.url ?? '';
    if (!isTrustedSender(senderUrl)) {
      throw new Error('Untrusted renderer origin.');
    }
    if (connectionInfo) {
      return connectionInfo;
    }
    if (startPromise) {
      return startPromise;
    }
    return null;
  });

  ipcMain.handle('providers:list', async (event): Promise<ProviderConfigPublic[]> => {
    const senderUrl = event.senderFrame?.url ?? '';
    if (!isTrustedSender(senderUrl)) {
      throw new Error('Untrusted renderer origin.');
    }
    return listProviders();
  });

  ipcMain.handle('providers:install', async (event, id: string): Promise<ProviderConfigPublic[]> => {
    const senderUrl = event.senderFrame?.url ?? '';
    if (!isTrustedSender(senderUrl)) {
      throw new Error('Untrusted renderer origin.');
    }
    const updated = installProvider(id);
    await syncProvidersToAgent();
    return updated;
  });

  ipcMain.handle(
    'providers:upsert',
    async (event, input: UpsertProviderInput): Promise<ProviderConfigPublic[]> => {
      const senderUrl = event.senderFrame?.url ?? '';
      if (!isTrustedSender(senderUrl)) {
        throw new Error('Untrusted renderer origin.');
      }
      const updated = upsertProvider(input);
      await syncProvidersToAgent();
      return updated;
    }
  );

  ipcMain.handle('providers:remove', async (event, id: string): Promise<ProviderConfigPublic[]> => {
    const senderUrl = event.senderFrame?.url ?? '';
    if (!isTrustedSender(senderUrl)) {
      throw new Error('Untrusted renderer origin.');
    }
    const updated = removeProvider(id);
    await syncProvidersToAgent();
    return updated;
  });

  ipcMain.handle(
    'providers:test',
    async (event, input: ProviderTestInput): Promise<ProviderTestResult> => {
      const senderUrl = event.senderFrame?.url ?? '';
      if (!isTrustedSender(senderUrl)) {
        throw new Error('Untrusted renderer origin.');
      }
      return testProviderConnection(input);
    }
  );
}

export async function startAgentProcess(): Promise<AgentConnectionInfo> {
  if (connectionInfo) {
    return connectionInfo;
  }
  if (startPromise) {
    return startPromise;
  }

  startPromise = (async () => {
    const repoRoot = findRepoRoot();
    const pythonExe = resolvePythonExecutable(repoRoot);
    const port = await getFreePort();
    const token = crypto.randomBytes(32).toString('hex');
    const baseUrl = `http://${AGENT_HOST}:${port}`;

    const pythonPaths = [
      path.join(repoRoot, 'apps', 'agent', 'src'),
      path.join(repoRoot, 'packages', 'cua', 'src'),
      process.env.PYTHONPATH ?? '',
    ].filter(Boolean);

    const env: NodeJS.ProcessEnv = {
      ...process.env,
      ...getAgentProviderEnv(),
      ARSIDESK_AGENT_HOST: AGENT_HOST,
      ARSIDESK_AGENT_PORT: String(port),
      ARSIDESK_AGENT_TOKEN: token,
      ARSIDESK_CORS_ORIGINS:
        process.env.ARSIDESK_CORS_ORIGINS ??
        'http://localhost:5173,http://127.0.0.1:5173,null',
      PYTHONPATH: pythonPaths.join(path.delimiter),
    };

    const child = spawn(pythonExe, ['-m', 'arsidesk.main'], {
      cwd: repoRoot,
      env,
      stdio: ['ignore', 'pipe', 'pipe'],
      windowsHide: true,
    });

    agentChild = child;

    child.stderr?.on('data', (chunk: Buffer) => {
      const text = chunk.toString().trim();
      if (text) {
        console.error(`[arsidesk-agent] ${text}`);
      }
    });

    child.once('exit', () => {
      if (agentChild === child) {
        agentChild = null;
        connectionInfo = null;
        startPromise = null;
      }
    });

    await waitForHealth(baseUrl, child);
    connectionInfo = { baseUrl, token };
    return connectionInfo;
  })();

  try {
    return await startPromise;
  } catch (err) {
    stopAgentProcess();
    throw err;
  }
}

export function stopAgentProcess(): void {
  if (agentChild && agentChild.exitCode === null) {
    agentChild.kill();
  }
  agentChild = null;
  connectionInfo = null;
  startPromise = null;
}
