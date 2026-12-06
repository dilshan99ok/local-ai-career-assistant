import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "") as Record<string, string>;
  return {
  cacheDir: env.AIJA_VITE_CACHE_DIR ?? "node_modules/.vite",
  define: {},
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": loadEnv(mode, ".", "VITE_").VITE_API_TARGET ?? "http://127.0.0.1:8765",
    },
  },
  build: { outDir: env.AIJA_VITE_OUT_DIR ?? "dist" },
  test: {
    environment: "jsdom",
    setupFiles: "./src/test/setup.ts",
  },
};
});
