/** Hash router: `#/traces/<id>?verdict=PASS&range=1h`. Every view and filter state lives in the URL. */

export interface Route {
  path: string; // "/traces/abc"
  name: string; // "trace"
  params: Record<string, string>;
  query: URLSearchParams;
}

export interface ViewHandle {
  destroy?: () => void;
  /** Called instead of a remount when only the query changed. */
  update?: (route: Route) => void;
}

export type ViewModule = { mount: (root: HTMLElement, route: Route) => ViewHandle | void };

interface RouteDef {
  name: string;
  pattern: RegExp;
  keys: string[];
  load: () => Promise<ViewModule>;
}

const defs: RouteDef[] = [];

export function route(pattern: string, name: string, load: () => Promise<ViewModule>): void {
  const keys: string[] = [];
  const re = new RegExp("^" + pattern.replace(/:(\w+)/g, (_, k: string) => {
    keys.push(k);
    return "([^/]+)";
  }) + "/?$");
  defs.push({ name, pattern: re, keys, load });
}

export function current(): Route {
  const raw = location.hash.replace(/^#/, "") || "/";
  const [path = "/", qs = ""] = raw.split("?");
  for (const d of defs) {
    const m = d.pattern.exec(path);
    if (m) {
      const params: Record<string, string> = {};
      d.keys.forEach((k, i) => (params[k] = decodeURIComponent(m[i + 1] ?? "")));
      return { path, name: d.name, params, query: new URLSearchParams(qs) };
    }
  }
  return { path, name: "notfound", params: {}, query: new URLSearchParams(qs) };
}

export function href(path: string, query?: Record<string, string | null | undefined> | URLSearchParams): string {
  const qs = query instanceof URLSearchParams ? query : new URLSearchParams();
  if (query && !(query instanceof URLSearchParams)) for (const [k, v] of Object.entries(query)) if (v) qs.set(k, v);
  const range = new URLSearchParams(location.hash.split("?")[1] ?? "").get("range");
  if (range && !qs.has("range")) qs.set("range", range);
  const s = qs.toString();
  return `#${path}${s ? `?${s}` : ""}`;
}

export function navigate(path: string, query?: Record<string, string | null | undefined> | URLSearchParams): void {
  location.hash = href(path, query);
}

/** Change some query parameters of the current route (null removes one). Replaces the history entry. */
export function setQuery(patch: Record<string, string | null | undefined>, push = false): void {
  const r = current();
  const q = new URLSearchParams(r.query);
  for (const [k, v] of Object.entries(patch)) {
    if (v === null || v === undefined || v === "") q.delete(k);
    else q.set(k, v);
  }
  const s = q.toString();
  const url = `#${r.path}${s ? `?${s}` : ""}`;
  if (push) location.hash = url;
  else {
    history.replaceState(null, "", url);
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  }
}

let active: { name: string; path: string; handle: ViewHandle | void } | null = null;
let seq = 0;

export function start(outlet: HTMLElement, onRoute: (r: Route) => void): void {
  const render = async () => {
    const r = current();
    onRoute(r);
    if (active && active.name === r.name && active.path === r.path && active.handle && active.handle.update) {
      active.handle.update(r);
      return;
    }
    const mine = ++seq;
    const def = defs.find((d) => d.name === r.name) ?? defs.find((d) => d.name === "overview");
    if (!def) return;
    const mod = await def.load();
    if (mine !== seq) return; // a newer navigation won
    active?.handle?.destroy?.();
    outlet.replaceChildren();
    outlet.classList.remove("flush");
    outlet.scrollTop = 0;
    const handle = mod.mount(outlet, r);
    active = { name: r.name, path: r.path, handle };
  };
  window.addEventListener("hashchange", () => void render());
  void render();
}
