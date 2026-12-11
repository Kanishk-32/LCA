const { app, BrowserWindow, Menu, dialog, shell } = require("electron");
const { spawn } = require("child_process");
const fs = require("fs");
const http = require("http");
const net = require("net");
const path = require("path");

const isDevMode = process.env.ECOLENS_DESKTOP_DEV === "1";

let mainWindow = null;
let backendProcess = null;
let backendPort = null;
let isQuitting = false;
const logBuffer = [];

function recordLog(chunk) {
  const text = String(chunk || "").trim();
  if (!text) return;
  for (const line of text.split(/\r?\n/)) {
    logBuffer.push(line);
    if (logBuffer.length > 120) logBuffer.shift();
  }
}

function getAppRoot() {
  return app.isPackaged ? path.join(process.resourcesPath, "app") : path.resolve(__dirname, "..");
}

function resolvePythonExecutable(appRoot) {
  if (process.env.ECOLENS_PYTHON && fs.existsSync(process.env.ECOLENS_PYTHON)) {
    return process.env.ECOLENS_PYTHON;
  }

  const candidates =
    process.platform === "win32"
      ? [
          path.join(__dirname, ".venv", "Scripts", "python.exe"),
          path.join(appRoot, ".venv", "Scripts", "python.exe"),
          path.join(appRoot, "venv", "Scripts", "python.exe"),
        ]
      : [
          path.join(__dirname, ".venv", "bin", "python3"),
          path.join(__dirname, ".venv", "bin", "python"),
          path.join(appRoot, ".venv", "bin", "python3"),
          path.join(appRoot, ".venv", "bin", "python"),
          path.join(appRoot, "venv", "bin", "python3"),
          path.join(appRoot, "venv", "bin", "python"),
        ];

  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) return candidate;
  }

  return process.platform === "win32" ? "python" : "python3";
}

function findFreePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.unref();
    server.on("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const address = server.address();
      const port = typeof address === "object" && address ? address.port : 8000;
      server.close(() => resolve(port));
    });
  });
}

function checkHealth(port) {
  return new Promise((resolve) => {
    const req = http.get(
      {
        hostname: "127.0.0.1",
        port,
        path: "/api/health",
        timeout: 1000,
      },
      (res) => {
        res.resume();
        resolve(res.statusCode === 200);
      }
    );
    req.on("error", () => resolve(false));
    req.on("timeout", () => {
      req.destroy();
      resolve(false);
    });
  });
}

async function waitForBackend(port, child, timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) {
      throw new Error(
        `EcoLens Python backend exited early with code ${child.exitCode}.\n\n${logBuffer.slice(-15).join("\n")}`
      );
    }
    if (await checkHealth(port)) {
      return;
    }
    await new Promise((r) => setTimeout(r, 150));
  }
  throw new Error(
    `Timed out waiting for EcoLens API on http://127.0.0.1:${port}/api/health.\n\n${logBuffer.slice(-15).join("\n")}`
  );
}

function copyMissingFiles(source, destination) {
  if (!fs.existsSync(source)) return;

  fs.mkdirSync(destination, { recursive: true });

  for (const entry of fs.readdirSync(source, { withFileTypes: true })) {
    const src = path.join(source, entry.name);
    const dest = path.join(destination, entry.name);

    if (fs.existsSync(dest)) continue;

    if (entry.isDirectory()) {
      copyMissingFiles(src, dest);
    } else if (entry.isFile()) {
      fs.copyFileSync(src, dest);
    }
  }
}

function syncChangedFiles(source, destination) {
  if (!fs.existsSync(source)) return;
  fs.mkdirSync(destination, { recursive: true });
  for (const entry of fs.readdirSync(source, { withFileTypes: true })) {
    const src = path.join(source, entry.name);
    const dest = path.join(destination, entry.name);
    if (entry.isDirectory()) {
      syncChangedFiles(src, dest);
    } else if (entry.isFile()) {
      const srcStat = fs.statSync(src);
      let shouldCopy = true;
      if (fs.existsSync(dest)) {
        const destStat = fs.statSync(dest);
        shouldCopy = srcStat.size !== destStat.size || srcStat.mtimeMs > destStat.mtimeMs + 1000;
      }
      if (shouldCopy) {
        fs.copyFileSync(src, dest);
      }
    }
  }
}

function prepareWritableDataDir(appRoot) {
  const localDatabasesDir = path.join(appRoot, "data", "databases");
  if (!app.isPackaged && fs.existsSync(localDatabasesDir)) {
    return path.join(appRoot, "data");
  }

  const dataDir = path.join(app.getPath("userData"), "data");

  fs.mkdirSync(dataDir, { recursive: true });

  for (const folder of ["starter", "templates", "agent"]) {
    copyMissingFiles(
      path.join(appRoot, "data", folder),
      path.join(dataDir, folder)
    );
  }
  syncChangedFiles(
    path.join(appRoot, "data", "packs"),
    path.join(dataDir, "packs")
  );

  fs.mkdirSync(path.join(dataDir, "databases"), { recursive: true });

  return dataDir;
}

async function startBackend() {
  const appRoot = getAppRoot();
  backendPort = await findFreePort();

  const dataDir = prepareWritableDataDir(appRoot);

  const env = {
    ...process.env,
    ECOLENS_DATA_DIR: dataDir,
    ECOLENS_PUBLIC_DIR: path.join(appRoot, "public"),
    PYTHONUNBUFFERED: "1",
  };

  let executable;
  let args;

  if (app.isPackaged) {
    executable = path.join(
      process.resourcesPath,
      "backend",
      "EcoLensBackend",
      process.platform === "win32" ? "EcoLensBackend.exe" : "EcoLensBackend"
    );

    if (!fs.existsSync(executable)) {
      throw new Error(`Packaged backend executable not found: ${executable}`);
    }

    args = ["--host", "127.0.0.1", "--port", String(backendPort)];
  } else {
    executable = resolvePythonExecutable(appRoot);

    const srcDir = path.join(appRoot, "src");
    const existingPyPath = process.env.PYTHONPATH
      ? [appRoot, srcDir, process.env.PYTHONPATH]
      : [appRoot, srcDir];

    env.PYTHONPATH = existingPyPath.join(path.delimiter);

    args = [
      "-m",
      "uvicorn",
      "api.index:app",
      "--host",
      "127.0.0.1",
      "--port",
      String(backendPort),
      "--log-level",
      "warning",
    ];
  }

  backendProcess = spawn(executable, args, {
    cwd: appRoot,
    env,
    windowsHide: true,
    stdio: ["ignore", "pipe", "pipe"],
  });

  backendProcess.stdout.on("data", recordLog);
  backendProcess.stderr.on("data", recordLog);

  backendProcess.on("error", (err) => {
    recordLog(`Failed to start backend (${executable}): ${err.message}`);
  });

  backendProcess.on("exit", (code) => {
    if (!isQuitting && code !== 0) {
      recordLog(`Backend terminated unexpectedly (exit code ${code})`);
    }
  });

  await waitForBackend(backendPort, backendProcess);
  return `http://127.0.0.1:${backendPort}`;
}

function stopBackend() {
  if (!backendProcess || backendProcess.exitCode !== null) {
    backendProcess = null;
    return;
  }
  const proc = backendProcess;
  backendProcess = null;

  if (process.platform === "win32") {
    spawn("taskkill", ["/pid", String(proc.pid), "/t", "/f"], { windowsHide: true });
  } else {
    proc.kill("SIGTERM");
    setTimeout(() => {
      try {
        if (proc.exitCode === null) proc.kill("SIGKILL");
      } catch {}
    }, 2500).unref();
  }
}

function buildAppMenu(baseUrl) {
  const isMac = process.platform === "darwin";
  const template = [
    ...(isMac
      ? [
          {
            label: app.name,
            submenu: [
              { role: "about" },
              { type: "separator" },
              { role: "hide" },
              { role: "hideOthers" },
              { role: "unhide" },
              { type: "separator" },
              { role: "quit" },
            ],
          },
        ]
      : []),
    {
      label: "File",
      submenu: [
        {
          label: "Landing Page",
          accelerator: "CmdOrCtrl+H",
          click: () => mainWindow?.loadURL(`${baseUrl}/index.html`),
        },
        {
          label: "Open Flow Editor",
          accelerator: "CmdOrCtrl+E",
          click: () => mainWindow?.loadURL(`${baseUrl}/app.html`),
        },
        {
          label: "New Cradle-to-Gate Project",
          accelerator: "CmdOrCtrl+N",
          click: () => mainWindow?.loadURL(`${baseUrl}/app.html?blueprint=cradle_to_gate`),
        },
        { type: "separator" },
        isMac ? { role: "close" } : { role: "quit" },
      ],
    },
    { role: "editMenu" },
    {
      label: "View",
      submenu: [
        { role: "reload" },
        { role: "forceReload" },
        ...(isDevMode ? [{ role: "toggleDevTools" }] : []),
        { type: "separator" },
        { role: "resetZoom" },
        { role: "zoomIn" },
        { role: "zoomOut" },
        { type: "separator" },
        { role: "togglefullscreen" },
      ],
    },
    {
      label: "Help",
      submenu: [
        {
          label: "ECO Lens Web Deployment",
          click: () => shell.openExternal("https://lca-gilt.vercel.app/"),
        },
      ],
    },
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

function createWindow(baseUrl) {
  const iconPath = path.join(__dirname, "assets", "icon.png");
  const hasIcon = fs.existsSync(iconPath);
  if (process.platform === "darwin" && app.dock && hasIcon && !app.isPackaged) {
    app.dock.setIcon(iconPath);
  }
  mainWindow = new BrowserWindow({
    width: 1420,
    height: 920,
    minWidth: 1024,
    minHeight: 680,
    backgroundColor: "#080B09",
    title: "EcoLens",
    ...(hasIcon ? { icon: iconPath } : {}),
    show: false,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  mainWindow.once("ready-to-show", () => {
    if (process.env.ECOLENS_DESKTOP_SMOKE !== "1") {
      mainWindow.show();
    }
    if (isDevMode) {
      mainWindow.webContents.openDevTools({ mode: "detach" });
    }
  });

  if (process.env.ECOLENS_DESKTOP_SMOKE === "1") {
    mainWindow.webContents.once("did-finish-load", async () => {
      try {
        const title = await mainWindow.webContents.executeJavaScript("document.title");
        const isDesktop = await mainWindow.webContents.executeJavaScript(
          "Boolean(window.ecolensDesktop && window.ecolensDesktop.isDesktop)"
        );
        console.log(JSON.stringify({ ok: true, baseUrl, title, isDesktop }));
        app.quit();
      } catch (err) {
        console.error(err);
        app.exit(1);
      }
    });
  }

  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith(baseUrl)) {
      return { action: "allow" };
    }
    shell.openExternal(url);
    return { action: "deny" };
  });

  mainWindow.webContents.on("will-navigate", (event, targetUrl) => {
    if (!targetUrl.startsWith(baseUrl)) {
      event.preventDefault();
      shell.openExternal(targetUrl);
    }
  });

  mainWindow.on("closed", () => {
    mainWindow = null;
  });

  mainWindow.loadURL(`${baseUrl}/index.html`);
}

const gotSingleInstanceLock = app.requestSingleInstanceLock();
if (!gotSingleInstanceLock) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (!mainWindow) return;
    if (mainWindow.isMinimized()) mainWindow.restore();
    mainWindow.focus();
  });

  app.whenReady().then(async () => {
    try {
      const baseUrl = await startBackend();
      buildAppMenu(baseUrl);
      createWindow(baseUrl);

      app.on("activate", () => {
        if (BrowserWindow.getAllWindows().length === 0) {
          createWindow(baseUrl);
        }
      });
    } catch (err) {
      dialog.showErrorBox(
        "EcoLens Desktop Startup Error",
        `${err.message}\n\nVerify Python dependencies are installed in .venv (` +
          "`python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`" +
          `).`
      );
      stopBackend();
      app.quit();
    }
  });

  app.on("before-quit", () => {
    isQuitting = true;
    stopBackend();
  });

  app.on("window-all-closed", () => {
    if (process.platform !== "darwin") {
      app.quit();
    }
  });
}
