// Checks untrusted JSON (from the LLM, via the Brain) against the Visual contract before anything is drawn.
// The same rules as ../../schema/visual.schema.json. A visual with any error is not drawn: the answer stands alone.

import type { Visual } from "./types.ts";

export type Result = { ok: true; visual: Visual } | { ok: false; errors: string[] };

type Obj = Record<string, unknown>;

class Checker {
  errors: string[] = [];

  fail(path: string, msg: string): void {
    this.errors.push(`${path}: ${msg}`);
  }

  obj(v: unknown, path: string, required: string[], allowed: string[]): v is Obj {
    if (typeof v !== "object" || v === null || Array.isArray(v)) {
      this.fail(path, "must be an object");
      return false;
    }
    for (const k of required) if (!(k in v)) this.fail(path, `missing "${k}"`);
    for (const k of Object.keys(v)) if (!allowed.includes(k)) this.fail(`${path}.${k}`, "unknown field");
    return true;
  }

  text(v: unknown, path: string, max: number, optional = false): void {
    if (v === undefined && optional) return;
    if (typeof v !== "string" || v.trim() === "") this.fail(path, "must be a non-empty string");
    else if (v.length > max) this.fail(path, `longer than ${max} characters`);
  }

  oneOf(v: unknown, path: string, options: readonly unknown[]): void {
    if (!options.includes(v)) this.fail(path, `must be one of ${options.map((o) => JSON.stringify(o)).join(", ")}`);
  }

  array(v: unknown, path: string, min: number, max: number): v is unknown[] {
    if (!Array.isArray(v)) {
      this.fail(path, "must be an array");
      return false;
    }
    if (v.length < min || v.length > max) this.fail(path, `needs ${min} to ${max} items, has ${v.length}`);
    return true;
  }

  num(v: unknown, path: string, min = -Infinity): void {
    if (typeof v !== "number" || !Number.isFinite(v)) this.fail(path, "must be a number");
    else if (v < min) this.fail(path, `must be at least ${min}`);
  }
}

const SHORT = 60;
const TEXT = 160;
const UNITS = ["CHF", "%", "none"] as const;

function checkChart(c: Checker, v: unknown, path: string): void {
  const type = (v as Obj | null)?.["type"];
  if (type === "donut") {
    if (!c.obj(v, path, ["type", "unit", "segments"], ["type", "unit", "segments", "center_label"])) return;
    c.oneOf(v["unit"], `${path}.unit`, UNITS);
    c.text(v["center_label"], `${path}.center_label`, SHORT, true);
    if (c.array(v["segments"], `${path}.segments`, 2, 5)) {
      v["segments"].forEach((s, i) => {
        const p = `${path}.segments[${i}]`;
        if (!c.obj(s, p, ["label", "value"], ["label", "value"])) return;
        c.text(s["label"], `${p}.label`, SHORT);
        c.num(s["value"], `${p}.value`, 0);
      });
    }
    return;
  }
  if (type !== "bar" && type !== "line") {
    c.fail(`${path}.type`, 'must be "bar", "line" or "donut"');
    return;
  }
  const allowed = ["type", "unit", "x_label", "y_label", "categories", "series", "highlight", "references"];
  if (!c.obj(v, path, ["type", "unit", "categories", "series"], type === "bar" ? [...allowed, "stacked"] : allowed)) return;
  c.oneOf(v["unit"], `${path}.unit`, UNITS);
  c.text(v["x_label"], `${path}.x_label`, SHORT, true);
  c.text(v["y_label"], `${path}.y_label`, SHORT, true);
  if (v["stacked"] !== undefined && typeof v["stacked"] !== "boolean") c.fail(`${path}.stacked`, "must be true or false");
  let n = 0;
  if (c.array(v["categories"], `${path}.categories`, type === "line" ? 2 : 1, 12)) {
    n = v["categories"].length;
    v["categories"].forEach((x, i) => c.text(x, `${path}.categories[${i}]`, SHORT));
    if (v["highlight"] !== undefined && !v["categories"].includes(v["highlight"])) {
      c.fail(`${path}.highlight`, "must be one of the categories");
    }
  }
  if (c.array(v["series"], `${path}.series`, 1, 4)) {
    v["series"].forEach((s, i) => {
      const p = `${path}.series[${i}]`;
      if (!c.obj(s, p, ["name", "values"], ["name", "values"])) return;
      c.text(s["name"], `${p}.name`, SHORT);
      if (c.array(s["values"], `${p}.values`, 1, 12)) {
        if (n && s["values"].length !== n) c.fail(`${p}.values`, `needs one value per category (${n})`);
        s["values"].forEach((x, j) => c.num(x, `${p}.values[${j}]`));
      }
    });
  }
  if (v["references"] !== undefined && c.array(v["references"], `${path}.references`, 0, 2)) {
    v["references"].forEach((r, i) => {
      const p = `${path}.references[${i}]`;
      if (!c.obj(r, p, ["value", "label"], ["value", "label"])) return;
      c.num(r["value"], `${p}.value`);
      c.text(r["label"], `${p}.label`, SHORT);
    });
  }
}

function checkSlide(c: Checker, v: unknown, path: string): void {
  const layout = (v as Obj | null)?.["layout"];
  const fields: Record<string, { required: string[]; optional: string[] }> = {
    title: { required: [], optional: ["subheading"] },
    bullets: { required: ["bullets"], optional: [] },
    steps: { required: ["steps"], optional: [] },
    stat: { required: ["value", "caption"], optional: [] },
    compare: { required: ["left", "right"], optional: [] },
    chart: { required: ["chart"], optional: ["caption"] },
  };
  const f = typeof layout === "string" ? fields[layout] : undefined;
  if (!f) {
    c.fail(`${path}.layout`, `must be one of ${Object.keys(fields).join(", ")}`);
    return;
  }
  const required = ["layout", "heading", ...f.required];
  if (!c.obj(v, path, required, [...required, ...f.optional, "say"])) return;
  c.text(v["heading"], `${path}.heading`, SHORT);
  c.text(v["say"], `${path}.say`, 400, true);
  c.text(v["subheading"], `${path}.subheading`, TEXT, true);
  c.text(v["caption"], `${path}.caption`, TEXT, layout !== "stat");
  if (layout === "stat") c.text(v["value"], `${path}.value`, 20);
  if (layout === "bullets" && c.array(v["bullets"], `${path}.bullets`, 1, 5)) {
    v["bullets"].forEach((b, i) => c.text(b, `${path}.bullets[${i}]`, TEXT));
  }
  if (layout === "steps" && c.array(v["steps"], `${path}.steps`, 2, 4)) {
    v["steps"].forEach((s, i) => {
      const p = `${path}.steps[${i}]`;
      if (!c.obj(s, p, ["title", "text"], ["title", "text"])) return;
      c.text(s["title"], `${p}.title`, SHORT);
      c.text(s["text"], `${p}.text`, TEXT);
    });
  }
  if (layout === "compare") {
    for (const side of ["left", "right"]) {
      const col = v[side];
      const p = `${path}.${side}`;
      if (!c.obj(col, p, ["title", "points"], ["title", "points"])) continue;
      c.text(col["title"], `${p}.title`, SHORT);
      if (c.array(col["points"], `${p}.points`, 1, 4)) {
        col["points"].forEach((x, i) => c.text(x, `${p}.points[${i}]`, TEXT));
      }
    }
  }
  if (layout === "chart") checkChart(c, v["chart"], `${path}.chart`);
}

/** Validates parsed JSON. Returns the typed visual, or every problem found (path: message). */
export function validateVisual(input: unknown): Result {
  const c = new Checker();
  const kind = (input as Obj | null)?.["kind"];
  const common = ["kind", "version", "locale", "title", "alt", "sources"];
  const required = ["kind", "version", "locale", "title", "alt"];
  if (kind === "chart") {
    if (c.obj(input, "$", [...required, "chart"], [...common, "subtitle", "chart", "takeaway"])) {
      c.text(input["subtitle"], "$.subtitle", TEXT, true);
      c.text(input["takeaway"], "$.takeaway", TEXT, true);
      checkChart(c, input["chart"], "$.chart");
    }
  } else if (kind === "slides") {
    if (c.obj(input, "$", [...required, "slides"], [...common, "slides"])) {
      if (c.array(input["slides"], "$.slides", 1, 6)) {
        input["slides"].forEach((s, i) => checkSlide(c, s, `$.slides[${i}]`));
      }
    }
  } else {
    c.fail("$.kind", 'must be "chart" or "slides"');
  }
  if (typeof input === "object" && input !== null && !Array.isArray(input)) {
    const v = input as Obj;
    if (v["version"] !== 1) c.fail("$.version", "must be 1");
    c.text(v["locale"], "$.locale", 20);
    c.text(v["title"], "$.title", SHORT);
    c.text(v["alt"], "$.alt", 400);
    if (v["sources"] !== undefined && c.array(v["sources"], "$.sources", 0, 3)) {
      v["sources"].forEach((s, i) => {
        const p = `$.sources[${i}]`;
        if (!c.obj(s, p, ["title", "url"], ["title", "url"])) return;
        c.text(s["title"], `${p}.title`, SHORT);
        if (typeof s["url"] !== "string" || !/^https:\/\/[^\s]+$/.test(s["url"]) || s["url"].length > 300) {
          c.fail(`${p}.url`, "must be an https:// link");
        }
      });
    }
  }
  return c.errors.length ? { ok: false, errors: c.errors } : { ok: true, visual: input as Visual };
}
