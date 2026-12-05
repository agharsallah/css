/** The user's settings, kept in localStorage: voice input mode, sound, the locale picked by hand, the avatar's
 * figure, and whether the avatar band is folded (phones). */

export type TalkMode = "ptt" | "review";

export interface Settings {
  /** review (default): tap, check the text, send. ptt: hold to talk, sent at once (unless something must be
   * confirmed: Speech-in asks, or the transcript has amounts or negations to read back). */
  talkMode: TalkMode;
  muted: boolean;
  /** a locale code from /v1/config, or null = automatic (the language of the question) */
  locale: string | null;
  /** the 3D avatar's character id ("f" | "m"), when both exist; null = the first one found */
  character: string | null;
  /** under 64em with the 3D avatar: the band is folded to the strip */
  bandFolded: boolean;
  /** who speaks the answers: the photoreal person (a talking loop under the voice; the 3D avatar between answers)
   * or the 3D avatar throughout (lip-synced). Named `view`: an earlier `display: "3d"` was saved without a choice. */
  view: Display;
}

export type Display = "3d" | "video";

const KEY = "css-voicebot.settings";
// Review is the default: on Swiss German the transcriber's word error rate is high, and confirming the transcript is
// the first safety layer. Push-to-talk stays one tap away in the voice panel.
const DEFAULTS: Settings = { talkMode: "review", muted: false, locale: null, character: null, bandFolded: false,
                            view: "video" };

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
    if (typeof raw.character === "string" || raw.character === null) out.character = raw.character;
    if (typeof raw.bandFolded === "boolean") out.bandFolded = raw.bandFolded;
    if (raw.view === "3d" || raw.view === "video") out.view = raw.view;
    return out;
  } catch {
    return {};
  }
}
