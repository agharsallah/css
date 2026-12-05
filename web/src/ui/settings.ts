/** The user's settings, kept in localStorage: voice input mode, sound, and the locale picked by hand. */

export type TalkMode = "ptt" | "review";

export interface Settings {
  /** ptt: hold to talk, sent at once (unless Speech-in asks to confirm). review: tap, check the text, send. */
  talkMode: TalkMode;
  muted: boolean;
  /** a locale code from /v1/config, or null = automatic (the detected dialect, else the default) */
  locale: string | null;
}

const KEY = "css-voicebot.settings";
const DEFAULTS: Settings = { talkMode: "ptt", muted: false, locale: null };

export class SettingsStore {
  private value: Settings;
  private listeners = new Set<(s: Settings) => void>();

  constructor(private readonly storage: Storage | null = safeStorage()) {
    this.value = { ...DEFAULTS, ...read(storage) };
  }

  get(): Settings {
    return this.value;
  }

  set(patch: Partial<Settings>): void {
    this.value = { ...this.value, ...patch };
    try {
      this.storage?.setItem(KEY, JSON.stringify(this.value));
    } catch {
      /* private mode, quota: the setting holds for this page */
    }
    for (const fn of this.listeners) fn(this.value);
  }

  subscribe(fn: (s: Settings) => void): () => void {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }
}

function safeStorage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

function read(storage: Storage | null): Partial<Settings> {
  try {
    const raw = JSON.parse(storage?.getItem(KEY) ?? "{}") as Partial<Settings>;
    const out: Partial<Settings> = {};
    if (raw.talkMode === "ptt" || raw.talkMode === "review") out.talkMode = raw.talkMode;
    if (typeof raw.muted === "boolean") out.muted = raw.muted;
    if (typeof raw.locale === "string" || raw.locale === null) out.locale = raw.locale;
    return out;
  } catch {
    return {};
  }
}
