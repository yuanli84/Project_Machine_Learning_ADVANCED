// Tiến trình chính Electron: cửa sổ điều khiển, cửa sổ overlay phụ đề, và (nếu cần) chạy backend.
const { app, BrowserWindow, ipcMain, screen, globalShortcut } = require("electron");
const path = require("path");
const fs = require("fs");
const http = require("http");
const { spawn } = require("child_process");

const BACKEND = process.env.BACKEND_URL || "http://127.0.0.1:5050";
const DEV_URL = process.env.VITE_DEV_URL || "";       // có khi chạy `npm run dev`
const STATE_FILE = () => path.join(app.getPath("userData"), "overlay.json");

let panel = null;
let overlay = null;
let backendProc = null;
let overlayState = { visible: true, locked: false, bounds: null };

// ---------- trạng thái overlay được nhớ giữa các lần mở ----------
function loadState() {
  try { overlayState = { ...overlayState, ...JSON.parse(fs.readFileSync(STATE_FILE(), "utf8")) }; } catch { /* lần đầu */ }
}
let saveTimer = null;
function saveState() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    try { fs.writeFileSync(STATE_FILE(), JSON.stringify(overlayState)); } catch { /* bỏ qua */ }
  }, 300);
}
function publicState() { return { visible: overlayState.visible, locked: overlayState.locked }; }
function broadcast() {
  for (const w of [panel, overlay]) if (w && !w.isDestroyed()) w.webContents.send("overlay:state", publicState());
}

// ---------- backend ----------
function backendUp() {
  return new Promise((resolve) => {
    const req = http.get(BACKEND + "/api/health", (res) => { res.resume(); resolve(res.statusCode === 200); });
    req.on("error", () => resolve(false));
    req.setTimeout(800, () => { req.destroy(); resolve(false); });
  });
}

async function ensureBackend() {
  if (process.env.START_BACKEND === "0" || (await backendUp())) return;
  // Bản đóng gói: backend nằm trong resources; khi dev: chạy từ mã nguồn bằng dotnet.
  const packaged = path.join(process.resourcesPath || "", "backend", process.platform === "win32" ? "TranslatorApi.exe" : "TranslatorApi");
  const devDir = path.resolve(__dirname, "../../backend/TranslatorApi");
  if (fs.existsSync(packaged)) {
    backendProc = spawn(packaged, [], { cwd: path.dirname(packaged), stdio: "ignore", windowsHide: true });
  } else if (fs.existsSync(devDir)) {
    backendProc = spawn("dotnet", ["run", "-c", "Release", "--no-launch-profile"], { cwd: devDir, stdio: "inherit", windowsHide: true });
  } else {
    console.warn("Không tìm thấy backend để tự chạy. Hãy chạy backend thủ công.");
    return;
  }
  backendProc.on("exit", () => { backendProc = null; });
}

// ---------- cửa sổ ----------
function load(win, hash) {
  if (DEV_URL) win.loadURL(`${DEV_URL}/#/${hash}`);
  else win.loadFile(path.join(__dirname, "../dist/index.html"), { hash: `/${hash}` });
}

function createPanel() {
  panel = new BrowserWindow({
    width: 1280, height: 800, minWidth: 900, minHeight: 600,
    title: "Dịch Anh–Việt",
    backgroundColor: "#EDF0F3",
    webPreferences: { preload: path.join(__dirname, "preload.cjs"), contextIsolation: true, nodeIntegration: false },
  });
  panel.setMenuBarVisibility(false);
  load(panel, "panel");
  panel.on("closed", () => { panel = null; app.quit(); });
}

function defaultBounds() {
  const { workArea } = screen.getPrimaryDisplay();
  const width = Math.min(960, Math.round(workArea.width * 0.7));
  const height = 170;
  return { width, height, x: workArea.x + Math.round((workArea.width - width) / 2), y: workArea.y + workArea.height - height - 70 };
}

function createOverlay() {
  const b = overlayState.bounds || defaultBounds();
  overlay = new BrowserWindow({
    ...b,
    minWidth: 260, minHeight: 90,   // kéo nhỏ quá thì mất chữ, coi như "biến mất"; chặn ở đây
    frame: false, transparent: true, hasShadow: false, resizable: true,
    alwaysOnTop: true, skipTaskbar: true, fullscreenable: false,
    backgroundColor: "#00000000",
    webPreferences: { preload: path.join(__dirname, "preload.cjs"), contextIsolation: true, nodeIntegration: false },
  });
  overlay.setAlwaysOnTop(true, "screen-saver");      // nổi trên cả video toàn màn hình
  overlay.setVisibleOnAllWorkspaces(true, { visibleOnFullScreen: true });
  applyLock();
  load(overlay, "overlay");
  const remember = () => { overlayState.bounds = overlay.getBounds(); saveState(); };
  overlay.on("moved", remember);
  overlay.on("resized", remember);
  overlay.on("closed", () => { overlay = null; });
  if (!overlayState.visible) overlay.hide();
}

function applyLock() {
  if (!overlay) return;
  // Khoá = chuột xuyên qua overlay, người dùng vẫn bấm được video phía sau.
  overlay.setIgnoreMouseEvents(overlayState.locked, { forward: true });
}

ipcMain.handle("overlay:get", () => publicState());
ipcMain.handle("overlay:setVisible", (_e, v) => {
  overlayState.visible = v;
  if (overlay) (v ? overlay.showInactive() : overlay.hide());
  saveState(); broadcast();
});
ipcMain.handle("overlay:setLocked", (_e, v) => {
  overlayState.locked = v; applyLock(); saveState(); broadcast();
});

app.whenReady().then(async () => {
  loadState();
  await ensureBackend();
  createPanel();
  createOverlay();
  // Khi overlay đang khoá thì không bấm được, phím tắt này mở khoá lại.
  globalShortcut.register("CommandOrControl+Alt+L", () => {
    overlayState.locked = !overlayState.locked; applyLock(); saveState(); broadcast();
  });
});

app.on("will-quit", () => {
  globalShortcut.unregisterAll();
  if (backendProc) backendProc.kill();
});
app.on("window-all-closed", () => app.quit());
