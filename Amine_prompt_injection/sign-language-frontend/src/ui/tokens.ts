/** Design tokens for canvas drawing: a canvas cannot use CSS custom properties, so their computed values are read
 * from :root (ui-design-token/css) once and cached. The fallback is used only if the token sheet is missing. */

const cache = new Map<string, string>();

export function token(name: `--css-${string}`, fallback: string): string {
  let v = cache.get(name);
  if (v === undefined) {
    v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    if (!v) return fallback; // not loaded yet: try again next time
    cache.set(name, v);
  }
  return v;
}

/** "#rrggbb" + alpha -> "rgba(...)" (tokens are hex). */
export function withAlpha(hex: string, a: number): string {
  const m = /^#([0-9a-f]{6})$/i.exec(hex);
  if (!m) return hex;
  const n = parseInt(m[1], 16);
  return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`;
}
