import { app, BrowserWindow } from 'electron';
import path from 'node:path';

function createWindow(): void {
    const mainWindow = new BrowserWindow({
        width: 1100,
        height: 750,
        webPreferences: {
            contextIsolation: true,
            nodeIntegration: false
        }
    });

    void mainWindow.loadFile(
        path.join(__dirname, '../../src/renderer/index.html')
    );
}

app.whenReady().then(() => {
    createWindow();

    app.on('activate', () => {
        if (BrowserWindow.getAllWindows().length === 0) {
            createWindow();
        }
    });
});

app.on('window-all-closed', () => {
    if (process.platform !== 'darwin') {
        app.quit();
    }
});