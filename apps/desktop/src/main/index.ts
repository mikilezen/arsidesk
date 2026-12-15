import { app, BrowserWindow } from 'electron';
import os from 'node:os';
import path from 'node:path';
import {
  getAgentConnectionInfo,
  registerAgentIpc,
  startAgentProcess,
  stopAgentProcess,
} from './agent-process';
import { registerProviderStoreIpc } from './provider-store';
import { createMainWindow } from './window';

app.commandLine.appendSwitch('disable-gpu-shader-disk-cache');
app.setPath('sessionData', path.join(os.tmpdir(), 'arsidesk-desktop-session'));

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
