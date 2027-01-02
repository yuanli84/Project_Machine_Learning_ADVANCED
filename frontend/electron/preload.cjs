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
    // Ô nhập ngữ cảnh trên overlay: mở (từ nút hoặc phím tắt Ctrl+Alt+K) và báo đã xong để khoá lại overlay.
    contextOpen: () => ipcRenderer.invoke("overlay:contextOpen"),
    contextDone: () => ipcRenderer.invoke("overlay:contextDone"),
    onContext: (cb) => {
      const h = () => cb();
      ipcRenderer.on("overlay:context", h);
      return () => ipcRenderer.removeListener("overlay:context", h);
    },
  },
  // Khoanh vùng cần dịch trên màn hình: trả về [x0, y0, x1, y1] theo tỉ lệ 0..1, hoặc null nếu huỷ.
  region: {
    pick: (monitor) => ipcRenderer.invoke("region:pick", monitor || null),
  },
  // Loại cửa sổ app khỏi ảnh chụp màn hình trong lúc pipeline B đọc màn hình.
  capture: {
    exclude: (on) => ipcRenderer.invoke("capture:exclude", !!on),
  },
});
