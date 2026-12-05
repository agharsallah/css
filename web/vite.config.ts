import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { defineConfig, loadEnv, type ProxyOptions } from "vite";

import { mockTranscribePlugin } from "./dev/mock-transcribe.ts";
import { avatarFilesPlugin } from "./plugins/avatar-files.ts";
import { hiddenRoutePlugin } from "./plugins/hidden-route.ts";
import { responsesPlugin } from "./plugins/responses.ts";

// The sign panel runs sign-language/frontend's code: its MediaPipe wasm must match the installed JS package.
const mediapipe = JSON.parse(readFileSync(new URL(
  "../sign-language/frontend/node_modules/@mediapipe/tasks-vision/package.json", import.meta.url), "utf-8"),
) as { version: string };

export default defineConfig(({ mode }) => {
  const env = { ...loadEnv(mode, process.cwd(), ""), ...process.env };
  // The browser talks only to the orchestrator, through /api (one origin: no CORS, mic and camera on localhost).
  const api: ProxyOptions = {
    target: env.WEB_API_PROXY_TARGET || "http://127.0.0.1:8060",
    rewrite: (path) => path.replace(/^\/api/, ""),
  };
  const port = Number(env.WEB_PORT || 5180);
  return {
    define: { __MEDIAPIPE_VERSION__: JSON.stringify(mediapipe.version) },
    resolve: {
      // avatar/web/*.js use the import map names of the avatar demo page
      alias: [
        { find: /^talkinghead$/, replacement: "@met4citizen/talkinghead/modules/talkinghead.mjs" },
        { find: /^talkinghead\/(.*)$/, replacement: "@met4citizen/talkinghead/modules/$1" },
      ],
    },
    plugins: [
      responsesPlugin(),
      avatarFilesPlugin(),
      hiddenRoutePlugin(),
      ...(env.WEB_MOCK_TRANSCRIBE === "1" ? [mockTranscribePlugin()] : []),
    ],
    server: { port, strictPort: true, proxy: { "/api": api } },
    preview: { port, strictPort: true, proxy: { "/api": api } },
    build: {
      target: "es2022",
      // three pages: the app, the audit view of its turns (the app's "Details" link), and /hidden (the avatar dances)
      rollupOptions: {
        input: {
          main: fileURLToPath(new URL("./index.html", import.meta.url)),
          trace: fileURLToPath(new URL("./trace.html", import.meta.url)),
          hidden: fileURLToPath(new URL("./hidden.html", import.meta.url)),
        },
      },
      // three.js (avatar) and MediaPipe (sign panel) are separate lazy chunks: they are big on purpose
      chunkSizeWarningLimit: 1200,
    },
  };
});
