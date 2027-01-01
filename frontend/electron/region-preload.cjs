const { contextBridge, ipcRenderer } = require("electron");

// Cửa sổ chọn vùng chỉ cần một việc: báo vùng đã chọn, hoặc null khi huỷ.
contextBridge.exposeInMainWorld("regionPicker", {
  done: (r) => ipcRenderer.send("region:done", Array.isArray(r) ? r.map(Number) : null),
});
