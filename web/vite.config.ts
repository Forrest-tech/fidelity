/// <reference types="vitest" />
import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

// The --experimental-webstorage flag exists from Node 22.4.
function nodeHasWebStorageFlag(): boolean {
  const [major, minor] = process.versions.node.split(".").map(Number);
  return major > 22 || (major === 22 && minor >= 4);
}

// Dev server on 5173, API proxied to the backend on 8000 (same origin for cookies).
export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: {
      "/api": { target: process.env.FIDELITY_API || "http://127.0.0.1:8000", changeOrigin: true },
    },
  },
  build: { outDir: "dist", sourcemap: false },
  test: {
    environment: "./src/test/jsdom-env.ts", // jsdom, made to work with Node 24+ fetch (see the file)
    globals: true,
    // Node 25+ has its own global localStorage (empty without --localstorage-file) that hides jsdom's.
    poolOptions: { forks: { execArgv: nodeHasWebStorageFlag() ? ["--no-experimental-webstorage"] : [] } },
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"], // e2e/ belongs to Playwright
    css: false,
    testTimeout: 30_000, // jsdom page tests are slow on small machines; avoids false failures
  },
});
