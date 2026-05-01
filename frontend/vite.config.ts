import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      "/api": "http://localhost:8000",
      "/ws": {
        target: "ws://localhost:8000",
        ws: true,
        configure: (proxy) => {
          proxy.on("error", () => {});
        },
      },
      "/rainviewer-tiles": {
        target: "https://tilecache.rainviewer.com",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/rainviewer-tiles/, ""),
      },
    },
  },
});
