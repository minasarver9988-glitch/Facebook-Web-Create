const { app, BrowserWindow, ipcMain, screen, dialog } = require("electron");
const path = require("path");
const fs = require("fs");
const { spawn, exec, execSync } = require("child_process");

let mainWin = null;
let containerWin = null;
let pyProc = null;
let runToken = 0;
let cachedHwid = "";
let sessionStartTs = null;
let licenseOk = false;

function getPyExe(rootDir) {
  const venvPy = path.join(rootDir, ".venv", "Scripts", "python.exe");
  return fs.existsSync(venvPy) ? venvPy : "python";
}

function runLicenseHelper(pyCode, args = []) {
  return new Promise((resolve) => {
    const rootDir = path.join(__dirname, "..");
    const proc = spawn(getPyExe(rootDir), ["-c", pyCode, ...args], { cwd: rootDir, windowsHide: true });
    let out = "";
    proc.stdout.on("data", (d) => { out += d.toString(); });
    proc.on("close", () => {
      try {
        resolve(JSON.parse(out.trim()));
      } catch {
        resolve({ ok: false, msg: "License helper error" });
      }
    });
  });
}

async function fetchLicenseStatus() {
  const code = [
    "import json, license_core as lc",
    "hwid = lc.get_device_hwid()",
    "ok, msg, data = lc.check_online_device_license(hwid)",
    "print(json.dumps({'ok': ok, 'msg': msg, 'hwid': hwid, 'isMother': lc.is_mother_pc(), 'data': data}))",
  ].join("\n");
  const res = await runLicenseHelper(code);
  if (res && res.hwid) cachedHwid = res.hwid;
  licenseOk = Boolean(res && res.ok);
  return res;
}

function sendPresence(online, running) {
  if (!cachedHwid) return;
  const rootDir = path.join(__dirname, "..");
  const code = [
    "import sys, license_core as lc",
    "hwid = sys.argv[1]",
    "online = sys.argv[2] == '1'",
    "running = sys.argv[3] == '1'",
    "st = float(sys.argv[4]) if sys.argv[4] != '0' else None",
    "lc.update_client_presence(hwid, online=online, running=running, session_start=st)",
  ].join("\n");
  try {
    spawn(
      getPyExe(rootDir),
      ["-c", code, cachedHwid, online ? "1" : "0", running ? "1" : "0", sessionStartTs ? String(sessionStartTs) : "0"],
      { cwd: rootDir, windowsHide: true }
    );
  } catch {}
}

function killTree() {
  runToken++;
  if (pyProc) {
    const pid = pyProc.pid;
    try { pyProc.stdout.removeAllListeners(); } catch {}
    try { pyProc.stderr.removeAllListeners(); } catch {}
    try { pyProc.removeAllListeners(); } catch {}
    pyProc = null;
    if (pid) {
      try { execSync(`taskkill /F /T /PID ${pid}`, { windowsHide: true, stdio: "ignore" }); } catch {}
    }
  }
  try {
    exec(
      'powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { ($_.Name -eq \'chrome.exe\' -or $_.Name -eq \'chromedriver.exe\') -and $_.CommandLine -like \'*fb_create_*\' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"',
      { windowsHide: true }
    );
  } catch {}
}

function closeContainer() {
  if (containerWin && !containerWin.isDestroyed()) {
    try { containerWin.close(); } catch {}
  }
  containerWin = null;
}

function openContainer(threads) {
  closeContainer();
  const { width: sw, height: sh } = screen.getPrimaryDisplay().workAreaSize;
  const topH = Math.max(360, Math.floor(sh * 0.54));
  containerWin = new BrowserWindow({
    x: 0,
    y: 0,
    width: sw,
    height: topH,
    backgroundColor: "#05070E",
    title: "QBrain — Multi-Browser Container",
    alwaysOnTop: false,
  });
  containerWin.setMenuBarVisibility(false);
  const cols = Math.max(7, threads);
  const slotsHtml = Array.from({ length: threads }, (_, i) =>
    `<div style="border:1px solid #008080;border-radius:6px;background:#0B1120;display:flex;flex-direction:column;overflow:hidden;min-height:0;">
      <div style="padding:3px 8px;background:#0F172A;color:#F8FAFC;font:700 11px Segoe UI;display:flex;justify-content:space-between;">
        <span>Browser ${String(i + 1).padStart(2, "0")}</span><span style="color:#4ADE80;">live</span>
      </div>
      <div style="flex:1;min-height:0;background:#020206;display:flex;align-items:center;justify-content:center;">
        <img id="slot-img-${i}" style="width:100%;height:100%;object-fit:contain;display:block;" />
      </div>
    </div>`
  ).join("");
  const html = `<html><body style="margin:0;background:#05070E;color:#4FD1C5;font-family:Segoe UI;display:flex;flex-direction:column;height:100vh;">
    <div style="padding:6px 12px;background:#0B1120;font-size:12px;font-weight:700;">BROWSER CONTAINER • Active (${threads} Slots)</div>
    <div style="flex:1;display:grid;grid-template-columns:repeat(${cols},1fr);gap:6px;padding:6px;">${slotsHtml}</div>
  </body></html>`;
  containerWin.loadURL("data:text/html;charset=utf-8," + encodeURIComponent(html));
}

function createWindow() {
  const { width: sw, height: sh } = screen.getPrimaryDisplay().workAreaSize;
  const winW = Math.min(1180, Math.max(1020, sw - 40));
  const winH = Math.min(740, Math.max(640, sh - 40));
  const winX = Math.max(0, Math.floor((sw - winW) / 2));
  const winY = Math.max(0, Math.floor((sh - winH) / 2));
  mainWin = new BrowserWindow({
    x: winX,
    y: winY,
    width: winW,
    height: winH,
    minWidth: Math.min(1020, sw),
    minHeight: Math.min(640, sh),
    center: true,
    resizable: true,
    backgroundColor: "#020206",
    title: "QBrain Facebook Web Create — ULTRA FAST",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  mainWin.setMenuBarVisibility(false);
  mainWin.loadFile(path.join(__dirname, "index.html"));
}

function checkAutoUpdate(applyNow = false) {
  const rootDir = path.join(__dirname, "..");
  const venvPy = path.join(rootDir, ".venv", "Scripts", "python.exe");
  const pyExe = fs.existsSync(venvPy) ? venvPy : "python";
  const code = [
    "import updater, json, urllib.request",
    "has_upd, rv, files = updater.check_for_update()",
    `apply_now = ${applyNow ? "True" : "False"}`,
    "if not has_upd:",
    "    print('UP_TO_DATE:' + str(rv))",
    "elif not apply_now:",
    "    print('AVAILABLE:' + str(rv))",
    "else:",
    "    ok, _msg = updater.download_and_apply_update(files)",
    "    if ok:",
    "        try:",
    "            d = json.load(open('version.json', encoding='utf-8'))",
    "            open('.just_updated.json', 'w', encoding='utf-8').write(json.dumps({'version': d.get('version', rv), 'notes': d.get('notes', 'Latest features & fixes')}))",
    "        except Exception: pass",
    "    print('UPDATED' if ok else 'FAIL')",
  ].join("\n");
  const up = spawn(pyExe, ["-c", code], { cwd: rootDir });
  let out = "";
  let errOut = "";
  up.stdout.on("data", (d) => { out += d.toString(); });
  up.stderr.on("data", (d) => { errOut += d.toString(); });
  up.on("close", (exitCode) => {
    const txt = out.trim();
    if (txt.includes("UPDATED")) {
      app.relaunch();
      app.exit(0);
    } else if (txt.includes("FAIL") && mainWin && !mainWin.isDestroyed()) {
      mainWin.webContents.send("engine-event", { type: "log", level: "ERR", text: "[Update] Download failed. Check internet & retry." });
    } else if (txt.startsWith("AVAILABLE:") && mainWin && !mainWin.isDestroyed()) {
      mainWin.webContents.send("engine-event", { type: "update-available", version: txt.split(":")[1] || "" });
    } else if (txt.startsWith("UP_TO_DATE:") && applyNow && mainWin && !mainWin.isDestroyed()) {
      mainWin.webContents.send("engine-event", { type: "log", level: "INFO", text: "[Update] Already up to date." });
    } else if ((exitCode !== 0 || errOut.trim()) && mainWin && !mainWin.isDestroyed()) {
      mainWin.webContents.send("engine-event", { type: "log", level: "ERR", text: `[Update] Error: ${(errOut || "Unknown error").trim().slice(0, 140)}` });
    }
  });
}

app.whenReady().then(() => {
  createWindow();
  setInterval(() => {
    if (cachedHwid) sendPresence(true, Boolean(pyProc));
  }, 15000);
  setTimeout(() => {
    const flag = path.join(__dirname, "..", ".just_updated.json");
    if (fs.existsSync(flag)) {
      try {
        const info = JSON.parse(fs.readFileSync(flag, "utf8"));
        fs.unlinkSync(flag);
        if (mainWin && !mainWin.isDestroyed()) {
          mainWin.webContents.send("engine-event", { type: "whats-new", ...info });
        }
      } catch {}
    }
    checkAutoUpdate(false);
  }, 1500);
});
app.on("window-all-closed", () => {
  sendPresence(false, false);
  killTree();
  closeContainer();
  app.quit();
});

ipcMain.handle("load-saved-numbers", async () => {
  const numFile = path.join(__dirname, "..", "saved_numbers.txt");
  try {
    if (fs.existsSync(numFile)) {
      return fs.readFileSync(numFile, "utf8");
    }
  } catch {}
  return "";
});

ipcMain.handle("has-git", async () => {
  return fs.existsSync(path.join(__dirname, "..", ".git"));
});

ipcMain.on("save-numbers", (_ev, txt) => {
  try {
    fs.writeFileSync(path.join(__dirname, "..", "saved_numbers.txt"), txt || "", "utf8");
  } catch {}
});

ipcMain.handle("load-proxies", async () => {
  const pf = path.join(__dirname, "..", "proxies.txt");
  try {
    if (fs.existsSync(pf)) {
      return fs.readFileSync(pf, "utf8");
    }
  } catch {}
  return "";
});

ipcMain.on("save-proxies", (_ev, txt) => {
  try {
    fs.writeFileSync(path.join(__dirname, "..", "proxies.txt"), txt || "", "utf8");
  } catch {}
});

ipcMain.handle("test-proxy-ip", async (_ev, proxyStr) => {
  return new Promise((resolve) => {
    const rootDir = path.join(__dirname, "..");
    const venvPy = path.join(rootDir, ".venv", "Scripts", "python.exe");
    const pyExe = fs.existsSync(venvPy) ? venvPy : "python";
    const pyCode = [
      "import json, sys, time, urllib.parse, urllib.request",
      "from fb_create_engine import _parse_proxy_parts",
      "raw = (sys.argv[1] if len(sys.argv) > 1 else '').strip()",
      "t0 = time.time()",
      "try:",
      "    if raw:",
      "        host, port, user, pwd, scheme = _parse_proxy_parts(raw)",
      "        auth = f'{urllib.parse.quote(user)}:{urllib.parse.quote(pwd)}@' if user and pwd else ''",
      "        proxy_url = f'{scheme or \"http\"}://{auth}{host}:{port}'",
      "        opener = urllib.request.build_opener(urllib.request.ProxyHandler({'http': proxy_url, 'https': proxy_url}))",
      "    else:",
      "        opener = urllib.request.build_opener()",
      "    req = urllib.request.Request('http://ip-api.com/json/?fields=status,message,query,country,countryCode,city,isp', headers={'User-Agent': 'QBrain/1.0'})",
      "    with opener.open(req, timeout=12) as resp:",
      "        data = json.loads(resp.read().decode('utf-8', errors='ignore'))",
      "    ms = int((time.time() - t0) * 1000)",
      "    if data.get('status') == 'success':",
      "        print(json.dumps({'ok': True, 'ip': data.get('query',''), 'country': data.get('country',''), 'code': data.get('countryCode',''), 'city': data.get('city',''), 'ms': ms, 'direct': not bool(raw)}))",
      "    else:",
      "        print(json.dumps({'ok': False, 'error': data.get('message', 'Lookup failed'), 'ms': ms}))",
      "except Exception as exc:",
      "    ms = int((time.time() - t0) * 1000)",
      "    print(json.dumps({'ok': False, 'error': str(exc)[:140], 'ms': ms}))",
    ].join("\n");
    const proc = spawn(pyExe, ["-c", pyCode, String(proxyStr || "").trim()], { cwd: rootDir });
    let out = "";
    let err = "";
    proc.stdout.on("data", (d) => { out += d.toString(); });
    proc.stderr.on("data", (d) => { err += d.toString(); });
    proc.on("close", () => {
      try {
        resolve(JSON.parse(out.trim()));
      } catch {
        resolve({ ok: false, error: (err || out || "Test IP failed").trim().slice(0, 140), ms: 0 });
      }
    });
  });
});

ipcMain.handle("import-txt-file", async () => {
  try {
    const res = await dialog.showOpenDialog(mainWin, {
      title: "Select Phone Numbers (.txt)",
      filters: [{ name: "Text Files", extensions: ["txt"] }],
      properties: ["openFile"],
    });
    if (!res.canceled && res.filePaths && res.filePaths[0]) {
      return fs.readFileSync(res.filePaths[0], "utf8");
    }
  } catch {}
  return null;
});

ipcMain.on("start-automation", async (_ev, cfg) => {
  const lic = await fetchLicenseStatus();
  if (!lic || !lic.ok) {
    if (mainWin && !mainWin.isDestroyed()) {
      mainWin.webContents.send("engine-event", { type: "license-locked", ...lic });
    }
    return;
  }
  killTree();
  sessionStartTs = Date.now() / 1000;
  sendPresence(true, true);
  if (!cfg.headless) {
    openContainer(Math.max(1, Math.min(30, parseInt(cfg.threads || 3, 10))));
    if (containerWin && !containerWin.isDestroyed()) {
      cfg.container_hwnd = containerWin.getNativeWindowHandle().readUInt32LE(0);
    }
  }
  if (mainWin && !mainWin.isDestroyed()) {
    cfg.main_hwnd = mainWin.getNativeWindowHandle().readUInt32LE(0);
  }
  const rootDir = path.join(__dirname, "..");
  const exeRunner = path.join(rootDir, "bridge_runner.exe");
  const pyRunner = path.join(rootDir, "bridge_runner.py");
  const pycRunner = path.join(rootDir, "bridge_runner.pyc");
  const useExe = fs.existsSync(exeRunner);
  const runnerFile = fs.existsSync(pyRunner) ? pyRunner : pycRunner;

  const myToken = ++runToken;
  pyProc = useExe
    ? spawn(exeRunner, [], { cwd: rootDir, windowsHide: true })
    : spawn(getPyExe(rootDir), [runnerFile], { cwd: rootDir, windowsHide: true });
  pyProc.stdin.write(JSON.stringify(cfg) + "\n");
  pyProc.stdin.end();

  let buf = "";
  pyProc.stdout.on("data", (chunk) => {
    if (myToken !== runToken) return;
    buf += chunk.toString();
    const lines = buf.split("\n");
    buf = lines.pop();
    for (const line of lines) {
      if (!line.trim()) continue;
      try {
        const msg = JSON.parse(line);
        if (msg.type === "frame") {
          if (containerWin && !containerWin.isDestroyed()) {
            containerWin.webContents.executeJavaScript(
              `var el=document.getElementById('slot-img-${msg.slot}');if(el)el.src='data:image/png;base64,${msg.img}';`
            ).catch(() => {});
          }
        } else if (mainWin && !mainWin.isDestroyed()) {
          mainWin.webContents.send("engine-event", msg);
        }
      } catch {}
    }
  });
  pyProc.stderr.on("data", (chunk) => {
    if (myToken !== runToken) return;
    if (mainWin && !mainWin.isDestroyed()) {
      mainWin.webContents.send("engine-event", { type: "log", level: "ERR", text: chunk.toString().trim() });
    }
  });
  pyProc.on("close", () => {
    if (myToken !== runToken) return;
    pyProc = null;
    sessionStartTs = null;
    sendPresence(true, false);
    closeContainer();
    if (mainWin && !mainWin.isDestroyed()) {
      mainWin.webContents.send("engine-event", { type: "done" });
    }
  });
});

ipcMain.on("stop-automation", () => {
  killTree();
  sessionStartTs = null;
  sendPresence(true, false);
  closeContainer();
});

ipcMain.handle("get-license-status", async () => {
  const res = await fetchLicenseStatus();
  if (res && res.ok) sendPresence(true, Boolean(pyProc));
  return res;
});

ipcMain.handle("admin-list-licenses", async () => {
  const code = [
    "import json, license_core as lc",
    "if not lc.is_mother_pc():",
    "    print(json.dumps({'ok': False, 'items': {}}))",
    "else:",
    "    print(json.dumps({'ok': True, 'items': lc.list_all_licenses()}))",
  ].join("\n");
  return runLicenseHelper(code);
});

ipcMain.handle("admin-set-license", async (_ev, payload) => {
  const code = [
    "import json, sys, license_core as lc",
    "if not lc.is_mother_pc():",
    "    print(json.dumps({'ok': False, 'msg': 'Unauthorized'}))",
    "else:",
    "    p = json.loads(sys.argv[1])",
    "    days = None if p.get('days') in (None, '', 'unlimited') else float(p['days'])",
    "    ok, msg = lc.set_device_license(p.get('hwid',''), p.get('clientName','Client'), days, active=bool(p.get('active', True)))",
    "    print(json.dumps({'ok': ok, 'msg': msg}))",
  ].join("\n");
  return runLicenseHelper(code, [JSON.stringify(payload || {})]);
});

ipcMain.handle("admin-delete-license", async (_ev, hwid) => {
  const code = [
    "import json, sys, license_core as lc",
    "if not lc.is_mother_pc():",
    "    print(json.dumps({'ok': False, 'msg': 'Unauthorized'}))",
    "else:",
    "    ok, msg = lc.delete_device_license(sys.argv[1])",
    "    print(json.dumps({'ok': ok, 'msg': msg}))",
  ].join("\n");
  return runLicenseHelper(code, [String(hwid || "")]);
});

ipcMain.on("check-update-now", () => {
  checkAutoUpdate(true);
});

ipcMain.on("publish-update", () => {
  const rootDir = path.join(__dirname, "..");
  exec('git add -A && git commit -m "Update release" && git push origin main', { cwd: rootDir }, (err, stdout, stderr) => {
    const msg = err ? (stderr || err.message) : (stdout || "Published to GitHub!");
    if (mainWin && !mainWin.isDestroyed()) {
      mainWin.webContents.send("engine-event", { type: "log", level: err ? "ERR" : "INFO", text: `[Publish] ${msg.trim()}` });
    }
  });
});
