const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("qbrainAPI", {
  startAutomation: (cfg) => ipcRenderer.send("start-automation", cfg),
  stopAutomation: () => ipcRenderer.send("stop-automation"),
  onEvent: (cb) => ipcRenderer.on("engine-event", (_ev, data) => cb(data)),
  loadSavedNumbers: () => ipcRenderer.invoke("load-saved-numbers"),
  hasGit: () => ipcRenderer.invoke("has-git"),
  saveNumbers: (txt) => ipcRenderer.send("save-numbers", txt),
  loadProxies: () => ipcRenderer.invoke("load-proxies"),
  saveProxies: (txt) => ipcRenderer.send("save-proxies", txt),
  testProxyIp: (proxyStr) => ipcRenderer.invoke("test-proxy-ip", proxyStr),
  importTxtFile: () => ipcRenderer.invoke("import-txt-file"),
  checkUpdateNow: () => ipcRenderer.send("check-update-now"),
  publishUpdate: () => ipcRenderer.send("publish-update"),
  getLicenseStatus: () => ipcRenderer.invoke("get-license-status"),
  adminListLicenses: () => ipcRenderer.invoke("admin-list-licenses"),
  adminSetLicense: (payload) => ipcRenderer.invoke("admin-set-license", payload),
  adminDeleteLicense: (hwid) => ipcRenderer.invoke("admin-delete-license", hwid),
});
