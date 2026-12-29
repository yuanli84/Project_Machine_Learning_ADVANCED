const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("electronAPI", {
  // URL backend main.cjs đã chọn (port 5050 hoặc port trống khác)
  backendUrl: ipcRenderer.sendSync("backend:url"),
  overlay: {
    get: () => ipcRenderer.invoke("overlay:get"),
    setVisible: (v) => ipcRenderer.invoke("overlay:setVisible", !!v),
    setLocked: (v) => ipcRenderer.invoke("overlay:setLocked", !!v),
    onChange: (cb) => {
      const h = (_e, s) => cb(s);
      ipcRenderer.on("overlay:state", h);
      return () => ipcRenderer.removeListener("overlay:state", h);
    },
  },
});
