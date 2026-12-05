/** Line icons (24 px grid, 1.75 stroke), built as SVG elements from path data. */

import { s } from "../lib/dom.ts";

const PATHS: Record<string, string[]> = {
  overview: ["M3 12h4l3-8 4 16 3-8h4"],
  traces: ["M4 6h16", "M7 12h13", "M10 18h10", "M4 6v12"],
  sessions: ["M4 5h16v10H8l-4 4z", "M8 9h8", "M8 12h5"],
  evals: ["M9 11l3 3 8-8", "M20 12v7a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1h11"],
  errors: ["M12 3l9 16H3z", "M12 10v4", "M12 17h.01"],
  logs: ["M5 4h14v16H5z", "M8 8h8", "M8 12h8", "M8 16h5"],
  stats: ["M4 20V10", "M10 20V4", "M16 20v-7", "M22 20H2"],
  config: ["M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z", "M19 12a7 7 0 0 0-.1-1.2l2-1.6-2-3.4-2.4 1a7 7 0 0 0-2-1.2L14 3h-4l-.5 2.6a7 7 0 0 0-2 1.2l-2.4-1-2 3.4 2 1.6a7 7 0 0 0 0 2.4l-2 1.6 2 3.4 2.4-1a7 7 0 0 0 2 1.2L10 21h4l.5-2.6a7 7 0 0 0 2-1.2l2.4 1 2-3.4-2-1.6c.07-.4.1-.8.1-1.2z"],
  plan: ["M9 6h11", "M9 12h11", "M9 18h11", "M4 6l1 1 2-2", "M4 12l1 1 2-2", "M4 18h2"],
  search: ["M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14z", "M21 21l-5-5"],
  sun: ["M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10z", "M12 1v2", "M12 21v2", "M4.2 4.2l1.4 1.4", "M18.4 18.4l1.4 1.4", "M1 12h2", "M21 12h2", "M4.2 19.8l1.4-1.4", "M18.4 5.6l1.4-1.4"],
  moon: ["M21 13A9 9 0 1 1 11 3a7 7 0 0 0 10 10z"],
  close: ["M6 6l12 12", "M18 6L6 18"],
  chevronDown: ["M6 9l6 6 6-6"],
  chevronLeft: ["M15 6l-6 6 6 6"],
  chevronRight: ["M9 6l6 6-6 6"],
  plus: ["M12 5v14", "M5 12h14"],
  copy: ["M9 9h11v11H9z", "M5 15H4V4h11v1"],
  pause: ["M8 5v14", "M16 5v14"],
  play: ["M7 5l12 7-12 7z"],
  compare: ["M8 4v16", "M16 4v16", "M4 8h4", "M16 16h4"],
  external: ["M14 4h6v6", "M20 4l-9 9", "M18 14v6H4V6h6"],
  menu: ["M4 6h16", "M4 12h16", "M4 18h16"],
  arrowUp: ["M12 19V5", "M5 12l7-7 7 7"],
  arrowDown: ["M12 5v14", "M19 12l-7 7-7-7"],
  filter: ["M4 5h16l-6 8v6l-4-2v-4z"],
  bolt: ["M13 2L4 14h7l-1 8 9-12h-7z"],
};

export function icon(name: keyof typeof PATHS | string, size = 16): SVGSVGElement {
  const svg = s("svg", { viewBox: "0 0 24 24", width: size, height: size, fill: "none", stroke: "currentColor", "stroke-width": 1.75, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true" });
  for (const d of PATHS[name] ?? []) svg.appendChild(s("path", { d }));
  return svg;
}
