/** The voicebot app: avatar stage, conversation, one input bar. Wires the modules; the logic lives in them:
 *   api/        typed orchestrator client, SSE, failures       state/   the state machine
 *   ui/         header, conversation, answer card, input bar   voice/   microphone, push-to-talk, playback
 *   avatar/     3D avatar (lazy) or voice orb                  sign/    sign panel (lazy)
 */

import "@css-voicebot/ui-design-token/css";
import "@css-voicebot/ui-design-token/css/base";
import "@css-voicebot/ui-design-token/css/components";
import "./ui/app.css";

import faviconUrl from "@css-voicebot/ui-design-token/assets/brand/css-favicon.svg?url";

import { OrchestratorClient } from "./api/client";
import { failureMessage } from "./api/messages";
import { AvatarHost } from "./avatar/adapter";
import { Controller } from "./controller";
import { Machine } from "./state/machine";
import { Conversation } from "./ui/conversation";
import { h } from "./ui/dom";
import { Header } from "./ui/header";
import { stateLabel, translator } from "./ui/i18n";
import { InputBar } from "./ui/input-bar";
import { SettingsStore } from "./ui/settings";
import { Player } from "./voice/playback";
import { MicRecorder } from "./voice/recorder";
import { Speaker } from "./voice/speaker";

document.head.append(h("link", { rel: "icon", type: "image/svg+xml", href: faviconUrl }));

const api = new OrchestratorClient();
const settings = new SettingsStore();
const machine = new Machine();
let language = "de";
let t = translator(language);

const conversation = new Conversation(() => t);
const status = h("p", { class: "app-stage__status", role: "status" });
const avatarBox = h("div", { class: "app-stage__avatar" });
const avatar = new AvatarHost(avatarBox);
const recorder = new MicRecorder();
const speaker = new Speaker(api, new Player(), avatar);

// The input bar and the header call the controller, and the controller needs them: set right below.
let controller: Controller | null = null;
const input = new InputBar(t, {
  send: (text) => controller?.submit(text),
  openSign: () => void controller?.openSign(),
  reviewDropped: () => controller?.leaveReview(),
  talk: {
    mode: () => settings.get().talkMode,
    recording: () => machine.state === "recording",
    start: () => void controller?.startRecording(),
    stop: () => void controller?.stopRecording(),
    cancel: () => controller?.cancelRecording(),
  },
});
const header = new Header(t, settings, () => controller?.newConversation());

function relabel(next: string): void {
  if (next === language) return;
  language = next;
  t = translator(language);
  document.documentElement.lang = language;
  header.relabel(t);
  input.relabel(t);
  renderStatus();
}

function renderStatus(): void {
  const snap = machine.snapshot();
  status.textContent = stateLabel(t, snap.state, snap.stage);
  document.body.dataset.state = snap.state;
  input.setState(snap);
}

controller = new Controller({
  api, machine, settings, conversation, input, avatar, speaker, recorder, t: () => t, onLanguage: relabel,
});
machine.subscribe(renderStatus);
settings.subscribe((s) => input.setTalkMode(s.talkMode));

document.querySelector("#app")!.append(
  header.root,
  h("main", { class: "layout" },
    h("section", { class: "app-stage", "aria-label": "Avatar" }, avatarBox, status),
    h("section", { class: "chat" }, conversation.root, input.root)),
);
input.setTalkMode(settings.get().talkMode);
renderStatus();
conversation.welcome(t("welcome"));
input.text.focus();

api.config()
  .then((config) => {
    header.setLocales(config.locales);
    controller?.setConfig(config);
  })
  .catch(() => conversation.failure(failureMessage("service_unavailable", language).display, {}));

// The 3D avatar loads after first paint, and only if its model file exists (else the voice orb stays).
const later = window.requestIdleCallback ?? ((fn: () => void) => window.setTimeout(fn, 200));
later(() => void avatar.upgrade());
