import { app, BrowserWindow, Menu, screen } from 'electron';
import path from 'node:path';
import { type ActiveTaskInfo, registerWindowIpc } from './ipc/window';

const MINI_WIDTH = 340;
const MINI_HEIGHT = 112;
const MINI_MAX_HEIGHT = 240;
const MINI_RESIZE_DURATION_MS = 120;
const MINI_MARGIN = 20;
const APP_ICON_PATH = app.isPackaged
  ? path.join(process.resourcesPath, 'arsidesk.ico')
  : path.join(__dirname, '../../../../assets/brand/arsidesk.ico');

let mainWindowRef: BrowserWindow | null = null;
let miniDeskWindowRef: BrowserWindow | null = null;
let screenBorderWindowRef: BrowserWindow | null = null;
let miniResizeTimer: NodeJS.Timeout | null = null;
let miniAnchorX = 0;
let miniAnchorBottomY = 0;
let isMiniResizingProgrammatically = false;
let activeTaskRef: ActiveTaskInfo | null = null;

function stopMiniResizeAnimation(): void {
  if (miniResizeTimer) {
    clearInterval(miniResizeTimer);
    miniResizeTimer = null;
  }
}

function createMiniDeskWindow(): BrowserWindow {
  if (miniDeskWindowRef && !miniDeskWindowRef.isDestroyed()) {
    miniDeskWindowRef.show();
    miniDeskWindowRef.focus();
    return miniDeskWindowRef;
  }

  const { workArea } = screen.getPrimaryDisplay();
  const x = workArea.x + MINI_MARGIN;
  const y = workArea.y + workArea.height - MINI_HEIGHT - MINI_MARGIN;
  miniAnchorX = x;
  miniAnchorBottomY = y + MINI_HEIGHT;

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
    if (miniWindow.isDestroyed() || isMiniResizingProgrammatically) return;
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
    miniAnchorX = clampedX;
    miniAnchorBottomY = clampedY + bounds.height;
  });

  miniWindow.on('closed', () => {
    stopMiniResizeAnimation();
    miniDeskWindowRef = null;
  });

  miniDeskWindowRef = miniWindow;
  return miniWindow;
}

function setScreenBorderActive(active: boolean): void {
  if (!active) {
    if (screenBorderWindowRef && !screenBorderWindowRef.isDestroyed()) {
      screenBorderWindowRef.hide();
    }
    return;
  }

  if (screenBorderWindowRef && !screenBorderWindowRef.isDestroyed()) {
    screenBorderWindowRef.showInactive();
    return;
  }

  const { bounds } = screen.getPrimaryDisplay();
  const overlay = new BrowserWindow({
    x: bounds.x,
    y: bounds.y,
    width: bounds.width,
    height: bounds.height,
    show: false,
    frame: false,
    transparent: true,
    backgroundColor: '#00000000',
    alwaysOnTop: true,
    skipTaskbar: true,
    focusable: false,
    hasShadow: false,
    resizable: false,
    movable: false,
    enableLargerThanScreen: true,
    webPreferences: {
      preload: path.join(__dirname, '../preload/index.js'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  overlay.setIgnoreMouseEvents(true, { forward: true });
  overlay.setAlwaysOnTop(true, 'screen-saver');

  overlay.once('ready-to-show', () => {
    if (!overlay.isDestroyed()) {
      overlay.showInactive();
    }
  });

  overlay.on('closed', () => {
    screenBorderWindowRef = null;
  });

  void overlay.loadFile(path.join(__dirname, '../renderer/index.html'), {
    hash: 'screen-border',
  });

  screenBorderWindowRef = overlay;
}

export function focusMainWindow(): void {
  if (!mainWindowRef || mainWindowRef.isDestroyed()) return;
  if (mainWindowRef.isMinimized()) {
    mainWindowRef.restore();
  }
  mainWindowRef.show();
  mainWindowRef.focus();
}

export function createMainWindow(): BrowserWindow {
  if (mainWindowRef && !mainWindowRef.isDestroyed()) {
    focusMainWindow();
    return mainWindowRef;
  }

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
    onSetActiveTask: (task: ActiveTaskInfo | null) => {
      activeTaskRef = task;
      if (mainWindowRef && !mainWindowRef.isDestroyed()) {
        mainWindowRef.webContents.send('window:active-task-changed', task);
      }
      if (miniDeskWindowRef && !miniDeskWindowRef.isDestroyed()) {
        miniDeskWindowRef.webContents.send('window:active-task-changed', task);
      }
    },
    getActiveTask: () => activeTaskRef,
    onSetScreenBorder: (active: boolean) => {
      setScreenBorderActive(active);
    },
    onResizeMiniDesk: (requestedHeight: number) => {
      if (!miniDeskWindowRef || miniDeskWindowRef.isDestroyed()) return;
      const targetHeight = Math.round(
        Math.max(MINI_HEIGHT, Math.min(MINI_MAX_HEIGHT, requestedHeight))
      );
      const startBounds = miniDeskWindowRef.getBounds();
      if (startBounds.height === targetHeight && !miniResizeTimer) return;

      stopMiniResizeAnimation();

      const startHeight = startBounds.height;
      const { workArea } = screen.getDisplayMatching(startBounds);
      const startTime = Date.now();

      miniResizeTimer = setInterval(() => {
        if (!miniDeskWindowRef || miniDeskWindowRef.isDestroyed()) {
          stopMiniResizeAnimation();
          return;
        }
        const elapsed = Date.now() - startTime;
        const progress = Math.min(1, elapsed / MINI_RESIZE_DURATION_MS);
        const eased = 1 - Math.pow(1 - progress, 3);
        const nextHeight = Math.round(
          startHeight + (targetHeight - startHeight) * eased
        );
        const nextY = Math.max(workArea.y, miniAnchorBottomY - nextHeight);

        isMiniResizingProgrammatically = true;
        try {
          miniDeskWindowRef.setBounds({
            x: miniAnchorX,
            y: nextY,
            width: MINI_WIDTH,
            height: nextHeight,
          });
        } finally {
          isMiniResizingProgrammatically = false;
        }

        if (progress >= 1) {
          stopMiniResizeAnimation();
        }
      }, 16);
    },
  });

  mainWindow.on('closed', () => {
    if (miniDeskWindowRef && !miniDeskWindowRef.isDestroyed()) {
      miniDeskWindowRef.close();
    }
    if (screenBorderWindowRef && !screenBorderWindowRef.isDestroyed()) {
      screenBorderWindowRef.close();
    }
    mainWindowRef = null;
  });

  void mainWindow.loadFile(
    path.join(__dirname, '../renderer/index.html')
  );

  return mainWindow;
}
