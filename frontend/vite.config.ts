import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// base "./" để file:// trong Electron tìm được tài nguyên sau khi build.
export default defineConfig({
  base: "./",
  plugins: [react()],
  server: { port: 5173, strictPort: true, host: "127.0.0.1" },
});
