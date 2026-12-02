import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

export default defineConfig(({ mode }) => ({
  define: {},
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": loadEnv(mode, ".", "VITE_").VITE_API_TARGET ?? "http://127.0.0.1:8765",
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: "./src/test/setup.ts",
  },
}));
