import { readFileSync } from "node:fs";
import { defineConfig, loadEnv } from "vite";

// MediaPipe's wasm must match the installed JS package exactly, so the version is read from node_modules.
const mediapipe = JSON.parse(
  readFileSync(new URL("./node_modules/@mediapipe/tasks-vision/package.json", import.meta.url), "utf-8"),
) as { version: string };

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const api = env.SIGN_API_PROXY_TARGET || "http://127.0.0.1:8050";
  const answers = env.ANSWER_ENGINE_PROXY_TARGET || "http://127.0.0.1:8040";
  return {
    define: { __MEDIAPIPE_VERSION__: JSON.stringify(mediapipe.version) },
    server: {
      port: 5173,
      // the dev server forwards API calls, so the browser sees one origin (no CORS, camera works on localhost)
      proxy: {
        "/v1": api,
        "/health": api,
        // answer-engine (the voicebot's Brain), for the demo: /answer-engine/v1/answer -> :8040/v1/answer
        "/answer-engine": { target: answers, rewrite: (path) => path.replace(/^\/answer-engine/, "") },
      },
    },
  };
});
