import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { defineConfig, loadEnv, searchForWorkspaceRoot } from "vite";

// MediaPipe's wasm must match the installed JS package exactly, so the version is read from node_modules.
const mediapipe = JSON.parse(
  readFileSync(new URL("./node_modules/@mediapipe/tasks-vision/package.json", import.meta.url), "utf-8"),
) as { version: string };

// CSS Insurance Switzerland design tokens (repo folder ui-design-token/), used in place, never copied.
// Imported by package name, so the same imports keep working once a pnpm workspace links the package:
//   "@css-voicebot/ui-design-token/css"          -> ui-design-token/css/index.css (tokens + MuseoSans @font-face)
//   "@css-voicebot/ui-design-token/assets/..."   -> ui-design-token/assets/...
const tokens = fileURLToPath(new URL("../../ui-design-token", import.meta.url));

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const api = env.SIGN_API_PROXY_TARGET || "http://127.0.0.1:8050";
  const answers = env.ANSWER_ENGINE_PROXY_TARGET || "http://127.0.0.1:8040";
  return {
    define: { __MEDIAPIPE_VERSION__: JSON.stringify(mediapipe.version) },
    resolve: {
      alias: [
        { find: /^@css-voicebot\/ui-design-token\/css$/, replacement: `${tokens}/css/index.css` },
        { find: /^@css-voicebot\/ui-design-token\/(.*)$/, replacement: `${tokens}/$1` },
      ],
    },
    server: {
      port: 5173,
      // the token sheets and MuseoSans fonts live outside this folder: let the dev server serve them
      fs: { allow: [searchForWorkspaceRoot(process.cwd()), tokens] },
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
