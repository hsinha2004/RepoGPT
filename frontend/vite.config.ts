import path from "node:path";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  build: {
    // No data: URLs in the output: the Content-Security-Policy allows fonts only as files.
    assetsInlineLimit: 0,
    // ELK (graph layout) is ~1.4 MB on its own; it ships in a Web Worker loaded only by the
    // Graph page, so the warning threshold sits just above it.
    chunkSizeWarningLimit: 1500,
    rollupOptions: {
      output: {
        manualChunks: {
          vendor: ["react", "react-dom", "react-router"],
          query: ["@tanstack/react-query"],
          flow: ["@xyflow/react"],
          markdown: ["react-markdown", "remark-gfm", "rehype-sanitize"],
        },
      },
    },
  },
  server: {
    port: 5173,
    host: "127.0.0.1",
    // Docker bind mounts on Windows/macOS don't forward file-change events, so the dev
    // container opts into polling (VITE_USE_POLLING=true in docker-compose.dev.yml).
    watch: process.env.VITE_USE_POLLING === "true" ? { usePolling: true, interval: 300 } : undefined,
    proxy: {
      "/api": {
        // In the Docker dev stack the API is another container (VITE_API_PROXY_TARGET=http://api:8000).
        target: process.env.VITE_API_PROXY_TARGET ?? "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
});
