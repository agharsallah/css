/** The voicebot app: "Hören, Lesen, Fragen". Wires the modules; the logic lives in them:
 *
 *   header   brand, "KI", Neu beginnen
 *   Hören    the avatar (or the voice orb) on the dark blue, the state line, the caption, the voice controls
 *   Lesen    one sheet per question (the only part that scrolls)
 *   Fragen   the dock: voice, keyboard, sign language
 *
 *   api/     typed orchestrator client, SSE, failures       state/   the state machine
 *   ui/      header, hoeren, voice-panel, conversation, answer-card (the sheet), input-bar (the dock)
 *   voice/   microphone, push-to-talk, playback, speaker    avatar/  3D avatar (lazy) or voice orb
 *   sign/    sign mode (lazy)
 */

import "@css-voicebot/ui-design-token/css";
import "@css-voicebot/ui-design-token/css/base";
import "@css-voicebot/ui-design-token/css/components";
import "./ui/app.css";

import faviconUrl from "@css-voicebot/ui-design-token/assets/brand/css-favicon.svg?url";
import { characters } from "css-avatar/web/characters.js";

import { OrchestratorClient } from "./api/client";
import { failureMessage } from "./api/messages";
import type { ConfigInfo } from "./api/types";
import { AvatarHost } from "./avatar/adapter";
import { Controller } from "./controller";
import { Machine } from "./state/machine";
import { Conversation } from "./ui/conversation";
import { h } from "./ui/dom";
import { Header } from "./ui/header";
import { Hoeren } from "./ui/hoeren";
import { translator, type T } from "./ui/i18n";
import { InputBar } from "./ui/input-bar";
import { SettingsStore } from "./ui/settings";
import { VoicePanel } from "./ui/voice-panel";
import { Player } from "./voice/playback";
import { MicRecorder } from "./voice/recorder";
import { Speaker } from "./voice/speaker";

document.head.append(h("link", { rel: "icon", type: "image/svg+xml", href: faviconUrl }));

const api = new OrchestratorClient();
const settings = new SettingsStore();
const machine = new Machine();
let language = "de";
let t: T = translator(language);
let config: ConfigInfo | null = null;
let configFailed = false;
let started = false;  // a first question was asked (the greeting gives way)

// The modules call the controller, and the controller needs them: set right below.
let controller: Controller | null = null;

const voicePanel = new VoicePanel(t, settings, { figure: (id) => void controller?.setCharacter(id) });
const hoeren = new Hoeren(t, settings, voicePanel, { stop: () => controller?.stopSpeaking() });
const avatar = new AvatarHost(hoeren.figure);
const recorder = new MicRecorder();
const speaker = new Speaker(api, new Player(), avatar);
const conversation = new Conversation(t, { starter: (text) => controller?.starter(text) });
const input = new InputBar(t, {
  send: (text) => controller?.submit(text),
  openSign: () => void controller?.toggleSign(),
  reviewDropped: () => controller?.leaveReview(),
  rerecord: () => void controller?.startRecording(),
  cancelTranscribe: () => controller?.cancelTranscribe(),
  level: recorder.level,
  elapsedMs: recorder.elapsedMs,
  talk: {
    mode: () => settings.get().talkMode,
    recording: () => machine.state === "recording",
    start: () => void controller?.startRecording(),
    stop: () => void controller?.stopRecording(),
    cancel: () => controller?.cancelRecording(),
  },
});
const header = new Header(t, () => {
  started = false;
  controller?.newConversation();
  greet();
});

/** Before the first question: the character's own greeting in German, the `welcome` string otherwise. Shown,
 * never spoken: no audio plays before the customer has acted. */
function greet(): void {
  if (started) return;
  const id = avatar.character ?? settings.get().character ?? "f";
  const chars = characters("/avatars/");
  const text = language === "de" ? (chars[id] ?? chars.f)?.greeting ?? t("welcome") : t("welcome");
  hoeren.greeting(text);
}

function relabel(next: string): void {
  if (next === language) return;
  language = next;
  t = translator(language);
  document.documentElement.lang = language;
  header.relabel(t);
  hoeren.relabel(t);
  voicePanel.relabel(t);
  conversation.relabel(t);
  input.relabel(t);
  controller?.relabelSign(t);
  renderAvailability();
  greet();
}

/** `features` of /v1/config: a part that is down is said in the empty state and its button is disabled, each with
 * its reviewed text (config/responses.yaml). Refetched after any failed call, so a part that comes back works
 * without a reload. */
function renderAvailability(): void {
  const f = config?.features;
  const msg = (code: Parameters<typeof failureMessage>[0]) => failureMessage(code, language).display;
  const lines: string[] = [];
  if (configFailed) lines.push(msg("service_unavailable"));
  if (f && !f.voice) lines.push(msg("speech_in_unavailable"));
  if (f && !f.speech_out) lines.push(msg("tts_unavailable"));
  conversation.setAvailability(lines);
  input.setAvailability(f && !f.voice ? msg("speech_in_unavailable") : null,
                        f && !f.sign ? msg("service_unavailable") : null);
}

function render(): void {
  const snap = machine.snapshot();
  document.body.dataset.state = snap.state;
  input.setState(snap);
  hoeren.setState(snap);
  if (snap.state === "sending" && !started) started = true;
}

controller = new Controller({
  api, machine, settings, conversation, input, hoeren, avatar, speaker, recorder, t: () => t,
  onLanguage: relabel,
  onConfig: (c) => {
    config = c ?? config;
    configFailed = c === null;
    if (c) voicePanel.setLocales(c.locales, c.default_locale);
    renderAvailability();
  },
  onDetected: (code) => voicePanel.setDetected(code),
});
machine.subscribe(render);
settings.subscribe((s) => {
  input.setTalkMode(s.talkMode);
  avatar.setDisplay(s.view);
});

document.querySelector("#app")!.append(header.root, hoeren.root, conversation.root, input.root);
input.setTalkMode(settings.get().talkMode);
render();
greet();
input.focusField();

api.config()
  .then((c) => controller?.setConfig(c))
  .catch(() => controller?.setConfig(null));

// The 3D avatar loads after first paint, and only if its model file exists (else the voice orb stays). While it
// loads, Hören says so with the percentage; when it takes over it waves once.
const later = window.requestIdleCallback ?? ((fn: () => void) => window.setTimeout(fn, 200));
later(() => {
  void avatar.upgrade(settings.get().character, (p) => hoeren.setLoading(p >= 100 ? null : p)).then((kind) => {
    hoeren.setLoading(null);
    hoeren.setFigure(kind);
    voicePanel.setCharacters(avatar.characters);
    voicePanel.setVideoFigures(avatar.videoFigures);
    avatar.setDisplay(settings.get().view);
    greet();
  });
});
