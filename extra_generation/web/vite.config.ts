import { defineConfig } from "vite";

// The playground of the Visual renderer. Port 5185 (web/ is 5180, devdash 5190, sign 5173).
// /api goes to extra_generation's service (`extra-generation serve`, :8045) for "Mit Apertus erzeugen".
const port = Number(process.env["EXTRA_GEN_PORT"] || 5185);
const api = process.env["EXTRA_GEN_API_TARGET"] || "http://127.0.0.1:8045";

export default defineConfig({
  server: {
    port,
    strictPort: true,
    proxy: { "/api": { target: api, changeOrigin: true, rewrite: (path) => path.replace(/^\/api/, "") } },
  },
  preview: { port, strictPort: true },
  build: { target: "es2022" },
});
