import { defineConfig, loadEnv, type ProxyOptions } from "vite";

// The browser talks only to the devdash backend, through /api (one origin; SSE included).
export default defineConfig(({ mode }) => {
  const env = { ...loadEnv(mode, process.cwd(), "DEVDASH_"), ...process.env };
  const api: ProxyOptions = {
    target: env.DEVDASH_API_TARGET || `http://127.0.0.1:${env.DEVDASH_PORT || 8070}`,
    changeOrigin: false,
  };
  const port = Number(env.DEVDASH_WEB_PORT || 5190);
  return {
    server: { port, strictPort: true, proxy: { "/api": api } },
    preview: { port, strictPort: true, proxy: { "/api": api } },
    build: { target: "es2022", sourcemap: false },
  };
});
