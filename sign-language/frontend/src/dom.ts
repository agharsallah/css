/** Tiny DOM helpers (no framework). */

export function h<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  props: Partial<Record<string, string>> = {},
  ...children: (Node | string | null | undefined | false)[]
): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === undefined) continue;
    if (k === "class") el.className = v;
    else el.setAttribute(k, v);
  }
  for (const c of children) if (c) el.append(c);
  return el;
}

export const pct = (v: number) => `${Math.round(v * 100)} %`;

export function errorText(e: unknown): string {
  if (e instanceof Error) return e.message;
  return String(e);
}

/** replaceChildren that skips null/false (for optional parts). */
export function fill(el: Element, ...children: (Node | string | null | undefined | false)[]): void {
  el.replaceChildren(...children.filter((c): c is Node | string => Boolean(c)));
}
