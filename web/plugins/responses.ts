/** `virtual:responses`: the localized failure messages of config/responses.yaml, read at build time.
 *
 * The UI needs them exactly when the chain is down (the orchestrator unreachable, Speech-in or tts-api failing),
 * so they are built in instead of fetched. One source of truth: the texts live only in config/responses.yaml
 * (CLAUDE.md: shared values live in config/). Only the keys the UI shows itself are taken; every other message
 * comes already localized in the TurnResult. CSS_RESPONSES_FILE (a scenario overlay) is applied as in css_config.
 */

import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import type { Plugin } from "vite";
import { parse } from "yaml";

const ID = "virtual:responses";
const RESOLVED = "\0" + ID;
/** The failure codes the orchestrator returns without a text (voice errors, a turn that did not finish). */
export const UI_KEYS = ["service_unavailable", "speech_in_unavailable", "not_understood", "tts_unavailable"] as const;

interface Entry {
  [language: string]: { display: string; speech: string; next_step?: { type: string; label: string } } | unknown;
}
interface Catalogue {
  languages: string[];
  default_language: string;
  placeholders?: Record<string, string>;
  responses: Record<string, Entry>;
}

function load(path: string): Catalogue {
  return parse(readFileSync(path, "utf-8")) as Catalogue;
}

const isObject = (v: unknown): v is Record<string, unknown> => Boolean(v) && typeof v === "object" && !Array.isArray(v);

/** Overlay dicts into base dicts, key by key; anything else replaces the base value (css_config's `_merge`).
 * As there, an overlay may only change placeholders and responses here (languages stay fixed). */
function merge(base: unknown, overlay: unknown): unknown {
  if (isObject(base) && isObject(overlay)) {
    return { ...base, ...Object.fromEntries(Object.entries(overlay).map(([k, v]) => [k, merge(base[k], v)])) };
  }
  return overlay;
}

function withOverlay(base: Catalogue, overlay: Partial<Catalogue> | null): Catalogue {
  if (!overlay) return base;
  return { ...base, placeholders: merge(base.placeholders ?? {}, overlay.placeholders ?? {}) as Record<string, string>,
           responses: merge(base.responses, overlay.responses ?? {}) as Record<string, Entry> };
}

export function responsesPlugin(file = fileURLToPath(new URL("../../config/responses.yaml", import.meta.url))): Plugin {
  return {
    name: "css-responses",
    resolveId: (id) => (id === ID ? RESOLVED : null),
    load(id) {
      if (id !== RESOLVED) return null;
      this.addWatchFile(file);
      const overlayFile = process.env.CSS_RESPONSES_FILE;
      if (overlayFile) this.addWatchFile(overlayFile);
      const catalogue = withOverlay(load(file), overlayFile ? load(overlayFile) : null);
      const messages: Record<string, Record<string, unknown>> = {};
      for (const key of UI_KEYS) {
        const entry = catalogue.responses[key];
        if (!entry) throw new Error(`config/responses.yaml has no entry "${key}"`);
        messages[key] = Object.fromEntries(catalogue.languages.map((lang) => {
          const text = entry[lang] as { display: string; next_step?: { type: string; label: string } } | undefined;
          if (!text?.display) throw new Error(`config/responses.yaml: "${key}" has no ${lang} text`);
          return [lang, { display: text.display, next_step: text.next_step ?? { type: "none", label: "" } }];
        }));
      }
      return [
        `export const languages = ${JSON.stringify(catalogue.languages)};`,
        `export const defaultLanguage = ${JSON.stringify(catalogue.default_language)};`,
        `export const placeholders = ${JSON.stringify(catalogue.placeholders ?? {})};`,
        `export const messages = ${JSON.stringify(messages)};`,
      ].join("\n");
    },
  };
}
