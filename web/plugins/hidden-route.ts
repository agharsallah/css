/** Serves the fun page (hidden.html: the avatar dancing) at /hidden in `vite dev` and `vite preview`, the way the
 * app's index.html is served at /. Nothing links to it. */

import type { Connect, Plugin } from "vite";

const rewrite: Connect.NextHandleFunction = (req, _res, next) => {
  const [path, query] = (req.url ?? "").split("?");
  if (path === "/hidden" || path === "/hidden/") req.url = `/hidden.html${query ? `?${query}` : ""}`;
  next();
};

export function hiddenRoutePlugin(): Plugin {
  return {
    name: "css-hidden-route",
    configureServer: (server) => { server.middlewares.use(rewrite); },
    configurePreviewServer: (server) => { server.middlewares.use(rewrite); },
  };
}
