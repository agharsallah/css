/** Serves the avatar's git-ignored model files (`avatar/web/avatars/*.glb`, `avatar/web/animations/*.fbx`) at
 * `/avatars/` and `/animations/` in `vite dev` and `vite preview`. A missing file is a plain 404 (never the
 * app's index.html), so the app can tell that there is no model and show the voice orb instead.
 * They are not copied into dist/: they are large and their licences differ; serve them next to the app. */

import { createReadStream, statSync } from "node:fs";
import type { IncomingMessage, ServerResponse } from "node:http";
import { extname, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

import type { Connect, Plugin } from "vite";

const TYPES: Record<string, string> = { ".glb": "model/gltf-binary", ".fbx": "application/octet-stream" };

function serveDir(prefix: string, dir: string): Connect.NextHandleFunction {
  return (req: IncomingMessage, res: ServerResponse, next: Connect.NextFunction) => {
    const url = req.url?.split("?")[0] ?? "";
    if (!url.startsWith(prefix)) return next();
    const file = resolve(dir, decodeURIComponent(url.slice(prefix.length)));
    const type = TYPES[extname(file)];
    let size = -1;
    try {
      if (file.startsWith(dir + sep) && type) size = statSync(file).isFile() ? statSync(file).size : -1;
    } catch {
      size = -1;
    }
    if (size < 0 || !type) {
      res.statusCode = 404;
      res.end();
      return;
    }
    res.setHeader("Content-Type", type);
    res.setHeader("Content-Length", String(size));
    if (req.method === "HEAD") {
      res.end();
      return;
    }
    createReadStream(file).pipe(res);
  };
}

export function avatarFilesPlugin(root = fileURLToPath(new URL("../../avatar/web/", import.meta.url))): Plugin {
  const handlers = [serveDir("/avatars/", resolve(root, "avatars")), serveDir("/animations/", resolve(root, "animations"))];
  const install = (middlewares: Connect.Server) => handlers.forEach((h) => middlewares.use(h));
  return {
    name: "css-avatar-files",
    configureServer: (server) => install(server.middlewares),
    configurePreviewServer: (server) => install(server.middlewares),
  };
}
