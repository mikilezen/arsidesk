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
let lastMiniResizeAt = 0;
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
    thickFrame: false,
    hasShadow: false,
    roundedCorners: false,
    resizable: false,
    maximizable: false,
    minimizable: false,
    fullscreenable: false,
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
    if (miniWindow.isDestroyed()) return;
    miniWindow.setAlwaysOnTop(true, 'floating');
    miniWindow.show();
    miniWindow.focus();
  });

  miniWindow.webContents.on('render-process-gone', (_event, details) => {
    console.error('Mini Desk renderer process gone:', details.reason, details.exitCode);
  });

  void miniWindow.loadFile(
    path.join(__dirname, '../renderer/index.html'),
    { hash: 'mini' }
  );

  miniWindow.on('moved', () => {
    if (
      miniWindow.isDestroyed() ||
      isMiniResizingProgrammatically ||
      Date.now() - lastMiniResizeAt < 250
    ) {
      return;
    }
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
      lastMiniResizeAt = Date.now();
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

function destroyScreenBorderWindow(): void {
  if (screenBorderWindowRef && !screenBorderWindowRef.isDestroyed()) {
    screenBorderWindowRef.destroy();
  }
  screenBorderWindowRef = null;
}

function setScreenBorderActive(_active: boolean): void {
  // Always keep the window border overlay disabled/removed.
  destroyScreenBorderWindow();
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
    thickFrame: false,
    hasShadow: false,
    roundedCorners: false,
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
    if (mainWindow.isDestroyed()) return;
    mainWindow.maximize();
    mainWindow.show();
  });

  mainWindow.webContents.on('render-process-gone', (_event, details) => {
    console.error('Main renderer process gone:', details.reason, details.exitCode);
  });

  mainWindow.on('minimize', () => {
    destroyScreenBorderWindow();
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
        lastMiniResizeAt = Date.now();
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
    stopMiniResizeAnimation();
    if (miniDeskWindowRef && !miniDeskWindowRef.isDestroyed()) {
      miniDeskWindowRef.destroy();
    }
    miniDeskWindowRef = null;
    destroyScreenBorderWindow();
    mainWindowRef = null;
  });

  void mainWindow.loadFile(
    path.join(__dirname, '../renderer/index.html')
  );

  return mainWindow;
}
