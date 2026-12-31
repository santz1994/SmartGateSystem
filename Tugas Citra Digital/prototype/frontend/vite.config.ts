import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import path from "node:path";

const FLASK_TARGET = process.env.VITE_API_TARGET || "http://127.0.0.1:5000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: "/app/",
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": {
        target: FLASK_TARGET,
        changeOrigin: true,
      },
      "/snapshots": {
        target: FLASK_TARGET,
        changeOrigin: true,
      },
      "/diagnostics": {
        target: FLASK_TARGET,
        changeOrigin: true,
      },
      "/training/plot": {
        target: FLASK_TARGET,
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: path.resolve(__dirname, "../app/static/spa"),
    emptyOutDir: true,
    sourcemap: false,
  },
});
