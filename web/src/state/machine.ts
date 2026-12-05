/** The conversation's state machine: every state the screen can be in, and which event moves it where.
 *
 *   idle ─RECORD─▶ recording ─RECORDED─▶ transcribing ─TRANSCRIBED(review)─▶ review ─SEND─▶ sending
 *                                                 └─TRANSCRIBED(auto)───────────────────▶ sending
 *   idle ─SEND─▶ sending ─STAGE─▶ answering ─ANSWERED(speak)─▶ speaking ─SPOKEN─▶ idle
 *                                           └─ANSWERED(text only)──────────────────────▶ idle
 *   any working state ─FAIL─▶ error ─RECORD/SEND/RESET─▶ …
 *
 * Barge-in: RECORD and SEND are also accepted while recording, transcribing, sending, answering or speaking.
 * The controller aborts what is in flight (recording, requests, audio) before it starts the new work.
 * Pure: no DOM, no fetch. The controller does the side effects, the UI renders `snapshot()`.
 */

import type { Stage } from "../api/types";

export type State = "idle" | "recording" | "transcribing" | "review" | "sending" | "answering" | "speaking" | "error";

export type Event =
  | { type: "RECORD" }
  | { type: "RECORDED" }
  | { type: "CANCEL" }
  | { type: "TRANSCRIBED"; review: boolean }
  | { type: "SEND" }
  | { type: "STAGE"; stage: Stage }
  | { type: "ANSWERED"; speak: boolean }
  | { type: "SPOKEN" }
  | { type: "FAIL" }
  | { type: "RESET" };

type EventType = Event["type"];

const BUSY = ["sending", "answering", "speaking"] as const;

const TABLE: Record<State, Partial<Record<EventType, State>>> = {
  idle: { RECORD: "recording", SEND: "sending", RECORDED: "transcribing" },
  recording: { RECORDED: "transcribing", CANCEL: "idle", FAIL: "error", SEND: "sending" },
  transcribing: { TRANSCRIBED: "sending", CANCEL: "idle", FAIL: "error", RECORD: "recording", SEND: "sending" },
  review: { SEND: "sending", RECORD: "recording", CANCEL: "idle", RESET: "idle" },
  sending: { STAGE: "answering", ANSWERED: "idle", FAIL: "error", RECORD: "recording", SEND: "sending", CANCEL: "idle" },
  answering: { STAGE: "answering", ANSWERED: "idle", FAIL: "error", RECORD: "recording", SEND: "sending", CANCEL: "idle" },
  speaking: { SPOKEN: "idle", RECORD: "recording", SEND: "sending", CANCEL: "idle" },
  error: { RECORD: "recording", RECORDED: "transcribing", SEND: "sending", RESET: "idle", CANCEL: "idle" },
};

export interface Snapshot {
  state: State;
  /** the step the orchestrator is on (answering) */
  stage: Stage | null;
  /** the previous state: busy states left by RECORD/SEND were interrupted (barge-in) */
  from: State;
}

export const isBusy = (s: State): boolean => (BUSY as readonly State[]).includes(s);

/** The next state, or null when the event does not apply in this state (it is then ignored). */
export function next(state: State, event: Event): State | null {
  if (event.type === "TRANSCRIBED") return state === "transcribing" ? (event.review ? "review" : "sending") : null;
  if (event.type === "ANSWERED") return state === "sending" || state === "answering" ? (event.speak ? "speaking" : "idle") : null;
  return TABLE[state][event.type] ?? null;
}

export type Listener = (snap: Snapshot, event: Event) => void;

export class Machine {
  private snap: Snapshot = { state: "idle", stage: null, from: "idle" };
  private listeners = new Set<Listener>();

  snapshot(): Snapshot {
    return this.snap;
  }

  get state(): State {
    return this.snap.state;
  }

  /** Apply an event. Returns false (and changes nothing) when it does not apply. */
  send(event: Event): boolean {
    const to = next(this.snap.state, event);
    if (to === null) return false;
    const stage = to === "answering" && event.type === "STAGE" ? event.stage : to === "sending" ? null : this.snap.stage;
    this.snap = { state: to, stage: to === "answering" || to === "sending" ? stage : null, from: this.snap.state };
    for (const fn of this.listeners) fn(this.snap, event);
    return true;
  }

  subscribe(fn: Listener): () => void {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }
}
