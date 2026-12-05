/** The glue: user actions -> state machine -> orchestrator calls -> screen, avatar and audio.
 *
 * One AbortController per piece of work in flight. Barge-in (a new recording, Send, a new conversation) aborts it:
 * the fetch stops (the orchestrator cancels its downstream calls), the audio stops, the avatar stops. */

import { newId, type OrchestratorClient } from "./api/client";
import { ApiFailure, isAbort, type FailureCode } from "./api/errors";
import { failureMessage } from "./api/messages";
import type { ConfigInfo, DialectHint, InputMode, LocaleInfo, TranscribeHints } from "./api/types";
import type { AvatarView } from "./avatar/types";
import type { SignPanel } from "./sign/panel";
import type { Machine } from "./state/machine";
import type { Conversation } from "./ui/conversation";
import type { TextKey } from "./ui/i18n";
import type { InputBar } from "./ui/input-bar";
import type { SettingsStore } from "./ui/settings";
import { unlockAudio } from "./voice/audio";
import { MicError, type MicRecorder, type Recording } from "./voice/recorder";
import { speechTextOf, type Speaker } from "./voice/speaker";

/** Speech-in's own floor: shorter recordings are not understood (and a short tap is not meant as speech). */
const MIN_RECORDING_MS = 300;

/** What a voice turn carries from its transcript to /v1/turn: the same trace, the detected dialect. */
interface VoiceContext {
  trace_id: string;
  locale: string;
  dialect: DialectHint;
}

interface AskOptions {
  voice?: VoiceContext;
  /** a locale that came with the input (the sign panel's) */
  locale?: string;
  /** "Nochmal": the question is already on screen */
  again?: boolean;
}

export interface ControllerDeps {
  api: OrchestratorClient;
  machine: Machine;
  settings: SettingsStore;
  conversation: Conversation;
  input: InputBar;
  avatar: AvatarView;
  speaker: Speaker;
  recorder: MicRecorder;
  t: () => (key: TextKey) => string;
  /** the conversation's language changed (the screen's words follow it) */
  onLanguage: (language: string) => void;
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
  private sign: SignPanel | null = null;

  constructor(private readonly d: ControllerDeps) {
    d.settings.subscribe((s) => {
      if (s.muted && d.machine.state === "speaking") this.stopSpeaking();
      this.d.onLanguage(this.language);
    });
  }

  setConfig(config: ConfigInfo): void {
    this.config = config;
    this.d.onLanguage(this.language);
  }

  /** The language of the conversation: the picked locale's, else the last answer's, else the default locale's. */
  get language(): string {
    const picked = this.locale(this.d.settings.get().locale);
    return picked?.language ?? this.lastLanguage ?? this.locale(this.config?.default_locale)?.language ?? "de";
  }

  private locale(code: string | null | undefined): LocaleInfo | undefined {
    return code ? this.config?.locales.find((l) => l.code === code) : undefined;
  }

  private message(code: FailureCode): string {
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

  /** Barge-in: abort whatever is in flight, stop the audio and the avatar, and start a new piece of work. */
  private interrupt(): AbortController {
    this.inflight?.abort();
    this.d.speaker.stop();
    const ctrl = new AbortController();
    this.inflight = ctrl;
    return ctrl;
  }

  private stopSpeaking(): void {
    this.inflight?.abort();
    this.d.speaker.stop();
    this.d.machine.send({ type: "SPOKEN" });
  }

  // --- typing and reviewed transcripts ------------------------------------------------------------------
  submit(text: string): void {
    const voice = this.voice ?? undefined;
    this.voice = null;
    this.d.input.clear();
    void this.ask(text, voice ? "voice" : "text", { voice });
  }

  async ask(text: string, mode: InputMode, opts: AskOptions = {}): Promise<void> {
    const { api, machine, conversation, avatar, speaker, settings, recorder } = this.d;
    unlockAudio();
    const ctrl = this.interrupt();
    if (machine.state === "recording") recorder.cancel();
    if (!machine.send({ type: "SEND" })) return;
    if (!opts.again) conversation.user(text, mode);
    avatar.think();
    const traceId = opts.voice?.trace_id ?? newId();
    const again = () => void this.ask(text, mode, {
      ...opts, again: true, voice: opts.voice ? { ...opts.voice, trace_id: newId() } : undefined });
    try {
      const result = await api.turn({
        text, locale: this.turnLocale(opts), session_id: this.sessionId, trace_id: traceId, input_mode: mode,
        dialect: opts.voice?.dialect ?? null,
      }, { signal: ctrl.signal, onStage: (stage) => this.inflight === ctrl && machine.send({ type: "STAGE", stage }) });
      if (ctrl.signal.aborted) return;
      this.lastLocale = result.locale;
      this.lastLanguage = result.language;
      this.d.onLanguage(this.language);
      conversation.answer(result, { traceUrl: api.traceUrl(result.trace_id, result.session_id),
                                    retry: result.failures.length ? again : undefined });
      // signed questions are answered as text only; typed ones are read out (unless the sound is off)
      const speak = mode !== "sign" && !settings.get().muted && speechTextOf(result) !== "";
      machine.send({ type: "ANSWERED", speak });
      if (!speak) {
        avatar.idle();
        return;
      }
      try {
        await speaker.say(result, ctrl.signal);
        this.ttsNoticeShown = false;
      } catch (e) {
        if (isAbort(e) || ctrl.signal.aborted) return;
        console.warn("speech output failed", e);
        if (!this.ttsNoticeShown) conversation.notice(this.message("tts_unavailable"));
        this.ttsNoticeShown = true;  // once, until speech works again
        avatar.idle();
      }
      if (this.inflight === ctrl && !ctrl.signal.aborted) machine.send({ type: "SPOKEN" });
    } catch (e) {
      if (isAbort(e) || ctrl.signal.aborted) return;
      const code = e instanceof ApiFailure ? e.code : "service_unavailable";
      conversation.failure(this.message(code), { retry: again, traceUrl: api.traceUrl(traceId, this.sessionId) });
      machine.send({ type: "FAIL" });
      avatar.idle();
    }
  }

  // --- voice -------------------------------------------------------------------------------------------
  async startRecording(): Promise<void> {
    const { machine, avatar, recorder, input } = this.d;
    unlockAudio();
    this.interrupt();  // barge-in: a new recording stops the answer being spoken or prepared
    if (!machine.send({ type: "RECORD" })) return;
    this.voice = null;
    avatar.listen(recorder.level);
    try {
      await recorder.start();
    } catch (e) {
      if (machine.state === "recording") machine.send({ type: "CANCEL" });
      avatar.idle();
      input.say(this.d.t()("micDenied"), "info");
      if (!(e instanceof MicError)) console.warn("microphone", e);
    }
  }

  cancelRecording(): void {
    const { machine, avatar, recorder, input } = this.d;
    if (machine.state !== "recording") return;
    recorder.cancel();
    machine.send({ type: "CANCEL" });
    avatar.idle();
    input.say(this.d.t()("talkCancelled"), "info");
  }

  async stopRecording(): Promise<void> {
    const { machine, avatar, recorder, input } = this.d;
    if (machine.state !== "recording") return;
    const rec = await recorder.stop();
    if (machine.state !== "recording") return;  // cancelled while the recorder stopped
    if (!rec || rec.durationMs < MIN_RECORDING_MS) {
      machine.send({ type: "CANCEL" });
      avatar.idle();
      input.say(this.d.t()("talkTooShort"), "info");
      return;
    }
    await this.transcribe(rec);
  }

  private async transcribe(rec: Recording): Promise<void> {
    const { api, machine, avatar, conversation, input, settings } = this.d;
    const ctrl = this.interrupt();
    if (!machine.send({ type: "RECORDED" })) return;
    avatar.think();
    try {
      const tr = await api.transcribe(rec.blob, { ...this.transcribeHints(), trace_id: newId(),
                                                  session_id: this.sessionId }, ctrl.signal);
      if (ctrl.signal.aborted) return;
      if (!tr.text.trim()) throw new ApiFailure("not_understood", { kind: "empty_transcript" });
      const voice: VoiceContext = { trace_id: tr.trace_id, locale: tr.locale,
                                    dialect: { locale: tr.dialect.locale, confidence: tr.dialect.confidence } };
      const review = settings.get().talkMode === "review" || tr.needs_confirmation;
      machine.send({ type: "TRANSCRIBED", review });
      if (review) {
        this.voice = voice;
        input.review(tr.text, tr.words ?? [], tr.read_back ?? null);
        avatar.idle();
        return;
      }
      await this.ask(tr.text, "voice", { voice });
    } catch (e) {
      if (isAbort(e) || ctrl.signal.aborted) return;
      const code = e instanceof ApiFailure ? e.code : "speech_in_unavailable";
      // Speech-in may be back in a moment: the same recording can be tried again. The keyboard always works.
      conversation.failure(this.message(code), { retry: code === "speech_in_unavailable" ? () => void this.transcribe(rec) : undefined });
      machine.send({ type: "FAIL" });
      avatar.idle();
      input.text.focus();
    }
  }

  // --- sign language -----------------------------------------------------------------------------------
  async openSign(): Promise<void> {
    const { input } = this.d;
    try {
      input.say(this.d.t()("signLoading"), "info");
      if (!this.sign) {
        const { SignPanel } = await import("./sign/panel");
        this.sign = new SignPanel(this.d.t());
      }
      input.say("", "info");
      this.sign.relabel(this.d.t());
      // sign-confirmed: the confirmed sentence becomes a turn; its answer is text only
      this.sign.open((d) => void this.ask(d.text, "sign", { locale: d.locale }));
    } catch (e) {
      console.warn("sign panel", e);
      input.say("", "info");
      this.d.conversation.failure(this.message("service_unavailable"), {});
    }
  }

  // --- conversation ------------------------------------------------------------------------------------
  newConversation(): void {
    const { api, machine, conversation, input, recorder, avatar } = this.d;
    this.interrupt();
    recorder.cancel();
    machine.send({ type: "CANCEL" });
    void api.forget(this.sessionId);
    this.sessionId = newId();
    this.voice = null;
    this.lastLocale = null;
    this.lastLanguage = null;
    this.ttsNoticeShown = false;
    conversation.clear();
    conversation.welcome(this.d.t()("welcome"));
    input.clear();
    avatar.idle();
    this.d.onLanguage(this.language);
  }

  /** Review mode: the user changed their mind and edits or clears the field: Escape leaves review. */
  leaveReview(): void {
    if (this.d.machine.state !== "review") return;
    this.voice = null;
    this.d.input.clear();
    this.d.machine.send({ type: "RESET" });
  }
}
