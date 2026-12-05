/** How the talk button records, in the two modes of the settings:
 *
 *   ptt     push to talk (like WhatsApp): hold the button (or Space), release to send; slide away to cancel.
 *   review  tap to record, tap again to stop; the transcript lands in the text field to check before sending.
 *
 * Space works anywhere on the page except in a text field or on another control; Escape cancels a recording. */

import type { TalkMode } from "../ui/settings";

export interface TalkHandlers {
  mode(): TalkMode;
  recording(): boolean;
  start(): void;
  stop(): void;
  cancel(): void;
  /** the pointer moved far enough that releasing would cancel (ptt) */
  sliding(away: boolean): void;
}

const SLIDE_CANCEL_PX = 96;  // a deliberate move, more than a wobbling thumb

const isTyping = (el: Element | null): boolean =>
  !!el && (el.matches("input, textarea, select, [contenteditable]:not([contenteditable=false])") || !!el.closest("dialog[open]"));

export function bindTalk(button: HTMLButtonElement, h: TalkHandlers): () => void {
  let pointer: { id: number; x: number; y: number; away: boolean } | null = null;
  let keyHeld = false;

  const onPointerDown = (e: PointerEvent) => {
    if (e.button !== 0 || h.mode() !== "ptt") return;
    e.preventDefault();
    button.setPointerCapture(e.pointerId);
    pointer = { id: e.pointerId, x: e.clientX, y: e.clientY, away: false };
    h.start();
  };
  const onPointerMove = (e: PointerEvent) => {
    if (!pointer || e.pointerId !== pointer.id) return;
    const away = Math.hypot(e.clientX - pointer.x, e.clientY - pointer.y) > SLIDE_CANCEL_PX;
    if (away !== pointer.away) {
      pointer.away = away;
      h.sliding(away);
    }
  };
  const onPointerUp = (e: PointerEvent) => {
    if (!pointer || e.pointerId !== pointer.id) return;
    const away = pointer.away;
    pointer = null;
    h.sliding(false);
    if (away) h.cancel();
    else h.stop();
  };
  const onPointerCancel = (e: PointerEvent) => {
    if (!pointer || e.pointerId !== pointer.id) return;
    pointer = null;
    h.sliding(false);
    h.cancel();
  };
  const onClick = () => {
    if (h.mode() !== "review") return;  // ptt is driven by press and release
    if (h.recording()) h.stop();
    else h.start();
  };

  // Keyboard: Space or Enter on the button, Space anywhere else that is not a field or another control.
  const ours = (e: KeyboardEvent) => {
    const target = e.target as Element | null;
    if (target === button) return e.key === " " || e.key === "Enter";
    if (e.key !== " " || isTyping(target)) return false;
    return !target || target === document.body || !target.closest("button, a, select, summary, [role=button], [role=radio]");
  };
  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === "Escape" && h.recording()) {
      e.preventDefault();
      keyHeld = false;
      h.cancel();
      return;
    }
    if (!ours(e)) return;
    e.preventDefault();
    if (e.repeat) return;
    if (h.mode() === "review") {
      if (h.recording()) h.stop();
      else h.start();
      return;
    }
    keyHeld = true;
    h.start();
  };
  const onKeyUp = (e: KeyboardEvent) => {
    if (!keyHeld || (e.key !== " " && e.key !== "Enter")) return;
    e.preventDefault();
    keyHeld = false;
    h.stop();
  };
  const onBlur = () => {  // the window lost focus mid-press: never keep recording
    if (keyHeld || pointer) {
      keyHeld = false;
      pointer = null;
      h.cancel();
    }
  };

  button.addEventListener("pointerdown", onPointerDown);
  button.addEventListener("pointermove", onPointerMove);
  button.addEventListener("pointerup", onPointerUp);
  button.addEventListener("pointercancel", onPointerCancel);
  button.addEventListener("click", onClick);
  button.addEventListener("contextmenu", (e) => e.preventDefault());  // long press on touch screens
  document.addEventListener("keydown", onKeyDown);
  document.addEventListener("keyup", onKeyUp);
  window.addEventListener("blur", onBlur);
  return () => {
    button.removeEventListener("pointerdown", onPointerDown);
    button.removeEventListener("pointermove", onPointerMove);
    button.removeEventListener("pointerup", onPointerUp);
    button.removeEventListener("pointercancel", onPointerCancel);
    button.removeEventListener("click", onClick);
    document.removeEventListener("keydown", onKeyDown);
    document.removeEventListener("keyup", onKeyUp);
    window.removeEventListener("blur", onBlur);
  };
}
