import { BrowserWindow, Menu, screen } from 'electron';
import path from 'node:path';
import { registerWindowIpc } from './ipc/window';

const MINI_WIDTH = 440;
const MINI_HEIGHT = 172;
const MINI_MARGIN = 20;
const APP_ICON_PATH = path.join(__dirname, '../../../../assets/brand/arsidesk.ico');

let mainWindowRef: BrowserWindow | null = null;
let miniDeskWindowRef: BrowserWindow | null = null;

function createMiniDeskWindow(): BrowserWindow {
  if (miniDeskWindowRef && !miniDeskWindowRef.isDestroyed()) {
    miniDeskWindowRef.show();
    miniDeskWindowRef.focus();
    return miniDeskWindowRef;
  }

  const { workArea } = screen.getPrimaryDisplay();
  const x = workArea.x + MINI_MARGIN;
  const y = workArea.y + workArea.height - MINI_HEIGHT - MINI_MARGIN;

  const miniWindow = new BrowserWindow({
    width: MINI_WIDTH,
    height: MINI_HEIGHT,
    x,
    y,
    show: false,
    frame: false,
    resizable: false,
    alwaysOnTop: true,
    autoHideMenuBar: true,
    icon: APP_ICON_PATH,
    backgroundColor: '#121213',
    webPreferences: {
      preload: path.join(__dirname, '../preload/index.js'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  miniWindow.once('ready-to-show', () => {
    miniWindow.show();
  });

  void miniWindow.loadFile(
    path.join(__dirname, '../renderer/index.html'),
    { hash: 'mini' }
  );

  miniWindow.on('moved', () => {
    if (miniWindow.isDestroyed()) return;
    const bounds = miniWindow.getBounds();
    const { workArea } = screen.getDisplayMatching(bounds);
    const clampedX = Math.min(
      Math.max(bounds.x, workArea.x),
      workArea.x + workArea.width - bounds.width
    );
    const clampedY = Math.min(
      Math.max(bounds.y, workArea.y),
      workArea.y + workArea.height - bounds.height
    );
    if (clampedX !== bounds.x || clampedY !== bounds.y) {
      miniWindow.setPosition(clampedX, clampedY);
    }
  });

  miniWindow.on('closed', () => {
    miniDeskWindowRef = null;
  });

  miniDeskWindowRef = miniWindow;
  return miniWindow;
}

export function createMainWindow(): BrowserWindow {
  Menu.setApplicationMenu(null);

  const mainWindow = new BrowserWindow({
    width: 1320,
    height: 900,
    minWidth: 960,
    minHeight: 640,
    show: false,
    frame: false,
    autoHideMenuBar: true,
    icon: APP_ICON_PATH,
    backgroundColor: '#09090a',
    webPreferences: {
      preload: path.join(__dirname, '../preload/index.js'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  mainWindowRef = mainWindow;
  mainWindow.once('ready-to-show', () => {
    mainWindow.maximize();
    mainWindow.show();
  });

  registerWindowIpc(mainWindow, {
    onEnterMiniDesk: () => {
      if (!mainWindow.isDestroyed()) {
        mainWindow.minimize();
      }
      createMiniDeskWindow();
    },
    onRestoreMain: () => {
      if (miniDeskWindowRef && !miniDeskWindowRef.isDestroyed()) {
        miniDeskWindowRef.close();
      }
      if (mainWindowRef && !mainWindowRef.isDestroyed()) {
        if (mainWindowRef.isMinimized()) {
          mainWindowRef.restore();
        }
        mainWindowRef.show();
        mainWindowRef.focus();
      }
    },
    onMiniSend: (text: string) => {
      if (mainWindowRef && !mainWindowRef.isDestroyed()) {
        mainWindowRef.webContents.send('window:main-task-submitted', text);
      }
    },
  });

  mainWindow.on('closed', () => {
    if (miniDeskWindowRef && !miniDeskWindowRef.isDestroyed()) {
      miniDeskWindowRef.close();
    }
    mainWindowRef = null;
  });

  void mainWindow.loadFile(
    path.join(__dirname, '../renderer/index.html')
  );

  return mainWindow;
}
