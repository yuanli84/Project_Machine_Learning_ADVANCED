// Tiến trình chính Electron: cửa sổ điều khiển, cửa sổ overlay phụ đề, và (nếu cần) chạy backend.
const { app, BrowserWindow, ipcMain, screen, globalShortcut } = require("electron");
const path = require("path");
const fs = require("fs");
const http = require("http");
const net = require("net");
const { spawn } = require("child_process");

// URL backend thật được chọn lúc khởi động (port 5050, hoặc port trống khác nếu 5050 đã bị chương trình khác chiếm)
// và đưa cho giao diện qua preload (window.electronAPI.backendUrl).
const DEFAULT_BACKEND = "http://127.0.0.1:5050";
let BACKEND = process.env.BACKEND_URL || DEFAULT_BACKEND;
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
// Chỉ coi là "backend đã chạy" khi đúng là backend của app trả lời /api/ping (không nhầm với chương trình khác dùng cùng port).
function isOurBackend(url) {
  return new Promise((resolve) => {
    const req = http.get(url + "/api/ping", (res) => {
      let body = "";
      res.on("data", (c) => { body += c; });
      res.on("end", () => { try { resolve(res.statusCode === 200 && JSON.parse(body).app === "translator-api"); } catch { resolve(false); } });
    });
    req.on("error", () => resolve(false));
    req.setTimeout(800, () => { req.destroy(); resolve(false); });
  });
}

function portFree(port) {
  return new Promise((resolve) => {
    const srv = net.createServer();
    srv.once("error", () => resolve(false));
    srv.listen(port, "127.0.0.1", () => srv.close(() => resolve(true)));
  });
}

function anyFreePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.once("error", reject);
    srv.listen(0, "127.0.0.1", () => { const { port } = srv.address(); srv.close(() => resolve(port)); });
  });
}

async function ensureBackend() {
  if (process.env.START_BACKEND === "0" || (await isOurBackend(BACKEND))) return;
  if (!process.env.BACKEND_URL) {
    // 5050 đang bị chương trình khác chiếm: chọn port trống khác thay vì để backend không khởi động được
    const port = (await portFree(5050)) ? 5050 : await anyFreePort();
    BACKEND = `http://127.0.0.1:${port}`;
    if (port !== 5050) console.warn("Port 5050 đang bận, dùng", BACKEND);
  }
  const args = ["--urls", BACKEND];
  // Bản đóng gói: backend nằm trong resources; khi dev: chạy từ mã nguồn bằng dotnet.
  const packaged = path.join(process.resourcesPath || "", "backend", process.platform === "win32" ? "TranslatorApi.exe" : "TranslatorApi");
  const devDir = path.resolve(__dirname, "../../backend/TranslatorApi");
  if (fs.existsSync(packaged)) {
    // Ba engine dùng chung thư mục model đi kèm (một bản Marian, một bản Whisper small.en). Không có mạng thì Whisper vẫn nạp
    // từ bản đi kèm; model Whisper khác (base.en, tiny.en) tự tải khi người dùng chọn. PYTHONNOUSERSITE: không để thư viện
    // Python cài sẵn trong thư mục người dùng của máy lẫn vào bản Python đi kèm.
    // TRANSLATOR_PARENT_PID: app bị tắt đột ngột thì backend tự thoát theo (không chạy ngầm, không giữ port).
    const env = { ...process.env, TRANSLATOR_MODELS_DIR: path.join(process.resourcesPath, "models"), PYTHONNOUSERSITE: "1",
                  TRANSLATOR_PARENT_PID: String(process.pid) };
    backendProc = spawn(packaged, args, { cwd: path.dirname(packaged), env, stdio: "ignore", windowsHide: true });
  } else if (fs.existsSync(devDir)) {
    backendProc = spawn("dotnet", ["run", "-c", "Release", "--no-launch-profile", "--", ...args], { cwd: devDir, stdio: "inherit", windowsHide: true,
                                  env: { ...process.env, TRANSLATOR_PARENT_PID: String(process.pid) } });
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

ipcMain.on("backend:url", (e) => { e.returnValue = BACKEND; });
ipcMain.handle("overlay:get", () => publicState());
ipcMain.handle("overlay:setVisible", (_e, v) => {
  overlayState.visible = v;
  if (overlay) (v ? overlay.showInactive() : overlay.hide());
  saveState(); broadcast();
});
ipcMain.handle("overlay:setLocked", (_e, v) => {
  overlayState.locked = v; applyLock(); saveState(); broadcast();
});

// ---------- nhập ngữ cảnh ngay trên overlay ----------
// Overlay bình thường cho chuột bấm xuyên qua và không nhận phím. Khi người dùng muốn gõ ngữ cảnh ("đang xem F1"),
// tạm cho overlay nhận chuột và bàn phím, gõ xong thì trả lại trạng thái khoá như cũ.
let ctxOpen = false;
function openContext() {
  if (!overlay || overlay.isDestroyed()) return;
  ctxOpen = true;
  if (!overlay.isVisible()) overlay.showInactive();
  overlay.setIgnoreMouseEvents(false);
  overlay.setFocusable(true);
  overlay.focus();
  overlay.webContents.send("overlay:context");
}
ipcMain.handle("overlay:contextOpen", () => openContext());
ipcMain.handle("overlay:contextDone", () => {
  if (!ctxOpen || !overlay || overlay.isDestroyed()) return;
  ctxOpen = false;
  applyLock();
  overlay.blur();            // trả focus về cửa sổ phía sau (video, trình duyệt...)
  if (!overlayState.visible) overlay.hide();
});

// ---------- chọn vùng màn hình cần dịch (pipeline B) ----------
// mon: màn hình theo engine (toạ độ điểm ảnh thật). Trả về [x0, y0, x1, y1] theo tỉ lệ 0..1, hoặc null nếu huỷ.
function displayFor(mon) {
  const all = screen.getAllDisplays();
  if (mon && typeof screen.dipToScreenRect === "function") {
    const hit = all.find((d) => {
      const r = screen.dipToScreenRect(null, d.bounds);
      return Math.abs(r.x - mon.left) < 8 && Math.abs(r.y - mon.top) < 8;
    });
    if (hit) return hit;
  }
  return screen.getPrimaryDisplay();
}

// ---------- không để pipeline B đọc lại chữ của chính app ----------
// Trong lúc đọc màn hình, cửa sổ app được loại khỏi ảnh chụp màn hình để app không đọc lại bản dịch và dòng trạng thái
// của chính nó. Chỉ áp dụng được cho cửa sổ app: Windows vẫn chụp cửa sổ trong suốt như phụ đề nổi dù đã bật
// setContentProtection (đã thử), nên phụ đề nổi cần đặt ngoài vùng đọc; engine còn bỏ dòng chữ tiếng Việt.
// Dừng đọc thì bật lại, để vẫn quay màn hình được.
let captureExcluded = false;
function applyCaptureExclusion() {
  if (panel && !panel.isDestroyed()) panel.setContentProtection(captureExcluded);
}
ipcMain.handle("capture:exclude", (_e, on) => { captureExcluded = !!on; applyCaptureExclusion(); });

let picking = null;
ipcMain.handle("region:pick", (_e, mon) => {
  if (picking) return picking;
  const d = displayFor(mon);
  const win = new BrowserWindow({
    ...d.bounds, frame: false, transparent: true, hasShadow: false, resizable: false, movable: false,
    alwaysOnTop: true, skipTaskbar: true, fullscreenable: false, backgroundColor: "#00000000",
    webPreferences: { preload: path.join(__dirname, "region-preload.cjs"), contextIsolation: true, nodeIntegration: false },
  });
  win.setAlwaysOnTop(true, "screen-saver");
  // Thu nhỏ cửa sổ điều khiển để người dùng thấy nội dung cần khoanh phía sau.
  const hidPanel = panel && !panel.isDestroyed() && panel.isVisible() && !panel.isMinimized();
  if (hidPanel) panel.minimize();
  picking = new Promise((resolve) => {
    let done = false;
    const finish = (r) => {
      if (done) return;
      done = true;
      ipcMain.removeListener("region:done", onDone);
      if (!win.isDestroyed()) win.close();
      if (hidPanel && panel && !panel.isDestroyed()) panel.restore();
      picking = null;
      resolve(r);
    };
    const onDone = (ev, r) => { if (ev.sender === win.webContents) finish(r); };
    ipcMain.on("region:done", onDone);
    win.on("closed", () => finish(null));
    win.on("blur", () => win.focus());
  });
  win.loadFile(path.join(__dirname, "region.html"));
  win.once("ready-to-show", () => win.focus());
  return picking;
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
  // Mở ô "Bạn đang xem gì?" trên overlay mà không cần chuyển sang cửa sổ app.
  globalShortcut.register("CommandOrControl+Alt+K", () => openContext());
});

app.on("will-quit", () => {
  globalShortcut.unregisterAll();
  if (backendProc) {
    // Windows: kill() chỉ tắt backend, ba engine Python con sẽ chạy ngầm mãi; tắt cả cây tiến trình.
    if (process.platform === "win32") spawn("taskkill", ["/pid", String(backendProc.pid), "/T", "/F"], { windowsHide: true });
    else backendProc.kill();
  }
});
app.on("window-all-closed", () => app.quit());
