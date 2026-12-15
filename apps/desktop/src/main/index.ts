import { app, BrowserWindow } from 'electron';
import path from 'node:path';
import {
  getAgentConnectionInfo,
  registerAgentIpc,
  startAgentProcess,
  stopAgentProcess,
} from './agent-process';
import { registerProviderStoreIpc } from './provider-store';
import { createMainWindow, focusMainWindow } from './window';

function handleSquirrelEvent(): boolean {
  if (process.platform !== 'win32') return false;
  const squirrelEvents = new Set([
    '--squirrel-install',
    '--squirrel-updated',
    '--squirrel-uninstall',
    '--squirrel-obsolete',
  ]);
  if (process.argv.some((arg) => squirrelEvents.has(arg))) {
    app.quit();
    return true;
  }
  return false;
}

if (handleSquirrelEvent()) {
  process.exit(0);
}

const gotSingleInstanceLock = app.requestSingleInstanceLock();
if (!gotSingleInstanceLock) {
  app.quit();
  process.exit(0);
}

app.on('second-instance', () => {
  focusMainWindow();
});

app.commandLine.appendSwitch('disable-gpu-shader-disk-cache');
app.setPath('sessionData', path.join(app.getPath('userData'), 'session'));

app.whenReady().then(() => {
  registerAgentIpc();
  registerProviderStoreIpc(getAgentConnectionInfo);
  void startAgentProcess().catch((err) => {
    console.error('Failed to start ArsiDesk agent FastAPI server:', err);
  });
  createMainWindow();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createMainWindow();
    }
  });
});

app.on('will-quit', () => {
  stopAgentProcess();
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit();
  }
});
