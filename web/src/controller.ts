/** The glue: user actions -> state machine -> orchestrator calls -> sheets, Hören, avatar and audio.
 *
 * One AbortController per piece of work in flight. Barge-in (a new recording, Send, a new conversation) aborts it:
 * the fetch stops (the orchestrator cancels its downstream calls), the audio stops, the avatar stops.
 * The voice of an answer (its first playing, or a replay from any sheet) is one more piece of work: one voice at a
 * time. A replay runs outside the state machine (it has no idle -> speaking transition): the machine stays idle and
 * the sheet's listen control, Hören's Stopp and its state line follow the voice instead.
 *
 * The dialect: Speech-in reads the region of a spoken question (or the caller picked one). The dialect widget shows
 * it in review and on the spoken turn's sheet; a correction becomes the session's dialect (settings.locale: kept in
 * localStorage and sent as the picker hint, so no later detection overrides it) and, on a sheet, offers the answer
 * again in that dialect (/v1/respeak, then /v1/speech). */

import { newId, type OrchestratorClient } from "./api/client";
import { ApiFailure, isAbort, type FailureCode } from "./api/errors";
import { failureMessage } from "./api/messages";
import type {
  ConfigInfo, DialectHint, DialectSource, HeardDialect, InputMode, LocaleInfo, TranscribeHints, TurnResult,
} from "./api/types";
import type { AvatarView } from "./avatar/types";
import type { SignConfirmedDetail, SignPanel } from "./sign/panel";
import type { Machine } from "./state/machine";
import type { Sheet } from "./ui/answer-card";
import type { Conversation } from "./ui/conversation";
import { AUTO, DialectChip, dialectName, type DialectView } from "./ui/dialect-chip";
import { spokenLines, type Hoeren } from "./ui/hoeren";
import type { T } from "./ui/i18n";
import type { InputBar } from "./ui/input-bar";
import type { SettingsStore } from "./ui/settings";
import { tone, unlockAudio } from "./voice/audio";
import { MicError, type MicRecorder, type Recording } from "./voice/recorder";
import { speechTextOf, type Speaker } from "./voice/speaker";

/** Speech-in's own floor: shorter recordings are not understood (and a short tap is not meant as speech). */
export const MIN_RECORDING_MS = 300;
/** Speech-in's ceiling: at 60 s the recording stops and is sent. */
export const MAX_RECORDING_MS = 60_000;

const SOURCES = new Set<string>(["picker", "user", "classifier", "text", "language", "none"]);

/** What a voice turn carries from its transcript to /v1/turn: the same trace, the detected (or corrected) dialect,
 * and what the dialect widget shows. `heard` keeps Speech-in's own answer, for "Automatisch erkennen". */
interface VoiceContext {
  trace_id: string;
  locale: string;
  dialect: DialectHint;
  /** null: a language without dialects (no widget) */
  view: DialectView | null;
  heard: { locale: string; dialect: DialectHint; view: DialectView | null };
}

interface AskOptions {
  voice?: VoiceContext;
  /** a locale that came with the input (the sign panel's) */
  locale?: string;
  /** sign: the recognised glosses and whether the sentence was corrected */
  glosses?: string[];
  edited?: boolean;
  /** "Nochmal": the question runs again in its own sheet */
  sheet?: Sheet;
}

export interface ControllerDeps {
  api: OrchestratorClient;
  machine: Machine;
  settings: SettingsStore;
  conversation: Conversation;
  input: InputBar;
  hoeren: Hoeren;
  avatar: AvatarView;
  speaker: Speaker;
  recorder: MicRecorder;
  t: () => T;
  /** the conversation's language changed (the screen's words follow it) */
  onLanguage: (language: string) => void;
  /** /v1/config arrived (or failed: null) */
  onConfig: (config: ConfigInfo | null) => void;
  /** Speech-in found the region in this conversation (null: a new conversation) */
  onDetected?: (code: string | null) => void;
}

export class Controller {
  private config: ConfigInfo | null = null;
  private sessionId = newId();
  private inflight: AbortController | null = null;
  /** the reviewed transcript's context, until it is sent */
  private voice: VoiceContext | null = null;
  private lastLocale: string | null = null;
  private lastLanguage: string | null = null;
  private ttsNoticeShown = false;
  private current: Sheet | null = null;
  /** the voice being prepared or played, and its sheet */
  private speech: { ctrl: AbortController; sheet: Sheet } | null = null;
  private sign: SignPanel | null = null;
  private recordLimit = 0;
  /** the region Speech-in detected in this conversation: the suggestion when a later turn is unsure */
  private sessionRegion: string | null = null;
  /** the dialect widget of the transcript under review */
  private reviewChip: DialectChip | null = null;
  private configRefresh: Promise<void> | null = null;

  constructor(private readonly d: ControllerDeps) {
    d.settings.subscribe((s) => {
      if (s.muted && this.speech) this.stopSpeaking();  // muting stops the audio at once
      this.updateListen();
      this.d.onLanguage(this.language);
    });
  }

  // --- configuration and availability --------------------------------------------------------------------
  setConfig(config: ConfigInfo | null): void {
    this.config = config;
    this.d.onConfig(config);
    this.updateListen();
    this.d.onLanguage(this.language);
  }

  get features(): ConfigInfo["features"] {
    return this.config?.features ?? { text: true, voice: true, speech_out: true, sign: true };
  }

  get locales(): LocaleInfo[] {
    return this.config?.locales ?? [];
  }

  /** /v1/config again after a failed call: a part that came back is usable without a reload. */
  refreshConfig(): void {
    this.configRefresh ??= this.d.api.config()
      .then((c) => this.setConfig(c))
      .catch(() => {})
      .finally(() => (this.configRefresh = null));
  }

  /** The language of the conversation: the picked locale's, else the last answer's, else the default locale's. */
  get language(): string {
    const picked = this.locale(this.d.settings.get().locale);
    return picked?.language ?? this.lastLanguage ?? this.locale(this.config?.default_locale)?.language ?? "de";
  }

  private locale(code: string | null | undefined): LocaleInfo | undefined {
    return code ? this.config?.locales.find((l) => l.code === code) : undefined;
  }

  message(code: FailureCode): string {
    return failureMessage(code, this.language).display;
  }

  /** The locale of a turn: the picker wins, then what came with the input, then the last one used. */
  private turnLocale(opts: AskOptions): string | undefined {
    return this.d.settings.get().locale ?? opts.voice?.locale ?? opts.locale ?? this.lastLocale
      ?? this.config?.default_locale;
  }

  /** Hints for Speech-in: the picked locale's language, and the picked dialect (it wins over the classifier). */
  private transcribeHints(): TranscribeHints {
    const picked = this.locale(this.d.settings.get().locale);
    if (!picked) return {};
    return { lang: picked.language, dialect: picked.kind === "dialect" ? picked.code : undefined };
  }

  /** The figure's voice: only when there is a choice of characters (else tts-api picks: `any`). */
  private gender(): "female" | "male" | undefined {
    const { avatar } = this.d;
    if (avatar.characters.length < 2) return undefined;
    const id = avatar.character ?? this.d.settings.get().character;
    return (avatar.characters.find((c) => c.id === id) ?? avatar.characters[0])?.gender;
  }

  /** "Figur": Lea, Chloé, Luca (3D: Frau, Mann). The figure and its voice always match; the greeting follows. */
  async setCharacter(id: string): Promise<void> {
    this.d.settings.set({ character: id });
    try {
      await this.d.avatar.show(id);
    } catch (e) {
      console.warn("avatar character", e);
    }
  }

  // --- in-flight work -------------------------------------------------------------------------------------
  /** Barge-in: abort whatever is in flight, stop the voice and the avatar, and start a new piece of work. */
  private interrupt(): AbortController {
    this.inflight?.abort();
    this.endSpeech();
    this.d.speaker.stop();
    const ctrl = new AbortController();
    this.inflight = ctrl;
    return ctrl;
  }

  /** The voice ends (stopped or replaced): its sheet's control and Hören go back. */
  private endSpeech(): void {
    const s = this.speech;
    if (!s) return;
    this.speech = null;
    s.ctrl.abort();
    s.sheet.setSpeaking(false);
    this.d.hoeren.speech("none");
  }

  /** "Stopp" (Hören, or the sheet's listen control): the voice ends at once. */
  stopSpeaking(): void {
    this.endSpeech();
    this.d.speaker.stop();
    if (this.d.machine.state === "speaking") this.d.machine.send({ type: "SPOKEN" });
    this.d.avatar.idle();
  }

  // --- typing and reviewed transcripts ------------------------------------------------------------------
  submit(text: string): void {
    const voice = this.voice ?? undefined;
    this.voice = null;
    this.reviewChip = null;
    this.d.input.clear();
    void this.ask(text, voice ? "voice" : "text", { voice });
  }

  /** A starter question from the empty state: a typed turn; the focus goes to the dock. */
  starter(text: string): void {
    this.d.input.focusField();
    void this.ask(text, "text");
  }

  async ask(text: string, mode: InputMode, opts: AskOptions = {}): Promise<void> {
    const { api, machine, conversation, avatar, settings, recorder, hoeren } = this.d;
    unlockAudio();
    const ctrl = this.interrupt();
    if (machine.state === "recording") {
      this.stopRecordLimit();
      recorder.cancel();
    }
    if (!machine.send({ type: "SEND" })) return;
    // a question still being answered was replaced (barge-in): it folds as "abgebrochen"
    if (this.current?.state === "pending" && this.current !== opts.sheet) conversation.cancel(this.current);
    let sheet: Sheet;
    if (opts.sheet) {
      sheet = opts.sheet;
      sheet.restart();
    } else {
      sheet = conversation.begin({ text, mode, glosses: opts.glosses, edited: opts.edited }, () => this.cancel());
    }
    this.current = sheet;
    avatar.think();
    hoeren.turnStarted();
    const traceId = opts.voice?.trace_id ?? newId();
    const again = () => void this.ask(text, mode, {
      ...opts, sheet, voice: opts.voice ? { ...opts.voice, trace_id: newId() } : undefined });
    try {
      const result = await api.turn({
        text, locale: this.turnLocale(opts), session_id: this.sessionId, trace_id: traceId, input_mode: mode,
        dialect: opts.voice?.dialect ?? null,
      }, { signal: ctrl.signal, onStage: (stage) => {
        if (this.inflight !== ctrl) return;
        machine.send({ type: "STAGE", stage });
        sheet.stage(stage);
      } });
      if (ctrl.signal.aborted) return;
      this.lastLocale = result.locale;
      this.lastLanguage = result.language;
      this.d.onLanguage(this.language);
      sheet.answer(result, {
        traceUrl: api.traceUrl(result.trace_id, result.session_id),
        retry: result.failures.length ? again : undefined,
        listen: mode === "sign" ? undefined : () => this.listen(result, sheet),
      });
      this.showDialect(result, sheet, mode, opts.voice?.view ?? null);
      if (result.visual) void this.loadVisual(result, sheet);  // in parallel with the speech, never before the text
      this.updateListen();
      if (result.failures.length) this.refreshConfig();
      if (sheet.state === "clarify") this.d.input.focusField();  // the customer can answer at once
      // signed questions are answered as text only; typed ones are read out (unless the sound is off)
      const speak = mode !== "sign" && !settings.get().muted && this.features.speech_out && speechTextOf(result) !== "";
      machine.send({ type: "ANSWERED", speak });
      if (!speak) {
        if (mode === "sign") this.signAnswer(speechTextOf(result));
        else avatar.idle();
        hoeren.spoken(spokenLines(this.d.t(), this.locales, result, null));
        if (!this.features.speech_out && mode !== "sign" && !settings.get().muted) this.ttsNotice();
        return;
      }
      await this.speak(result, sheet, ctrl);
      if (this.inflight === ctrl && !ctrl.signal.aborted && machine.state === "speaking") machine.send({ type: "SPOKEN" });
    } catch (e) {
      if (isAbort(e) || ctrl.signal.aborted) return;
      const code = e instanceof ApiFailure ? e.code : "service_unavailable";
      const trace = e instanceof ApiFailure && e.detail.traceId ? e.detail.traceId : traceId;
      sheet.fail(this.message(code), { retry: again, traceUrl: api.traceUrl(trace, this.sessionId) });
      machine.send({ type: "FAIL" });
      avatar.idle();
      this.refreshConfig();
    }
  }

  /** The chart or slides offered with this answer (`result.visual`), asked for as soon as the answer is on screen,
   * while the voice speaks. Not tied to the turn's AbortController: a new question folds this sheet, and the visual
   * still lands in it. Never a failure to show: no visual means the placeholder goes, the answer stands alone. */
  private async loadVisual(result: TurnResult, sheet: Sheet): Promise<void> {
    if (!result.visual) return;
    sheet.expectVisual(result.visual.form);
    try {
      const reply = await this.d.api.visual(result.trace_id, result.session_id);
      if (sheet.result !== result) return;  // "Nochmal": a newer answer fills this sheet now
      if (!reply.ok || !sheet.showVisual(reply.visual)) sheet.dropVisual();
    } catch (e) {
      if (sheet.result === result) sheet.dropVisual();
      if (!isAbort(e)) console.warn("visual unavailable", e);
    }
  }

  /** "Abbrechen" on the sheet in progress: the fetch is aborted (the orchestrator writes a `cancelled` span), the
   * sheet folds to its question line. */
  cancel(): void {
    const { machine, conversation, avatar } = this.d;
    if (machine.state !== "sending" && machine.state !== "answering") return;
    this.inflight?.abort();
    this.inflight = null;
    machine.send({ type: "CANCEL" });
    if (this.current?.state === "pending") conversation.cancel(this.current);
    avatar.idle();
    this.d.input.focusField();
  }

  // --- the voice of an answer -------------------------------------------------------------------------------
  /** Speak one answer (its first playing, or a replay): Hören says "Stimme wird vorbereitet …" until the voice is
   * audible, then shows the caption (the text being said, on every answer read out) and, after, which variety
   * spoke. */
  private async speak(result: TurnResult, sheet: Sheet, ctrl: AbortController): Promise<void> {
    const { speaker, hoeren, avatar } = this.d;
    this.endSpeech();
    this.speech = { ctrl, sheet };
    sheet.setSpeaking(true);
    hoeren.speech("preparing");
    // what will be spoken (speech_locale_used against the turn's locale), corrected when the voice says which
    // locale really spoke (a tts-api fallback)
    hoeren.spoken(spokenLines(this.d.t(), this.locales, result, result.speech_locale_used));
    try {
      const spoken = await speaker.say(result, ctrl.signal, {
        gender: this.gender(),
        onStart: (start) => {
          if (this.speech?.ctrl !== ctrl) return;
          hoeren.speech("playing", start);
          hoeren.spoken(spokenLines(this.d.t(), this.locales, result, start.locale));
        },
      });
      if (ctrl.signal.aborted) return;
      this.ttsNoticeShown = false;
      hoeren.spoken(spokenLines(this.d.t(), this.locales, result, spoken));
    } catch (e) {
      if (isAbort(e) || ctrl.signal.aborted) return;
      console.warn("speech output failed", e);
      this.ttsNotice();
      hoeren.spoken(spokenLines(this.d.t(), this.locales, result, null));
      avatar.idle();
      this.refreshConfig();
    } finally {
      sheet.setSpeaking(false);
      if (this.speech?.ctrl === ctrl) {
        this.speech = null;
        hoeren.speech("none");
      }
    }
  }

  /** tts-api is down: its reviewed text, once (until speech works again). */
  private ttsNotice(): void {
    if (this.ttsNoticeShown) return;
    this.ttsNoticeShown = true;
    this.d.hoeren.notice(this.message("tts_unavailable"));
  }

  /** "Antwort anhören" on a sheet (folded ones too): the same text, locale, style and trace again. While it plays
   * the control is "Stopp". One voice at a time. */
  listen(result: TurnResult, sheet: Sheet): void {
    if (this.speech?.sheet === sheet) {
      this.stopSpeaking();
      return;
    }
    if (this.d.settings.get().muted || !this.features.speech_out) return;
    unlockAudio();
    this.stopSpeaking();
    void this.speak(result, sheet, new AbortController());
  }

  /** The listen controls follow the sound switch and the speech output's availability. */
  private updateListen(): void {
    const available = !this.d.settings.get().muted && this.features.speech_out;
    for (const sheet of this.d.conversation.all()) sheet.setListenAvailable(available);
  }

  // --- voice in ---------------------------------------------------------------------------------------------
  private tone(kind: "start" | "end"): void {
    if (!this.d.settings.get().muted) tone(kind);
  }

  private stopRecordLimit(): void {
    window.clearTimeout(this.recordLimit);
  }

  async startRecording(): Promise<void> {
    const { machine, avatar, recorder, input } = this.d;
    if (!this.features.voice) return;
    unlockAudio();
    this.interrupt();  // barge-in: a new recording stops the answer being spoken or prepared
    if (machine.state === "review") this.voice = null;
    if (!machine.send({ type: "RECORD" })) return;
    if (this.current?.state === "pending") this.d.conversation.cancel(this.current);
    this.voice = null;
    input.clear();
    avatar.listen(recorder.level);
    try {
      await recorder.start();
      if (machine.state !== "recording") return;
      this.tone("start");
      // Speech-in takes 60 s at most: the recording stops there and is sent
      this.stopRecordLimit();
      this.recordLimit = window.setTimeout(() => void this.stopRecording(), MAX_RECORDING_MS);
    } catch (e) {
      if (machine.state === "recording") machine.send({ type: "CANCEL" });
      avatar.idle();
      input.say(this.d.t()("micDenied"), "info");
      input.focusField();
      if (!(e instanceof MicError)) console.warn("microphone", e);
    }
  }

  cancelRecording(): void {
    const { machine, avatar, recorder, input } = this.d;
    if (machine.state !== "recording") return;
    this.stopRecordLimit();
    recorder.cancel();
    machine.send({ type: "CANCEL" });
    this.tone("end");
    avatar.idle();
    input.say(this.d.t()("talkCancelled"), "info");
  }

  async stopRecording(): Promise<void> {
    const { machine, avatar, recorder, input } = this.d;
    if (machine.state !== "recording") return;
    this.stopRecordLimit();
    const rec = await recorder.stop();
    if (machine.state !== "recording") return;  // cancelled while the recorder stopped
    this.tone("end");
    if (!rec || rec.durationMs < MIN_RECORDING_MS) {
      machine.send({ type: "CANCEL" });
      avatar.idle();
      input.say(this.d.t()("talkTooShort"), "info");
      return;
    }
    await this.transcribe(rec);
  }

  /** "Abbrechen" while the recording is being understood. */
  cancelTranscribe(): void {
    const { machine, avatar } = this.d;
    if (machine.state !== "transcribing") return;
    this.inflight?.abort();
    this.inflight = null;
    machine.send({ type: "CANCEL" });
    avatar.idle();
    this.d.input.focusField();
  }

  private async transcribe(rec: Recording): Promise<void> {
    const { api, machine, avatar, input, settings } = this.d;
    const ctrl = this.interrupt();
    if (!machine.send({ type: "RECORDED" })) return;
    avatar.think();
    try {
      const tr = await api.transcribe(rec.blob, { ...this.transcribeHints(), trace_id: newId(),
                                                  session_id: this.sessionId }, ctrl.signal);
      if (ctrl.signal.aborted) return;
      if (!tr.text.trim()) throw new ApiFailure("not_understood", { kind: "empty_transcript" });
      const voice = this.voiceContext(tr.trace_id, tr.locale, tr.dialect);
      // numbers are always confirmed: an amount or a negation changes the calculation
      const review = settings.get().talkMode === "review" || tr.needs_confirmation || !!tr.read_back?.items.length;
      machine.send({ type: "TRANSCRIBED", review });
      if (review) {
        this.voice = voice;
        this.reviewChip = voice.view ? this.chip(voice.view, "up", (code) => this.pickInReview(code)) : null;
        input.showReview(tr.text, tr.words ?? [], tr.read_back ?? null, this.reviewChip?.root ?? null);
        avatar.idle();
        return;
      }
      await this.ask(tr.text, "voice", { voice });
    } catch (e) {
      if (isAbort(e) || ctrl.signal.aborted) return;
      const code = e instanceof ApiFailure ? e.code : "speech_in_unavailable";
      // the reviewed text in the dock's hint line; typing and signing still work
      input.say(this.message(code), "alert");
      machine.send({ type: "FAIL" });
      avatar.idle();
      input.focusField();
      if (code !== "not_understood") this.refreshConfig();
    }
  }

  // --- the dialect ------------------------------------------------------------------------------------------
  private standardGerman(): string {
    const std = this.locales.filter((l) => l.language === "de" && l.kind === "standard");
    return (std.find((l) => l.code === this.config?.default_locale) ?? std.find((l) => l.code.endsWith("-CH"))
      ?? std[0])?.code ?? "de-CH";
  }

  private isRegion(code: string | null | undefined): code is string {
    const loc = this.locale(code);
    return !!loc && loc.kind === "dialect" && loc.code.includes("-");
  }

  /** What the widget shows for Speech-in's answer: the caller's choice (the hint, or a Hochdeutsch picked in the
   * voice panel), a region Speech-in detected, or "unsure" with the best guess preselected (Speech-in's suggestion,
   * else the region detected earlier in this conversation, else Hochdeutsch when the words read as Standard German).
   * A language without dialects (fr, it, en): null. */
  private viewOf(d: HeardDialect): DialectView | null {
    const picked = this.locale(this.d.settings.get().locale);
    if (d.source === "picker" || d.source === "user") {
      return this.isRegion(d.locale) ? { kind: "picked", code: d.locale } : { kind: "standard", code: d.locale };
    }
    const loc = this.locale(d.locale);
    if (loc?.language !== "de") return null;
    if (picked?.language === "de" && picked.kind === "standard") return { kind: "standard", code: picked.code };
    // a region picked earlier that this answer did not echo (an older Speech-in): the choice still holds
    if (this.isRegion(picked?.code)) return { kind: "picked", code: picked.code };
    if ((d.source === "classifier" || d.source === "text") && d.use_for_voice !== false && this.isRegion(d.locale)) {
      return { kind: "detected", code: d.locale, confidence: d.confidence, method: d.source };
    }
    if (loc.kind !== "dialect") return null;
    const suggested = [d.suggested?.locale, this.sessionRegion].find((c) => this.isRegion(c))
      ?? ((d.text?.standard ?? 0) >= 0.5 ? this.standardGerman() : null);
    return { kind: "unsure", suggested };
  }

  private voiceContext(traceId: string, locale: string, d: HeardDialect): VoiceContext {
    const source = d.source && SOURCES.has(d.source) ? (d.source as DialectSource) : null;
    const view = this.viewOf(d);
    const dialect: DialectHint = view?.kind === "picked" && source !== "picker" && source !== "user"
      ? { locale: view.code, confidence: 1, source: "picker" }
      : { locale: d.locale, confidence: d.confidence, source };
    if (view?.kind === "detected") {
      this.sessionRegion = view.code;
      this.d.onDetected?.(view.code);
    }
    return { trace_id: traceId, locale, dialect, view, heard: { locale, dialect, view } };
  }

  private chip(view: DialectView, place: "up" | "down", onPick: (code: string) => void): DialectChip {
    return new DialectChip({ t: this.d.t(), locales: this.locales, standard: this.standardGerman(), view, place,
                             onPick });
  }

  /** A choice in the widget is the session's dialect: kept (localStorage) and sent as the picker hint from now on.
   * "Automatisch erkennen" gives the region back to Speech-in. */
  private choose(code: string): void {
    this.d.settings.set({ locale: code === AUTO ? null : code });
  }

  /** Review: the correction also changes this turn (its locale and its dialect hint, `source: user`). */
  pickInReview(code: string): void {
    this.choose(code);
    const v = this.voice;
    if (!v) return;
    if (code === AUTO) {
      this.voice = { ...v, ...v.heard };
      if (v.heard.view) this.reviewChip?.set(v.heard.view);
      return;
    }
    this.voice = { ...v, locale: code, dialect: { locale: code, confidence: 1, source: "user" },
                   view: this.reviewChip?.current ?? v.view };
  }

  /** The sheet of a spoken turn gets the widget; a typed turn a quiet note when a dialect was picked. */
  private showDialect(result: TurnResult, sheet: Sheet, mode: InputMode, view: DialectView | null): void {
    if (mode === "voice" && view) {
      const chip = this.chip(view, "down", (code) => this.pickOnSheet(code, result, sheet, chip));
      sheet.setDialect(chip.root);
      return;
    }
    const picked = this.d.settings.get().locale;
    sheet.setDialect(mode === "text" && this.isRegion(picked)
      ? this.d.t()("dialectNote", { name: dialectName(this.locale(picked)) }) : null);
  }

  /** A correction after the answer: the next turns use it, and this answer can be heard again in it. */
  private pickOnSheet(code: string, result: TurnResult, sheet: Sheet, chip: DialectChip): void {
    this.choose(code);
    if (code === AUTO || !result.speech_text_standard) return;
    if (this.d.settings.get().muted || !this.features.speech_out) return;
    const loc = this.locale(code);
    const name = this.isRegion(code) ? dialectName(loc) : this.d.t()("standardGerman");
    sheet.offerRespeak(this.d.t()("respeak", { name }), () => {
      chip.focus();  // the offer goes away: the focus stays on the widget
      void this.respeak(result, sheet, code);
    });
  }

  /** The answer's Standard German speech rendered in `code` (answer-engine, same checks), then spoken; Antwort
   * anhören replays that rendering from now on. */
  async respeak(result: TurnResult, sheet: Sheet, code: string): Promise<void> {
    const { api, hoeren } = this.d;
    unlockAudio();
    this.stopSpeaking();
    const ctrl = new AbortController();
    this.speech = { ctrl, sheet };
    sheet.setSpeaking(true);
    hoeren.speech("preparing");
    try {
      const r = await api.respeak({ text: result.speech_text_standard ?? result.speech_text, locale: code,
                                    session_id: this.sessionId }, ctrl.signal);
      if (ctrl.signal.aborted || this.speech?.ctrl !== ctrl) return;
      const again: TurnResult = { ...result, locale: r.locale, speech_text: r.speech_text,
                                  speech_locale_used: r.speech_locale_used, trace_id: r.trace_id, voice: r.voice };
      sheet.setListen(() => this.listen(again, sheet));
      this.speech = null;  // speak() takes the same voice slot
      await this.speak(again, sheet, ctrl);
    } catch (e) {
      if (isAbort(e) || ctrl.signal.aborted) return;
      console.warn("respeak failed", e);
      hoeren.notice(this.message("service_unavailable"));
      if (this.speech?.ctrl === ctrl) this.endSpeech();
      this.refreshConfig();
    }
  }

  // --- sign language -----------------------------------------------------------------------------------
  /** The answer to a signed question: the 3D avatar "signs" it (a demo: standard hand shapes, no call, no audio)
   * while the sign pane steps aside, so it is seen; the pane comes back when the avatar is done. Any new action
   * stops it (barge-in stops the avatar). The orb has no hands: nothing changes there. */
  private signAnswer(text: string): void {
    const { avatar } = this.d;
    if (avatar.kind !== "3d" || !text) {
      avatar.idle();
      return;
    }
    const signing = avatar.sign(text);
    this.sign?.stepAside(signing);
  }

  async toggleSign(): Promise<void> {
    // while the avatar signs an answer, "Gebärden" brings the camera back (sign mode stays on)
    if (this.sign?.isAside) {
      this.d.avatar.stop();
      return;
    }
    if (this.sign?.isOpen) {
      this.sign.close();
      return;
    }
    await this.openSign();
  }

  async openSign(): Promise<void> {
    const { input, hoeren } = this.d;
    if (!this.features.sign) return;
    try {
      input.say(this.d.t()("signLoading"), "info");
      if (!this.sign) {
        const { SignPanel } = await import("./sign/panel");
        this.sign = new SignPanel(this.d.t(), hoeren.root, {
          confirmed: (d: SignConfirmedDetail) => void this.ask(d.text, "sign",
            { locale: d.locale, glosses: d.glosses, edited: d.edited }),
          closed: () => {
            input.setSignOpen(false);
            input.signBtn.focus();
          },
          failure: () => this.message("service_unavailable"),
        });
      }
      input.say("", "info");
      const signLocale = this.locales.find((l) => l.kind === "sign");
      if (signLocale) this.sign.setLanguage(signLocale.label);
      this.sign.relabel(this.d.t());
      this.sign.open();
      input.setSignOpen(true);
    } catch (e) {
      console.warn("sign panel", e);
      input.say(this.message("service_unavailable"), "alert");
      this.refreshConfig();
    }
  }

  relabelSign(t: T): void {
    this.sign?.relabel(t);
  }

  // --- conversation ------------------------------------------------------------------------------------
  newConversation(): void {
    const { api, machine, conversation, input, recorder, avatar, hoeren } = this.d;
    this.interrupt();
    this.stopRecordLimit();
    recorder.cancel();
    machine.send({ type: "CANCEL" });
    machine.send({ type: "RESET" });
    void api.forget(this.sessionId);
    this.sessionId = newId();
    this.voice = null;
    this.current = null;
    this.lastLocale = null;
    this.lastLanguage = null;
    this.ttsNoticeShown = false;
    this.sessionRegion = null;
    this.reviewChip = null;
    this.d.onDetected?.(null);
    conversation.clear();
    input.clear();
    input.say("", "info");
    avatar.idle();
    hoeren.reset();
    this.d.onLanguage(this.language);
    input.focusField();
  }

  /** Review: Verwerfen, or the field was emptied. */
  leaveReview(): void {
    if (this.d.machine.state !== "review") return;
    this.voice = null;
    this.d.input.clear();
    this.d.machine.send({ type: "CANCEL" });
  }
}
