import { app, BrowserWindow } from 'electron';
import os from 'node:os';
import path from 'node:path';
import { createMainWindow } from './window';

app.commandLine.appendSwitch('disable-gpu-shader-disk-cache');
app.setPath('sessionData', path.join(os.tmpdir(), 'arsidesk-desktop-session'));

app.whenReady().then(() => {
  createMainWindow();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createMainWindow();
    }
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit();
  }
});
