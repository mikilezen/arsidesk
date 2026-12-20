import { app, ipcMain } from 'electron';
import { ChildProcess, spawn } from 'node:child_process';
import crypto from 'node:crypto';
import fs from 'node:fs';
import http from 'node:http';
import net from 'node:net';
import path from 'node:path';
import { getProviderEnvOverrides } from './provider-store';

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
  const configuredRoot = process.env.ARSIDESK_REPO_ROOT?.trim();
  if (configuredRoot) {
    return path.resolve(configuredRoot);
  }
  if (app.isPackaged) {
    return process.resourcesPath;
  }
  // Compiled output lives in apps/desktop/dist/main; repo root is 4 levels up.
  return path.resolve(__dirname, '../../../..');
}

function resolvePythonExecutable(repoRoot: string): string {
  const configured = process.env.ARSIDESK_PYTHON_PATH?.trim();
  if (configured) {
    return configured;
  }
  const candidates = [
    path.join(repoRoot, 'backend', 'python', 'python.exe'),
    path.join(repoRoot, 'env', 'Scripts', 'python.exe'),
    path.join(repoRoot, '.venv', 'Scripts', 'python.exe'),
    path.join(repoRoot, 'python', 'python.exe'),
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

export function registerAgentIpc(): void {
  ipcMain.removeHandler('agent:get-connection');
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
}

export function getAgentConnectionInfo(): AgentConnectionInfo | null {
  return connectionInfo;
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
    const bundledAgentExe = app.isPackaged
      ? path.join(process.resourcesPath, 'arsidesk-agent', 'arsidesk-agent.exe')
      : '';
    const hasBundledExe = Boolean(bundledAgentExe && fs.existsSync(bundledAgentExe));
    const pythonExe = resolvePythonExecutable(repoRoot);
    const port = await getFreePort();
    const token = crypto.randomBytes(32).toString('hex');
    const baseUrl = `http://${AGENT_HOST}:${port}`;

    const pythonPaths = [
      path.join(repoRoot, 'backend', 'agent', 'src'),
      path.join(repoRoot, 'backend', 'cua', 'src'),
      path.join(repoRoot, 'apps', 'agent', 'src'),
      path.join(repoRoot, 'packages', 'cua', 'src'),
      path.join(repoRoot, 'agent', 'src'),
      path.join(repoRoot, 'cua', 'src'),
      process.env.PYTHONPATH ?? '',
    ].filter(Boolean);

    const sanitizedProcessEnv: NodeJS.ProcessEnv = { ...process.env };
    delete sanitizedProcessEnv.GEMINI_API_KEY;
    delete sanitizedProcessEnv.ANTHROPIC_API_KEY;
    delete sanitizedProcessEnv.OPENAI_API_KEY;
    delete sanitizedProcessEnv.GROQ_API_KEY;
    delete sanitizedProcessEnv.OPENROUTER_API_KEY;
    delete sanitizedProcessEnv.NVIDIA_API_KEY;

    const env: NodeJS.ProcessEnv = {
      ...sanitizedProcessEnv,
      ...(await getProviderEnvOverrides()),
      ARSIDESK_TRACE_DIR:
        process.env.ARSIDESK_TRACE_DIR ?? path.join(app.getPath('userData'), 'trace'),
      ARSIDESK_AGENT_HOST: AGENT_HOST,
      ARSIDESK_AGENT_PORT: String(port),
      ARSIDESK_AGENT_TOKEN: token,
      ARSIDESK_CORS_ORIGINS:
        process.env.ARSIDESK_CORS_ORIGINS ??
        'http://localhost:5173,http://127.0.0.1:5173,null',
      PYTHONPATH: pythonPaths.join(path.delimiter),
    };

    const child = hasBundledExe
      ? spawn(bundledAgentExe, [], {
          cwd: path.dirname(bundledAgentExe),
          env,
          stdio: ['ignore', 'pipe', 'pipe'],
          windowsHide: true,
        })
      : spawn(pythonExe, ['-m', 'arsidesk.main'], {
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
