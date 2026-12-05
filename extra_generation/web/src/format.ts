// Numbers as a Swiss reader expects them: CHF 1'200, 10 %, in the visual's locale.
import type { Unit } from "./types.ts";

const cache = new Map<string, Intl.NumberFormat>();

function numberFormat(locale: string): Intl.NumberFormat {
  let f = cache.get(locale);
  if (!f) {
    try {
      // gsw-BE and friends: Intl knows "gsw"; anything it does not know falls back to the default locale.
      f = new Intl.NumberFormat([locale, "de-CH"], { maximumFractionDigits: 2 });
    } catch {
      f = new Intl.NumberFormat("de-CH", { maximumFractionDigits: 2 });
    }
    cache.set(locale, f);
  }
  return f;
}

export function formatValue(value: number, unit: Unit, locale: string): string {
  const n = numberFormat(locale).format(value);
  if (unit === "CHF") return `CHF ${n}`;
  if (unit === "%") return `${n} %`;
  return n;
}

/** Short axis label: CHF is in the axis title, so ticks carry the number only. */
export function formatTick(value: number, locale: string): string {
  return numberFormat(locale).format(value);
}

/** A round axis maximum and step: 0, 250, 500, ... */
export function niceScale(max: number, ticks = 4): { max: number; step: number } {
  if (max <= 0) return { max: 1, step: 1 };
  const raw = max / ticks;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? 10 * mag;
  return { max: Math.ceil(max / step) * step, step };
}
